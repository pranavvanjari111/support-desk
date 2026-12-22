import json
import logging
import operator
from typing import Annotated, Literal, TypedDict

from langchain.agents import create_agent
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.events.emit import emit, tool_tracer
from app.graph.approval import approval_node
from app.prompts.agents import AGENTS, RESPOND, SUPERVISOR
from app.tools.support import build_tools

MAX_HOPS = 4
FALLBACK = "I couldn't complete that request. Please try again or ask for a human."


class Route(BaseModel):
    intent: str
    next_agent: Literal["knowledge", "order", "payment", "escalation", "finish"]
    task: str = ""
    reason: str = ""


class State(TypedDict, total=False):
    customer_id: str
    conversation_id: str
    user_message: str
    conversation_history: list[dict]
    route: dict
    pending: list[dict]
    agent_results: Annotated[list[dict], operator.add]
    tool_results: Annotated[list[dict], operator.add]
    final_response: str
    error_details: str


def build_graph(db, model, router=None, kb=None, checkpointer=None):
    router = router or model.with_structured_output(Route, method="function_calling")

    async def supervisor(state: State):
        results = state.get("agent_results", [])
        context = json.dumps({"history": state.get("conversation_history", [])[-10:],
                              "message": state["user_message"], "results": results})
        write = get_stream_writer()
        emit(write, "supervisor_resumed" if results else "supervisor_started", "supervisor",
             "Reviewing results" if results else "Analyzing the request", "running")
        try:
            route = await router.ainvoke([("system", SUPERVISOR), ("human", context)])
        except Exception as exc:
            logging.exception("Supervisor failed")
            emit(write, "supervisor_failed", "supervisor", "Routing failed", "failed")
            return {"route": Route(intent="error", next_agent="finish").model_dump(),
                    "final_response": FALLBACK, "error_details": str(exc)}
        if route.next_agent != "finish" and len(results) >= MAX_HOPS:
            route = Route(intent=route.intent, next_agent="finish", reason="Hop limit reached")
        emit(write, "intent_detected", "supervisor", f"Intent: {route.intent}", intent=route.intent)
        if route.next_agent == "finish":
            emit(write, "routing_finished", "supervisor", route.reason or "No further delegation needed")
        else:
            emit(write, "agent_selected", "supervisor", f"Selected {route.next_agent}: {route.reason}",
                 selected=route.next_agent)
        return {"route": route.model_dump()}

    async def respond(state: State):
        if state.get("final_response"):
            return {}
        context = json.dumps({"history": state.get("conversation_history", [])[-10:],
                              "message": state["user_message"],
                              "results": state.get("agent_results", [])})
        write = get_stream_writer()
        emit(write, "response_started", "supervisor", "Writing the reply", "running")
        try:
            text = ""
            async for part in model.astream([("system", RESPOND), ("human", context)]):
                text += str(part.text)
        except Exception as exc:
            logging.exception("Reply failed")
            emit(write, "response_generated", "supervisor", "Reply failed", "failed")
            return {"final_response": FALLBACK, "error_details": str(exc)}
        emit(write, "response_generated", "supervisor", "Final response generated")
        return {"final_response": text or FALLBACK}

    def specialist(name: str):
        async def node(state: State):
            tools = build_tools(db, state["customer_id"], state["conversation_id"], kb)[name]
            write = get_stream_writer()
            emit(write, "agent_started", name, state["route"]["task"] or "Started", "running")
            agent = create_agent(model, tools, system_prompt=AGENTS[name],
                                 middleware=[tool_tracer(write, name)])
            prompt = (f"Task: {state['route']['task']}\nCustomer message: {state['user_message']}\n"
                      f"Earlier results: {json.dumps(state.get('agent_results', []))}")
            try:
                out = await agent.ainvoke({"messages": [("human", prompt)]}, {"recursion_limit": 12})
            except Exception as exc:
                logging.exception("Agent %s failed", name)
                emit(write, "agent_completed", name, "Agent failed", "failed")
                return {"agent_results": [{"agent": name, "error": "Agent failed"}],
                        "error_details": str(exc)}
            calls = [{"agent": name, "tool": m.name, "output": str(m.content)}
                     for m in out["messages"] if m.type == "tool"]
            emit(write, "agent_completed", name, "Returned its result")
            pending = []
            for m in out["messages"]:
                if m.type == "tool" and '"approval_required"' in str(m.content):
                    pending.append(json.loads(m.content)["action"])
            return {"pending": pending, "agent_results": [{"agent": name, "result": str(out["messages"][-1].content)}],
                    "tool_results": calls}
        return node

    g = StateGraph(State)
    g.add_node("supervisor", supervisor)
    def after(state: State):
        return "approval" if state.get("pending") else "supervisor"

    for name in AGENTS:
        g.add_node(name, specialist(name))
        g.add_conditional_edges(name, after, ["approval", "supervisor"])
    g.add_node("approval", approval_node(db))
    g.add_conditional_edges("approval", after, ["approval", "supervisor"])
    g.add_node("respond", respond)
    g.add_edge("respond", END)
    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", lambda s: s["route"]["next_agent"],
                            {**{n: n for n in AGENTS}, "finish": "respond"})
    return g.compile(checkpointer=checkpointer)

# Architecture

## Flow
React -> POST /api/chat -> background LangGraph run -> events saved to Mongo -> SSE -> monitor

load_context -> supervisor <-> {knowledge | order | payment | escalation} -> validate -> respond
                                        |
                               tools -> approval (interrupt) -> resume

## Decisions
- Supervisor returns structured output {intent, next_agent, task, reason}; loops until "finish" (max 6 hops).
- Each specialist is its own tool-calling subgraph with only its own tools.
- Events come from LangGraph stream (updates, custom, messages), are stored, then sent. Reconnect replays via Last-Event-ID.
- Approval uses interrupt() with a MongoDB checkpointer. A resumed node re-runs from its start, so writes go after the interrupt and use idempotency keys.
- customer_id is injected from state, never chosen by the LLM, so one customer can't read another's orders.
- The monitor shows the supervisor's stated routing reason, not hidden model reasoning.
- LLM and embeddings sit behind one factory (openai | ollama). Ollama needs a tool-capable model.
- Vectors live in MongoDB with cosine search in Python: enough for a demo, no extra service, replaceable via KnowledgeBase.

## Target layout
backend/app: api/ core/ db/ agents/ prompts/ graph/ tools/ rag/ events/ schemas/
frontend/src: components/{chat,monitor}/ services/ hooks/ types

## Components
api: HTTP only. graph: state and routing. agents: subgraphs. tools: validated business actions.
db: data access. events: schema, storage, SSE. rag: ingest and search. monitor UI: renders events only.

## Stages and dependencies
1 foundation -> 2 agents and tools (event schema defined here) -> 3 RAG (Knowledge Agent)
2 -> 4 chat -> 5 monitor -> 6 approval (needs checkpointer from 2) -> 7 tests -> 8 polish

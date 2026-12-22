"""Activity events, emitted from inside graph nodes, with redaction."""
import json
import re
import time

from langchain.agents.middleware import wrap_tool_call

SECRET = {"email", "phone", "transaction_id", "tracking_number"}


def redact(value):
    if isinstance(value, dict):
        return {k: "***" if k in SECRET and v else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return re.sub(r"\d{12,19}", "***", value) if isinstance(value, str) else value


def emit(write, event_type: str, agent: str, message: str, status: str = "completed", **extra):
    write({"event_type": event_type, "agent_name": agent, "message": message, "status": status, **extra})


def tool_tracer(write, agent: str):
    @wrap_tool_call
    async def trace(request, handler):
        call = request.tool_call
        base = {"tool_name": call["name"], "call_id": call["id"], "input": redact(call["args"])}
        emit(write, "tool_called", agent, f"Calling {call['name']}", "running", **base)
        started = time.perf_counter()
        try:
            result = await handler(request)
        except Exception:
            emit(write, "tool_completed", agent, f"{call['name']} crashed", "failed", **base)
            raise
        try:
            output = json.loads(result.content)
        except (TypeError, ValueError):
            output = str(result.content)
        failed = result.status == "error" or (isinstance(output, dict) and "error" in output)
        held = isinstance(output, dict) and output.get("status") == "approval_required"
        verdict = "failed" if failed else "needs approval, not executed" if held else "succeeded"
        emit(write, "tool_completed", agent, f"{call['name']} {verdict}",
             "failed" if failed else "awaiting approval" if held else "completed", output=redact(output),
             duration_ms=round((time.perf_counter() - started) * 1000), **base)
        return result
    return trace

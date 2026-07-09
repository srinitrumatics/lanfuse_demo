"""Run the research agent and send the trace to Langfuse.

    uv run python demo.py
    uv run python demo.py "what does the corpus say about long context?"

Each run produces one Langfuse trace. The script prints its URL at the end.
"""

from __future__ import annotations

import asyncio
import sys
import uuid

# Instrument before importing the agent, and fail loudly if Langfuse is down --
# a demo whose whole point is the trace shouldn't quietly run untraced.
from research_agent.observability import init_observability

langfuse = init_observability(strict=True)

from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.genai import types  # noqa: E402
from langfuse import observe, propagate_attributes  # noqa: E402

from research_agent.agent import root_agent  # noqa: E402

APP_NAME = "adk-langfuse-demo"
USER_ID = "demo-user"

DEFAULT_PROMPT = (
    "Which papers in the corpus are about retrieval, and which of them has had "
    "the most impact? Give me the citation numbers."
)


@observe(name="research-request", as_type="agent")
async def run_research(question: str, session_id: str) -> str:
    """Run one turn of the agent, wrapped in a Langfuse observation.

    The @observe decorator opens the root span. `propagate_attributes` attaches
    user/session/tags to it and everything nested beneath, which is what lets you
    filter traces by user or session in the Langfuse UI. The ADK spans emitted by
    the instrumentor land inside this span automatically -- they share the same
    OpenTelemetry context.
    """
    session_service = InMemorySessionService()
    await session_service.create_session(app_name=APP_NAME, user_id=USER_ID, session_id=session_id)
    runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=session_service)

    message = types.Content(role="user", parts=[types.Part(text=question)])

    answer = ""
    with propagate_attributes(
        user_id=USER_ID,
        session_id=session_id,
        tags=["adk", "demo", "research-agent"],
        metadata={"corpus": "nlp-papers", "corpus_size": 6},
        version="0.1.0",
    ):
        async for event in runner.run_async(
            user_id=USER_ID, session_id=session_id, new_message=message
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if getattr(part, "function_call", None):
                        print(f"  -> tool: {part.function_call.name}")

            if event.is_final_response() and event.content and event.content.parts:
                answer = "".join(p.text or "" for p in event.content.parts)

    return answer


async def main() -> int:
    question = " ".join(sys.argv[1:]).strip() or DEFAULT_PROMPT
    session_id = f"session-{uuid.uuid4().hex[:8]}"

    print(f"\nQ: {question}\n")

    with langfuse.start_as_current_observation(as_type="span", name="demo-run") as root_span:
        trace_id = root_span.trace_id
        answer = await run_research(question, session_id)

    print(f"\nA: {answer}\n")

    # Traces are batched on a background thread; flush before the process exits
    # or the last run silently never arrives.
    langfuse.flush()

    print("-" * 72)
    print(f"trace: {langfuse.get_trace_url(trace_id=trace_id)}")
    print(f"session: {session_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

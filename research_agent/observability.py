"""Wires Google ADK into Langfuse.

Nothing here is ADK-specific glue that you write by hand. The chain is:

    ADK  ->  openinference-instrumentation-google-adk  ->  OpenTelemetry  ->  Langfuse

`GoogleADKInstrumentor().instrument()` monkey-patches ADK's agent, model, and
tool call sites to emit OTel spans. The Langfuse client, once constructed,
registers itself as the OTel tracer provider, so those spans get exported to
Langfuse's OTLP endpoint. Neither the agent nor the tools import Langfuse.

Order matters: credentials must be in the environment before `get_client()`
builds the client, which is why `load_dotenv()` runs at import time.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

# Must happen before get_client() reads LANGFUSE_* out of the environment.
load_dotenv()

_instrumented = False


class LangfuseUnreachableError(RuntimeError):
    """Raised when Langfuse credentials or the Langfuse host don't check out."""


def init_observability(strict: bool = True):
    """Authenticate against Langfuse and instrument ADK.

    Args:
        strict: If True, raise when Langfuse can't be reached. If False, warn and
            continue -- the agent still runs, it just isn't traced. `adk web`
            imports this package, and a dead Langfuse shouldn't stop you from
            poking at the agent in the ADK dev UI.

    Returns:
        The Langfuse client, or None when unreachable and strict is False.
    """
    global _instrumented

    from langfuse import get_client

    langfuse = get_client()

    if not langfuse.auth_check():
        message = (
            f"Langfuse rejected the credentials at "
            f"{os.environ.get('LANGFUSE_BASE_URL', 'https://cloud.langfuse.com')}.\n"
            "  - Is the stack up?      docker compose ps\n"
            "  - Are keys seeded?      LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY in .env\n"
            "    must match LANGFUSE_INIT_PROJECT_PUBLIC_KEY / _SECRET_KEY."
        )
        if strict:
            raise LangfuseUnreachableError(message)
        print(f"[observability] tracing disabled: {message}")
        return None

    if not _instrumented:
        # Import is deferred: instrumenting patches ADK at call sites, so this
        # is a side effect we only want once we know traces have somewhere to go.
        from openinference.instrumentation.google_adk import GoogleADKInstrumentor

        GoogleADKInstrumentor().instrument()
        _instrumented = True

    return langfuse

# Google ADK + Langfuse

A Google ADK agent traced end-to-end in a self-hosted [Langfuse](https://langfuse.com).
Follows Langfuse's [Google ADK integration guide](https://langfuse.com/integrations/frameworks/google-adk),
with a two-level agent instead of the doc's one-tool `hello_agent` so the traces
actually have something to show.

## How the tracing works

Nothing in the agent or its tools imports Langfuse. The chain is all OpenTelemetry:

```
Google ADK
   -> openinference-instrumentation-google-adk   (patches ADK's agent/model/tool call sites)
      -> OpenTelemetry spans
         -> Langfuse                             (registers itself as the OTel tracer provider)
```

`research_agent/observability.py` is the entire integration: authenticate, call
`GoogleADKInstrumentor().instrument()`, done. Everything downstream is automatic.

## The agent

```
research_coordinator            (LLM)
|- search_papers                (tool)
|- fetch_paper_details          (tool)
`- citation_analyst             (AgentTool -> nested LLM)
   `- compute_citation_stats    (tool)
```

The coordinator reaches the analyst through `AgentTool` rather than `sub_agents`,
so the analyst nests *inside* the coordinator's span rather than replacing it.
That nesting is the interesting part of the trace. It searches a small fixed
corpus of NLP papers — hard-coded so runs stay reproducible and no network call
sits between you and the trace.

## Setup

Requires Docker, [uv](https://docs.astral.sh/uv/), and a
[Gemini API key](https://aistudio.google.com/apikey).

```bash
cp .env.example .env       # then fill in GOOGLE_API_KEY and generate the secrets
docker compose up -d --wait
uv sync
uv run python demo.py
```

The first `docker compose up` takes a few minutes to pull ClickHouse, MinIO,
Redis, and Postgres, and langfuse-web runs database migrations before it serves.

No signup or UI clicking is needed. The `LANGFUSE_INIT_*` block in `.env` seeds
the org, project, user, and API keys on the stack's first boot against an empty
database. `LANGFUSE_INIT_PROJECT_PUBLIC_KEY` / `_SECRET_KEY` must match the
`LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` the SDK reads.

Then:

- **Traces** — <http://localhost:3000> — log in with `LANGFUSE_INIT_USER_EMAIL` / `_PASSWORD`
- **ADK dev UI** — `uv run adk web .` — also traced, via `research_agent/__init__.py`

`demo.py` prints the trace URL for each run. Pass a question as an argument:

```bash
uv run python demo.py "how do these papers handle long context?"
```

## What lands in Langfuse

Every run carries token usage and cost per generation, plus `user_id` /
`session_id` / `tags` on the trace for filtering. The shape depends on what the
coordinator decides to call — the default question mentions impact, so it routes
through the analyst and yields a 14-observation tree:

```
[SPAN] demo-run
  [AGENT] research-request                     <- @observe in demo.py
    [CHAIN] invocation
      [AGENT] agent_run [research_coordinator]
        [GENERATION] call_llm
          [TOOL] search_papers
        [GENERATION] call_llm
          [TOOL] citation_analyst
            [CHAIN] invocation
              [AGENT] agent_run [citation_analyst]
                [GENERATION] call_llm
                  [TOOL] compute_citation_stats
                [GENERATION] call_llm
        [GENERATION] call_llm
```

Ask something with no citation angle (`"what does the corpus say about long
context?"`) and the analyst never fires — the coordinator just calls
`fetch_paper_details` twice. Watching that branch change in the trace is the
point of the exercise.

`demo.py` shows the two Langfuse SDK pieces worth knowing:

- `@observe()` opens a root span so the ADK spans have a parent to nest under.
- `propagate_attributes(...)` attaches `user_id` / `session_id` / `tags` /
  `metadata` to that span *and everything beneath it*. This is what makes traces
  filterable by user or session in the UI.
- `langfuse.flush()` before exit. Spans are batched on a background thread, so
  without it a short-lived script's last trace never arrives.

## Gotchas worth knowing

**Gemini free tier is 5 requests/minute.** One run of this agent makes exactly 5
LLM calls, so two runs back-to-back will 429. Wait a minute between runs, or use
a billed key.

**`docker-compose.override.yml` remaps host ports.** Upstream publishes MinIO on
`9090`, Postgres on `5432`, and Redis on `6379`, all of which collide with other
things on the machine this was built on. The override moves them to `9190`/`15432`/`56379`.
Compose merges `ports:` by *appending*, so the `!override` tag is required —
without it you get both the old and new bindings and the conflict remains.
`docker-compose.yml` itself is vendored verbatim from the Langfuse repo so it
stays easy to update.

**`DATABASE_URL` must embed `POSTGRES_PASSWORD`.** Compose defaults it to
`postgres:postgres`; the moment you set a real `POSTGRES_PASSWORD`, migrations
fail with Prisma `P1000` unless `DATABASE_URL` carries the same password.
Percent-encode it if it has characters outside `[A-Za-z0-9_-]`.

**Env var names drift.** `LANGFUSE_BASE_URL` supersedes `LANGFUSE_HOST` (still
honored, deprecated). `GOOGLE_GENAI_USE_ENTERPRISE` supersedes
`GOOGLE_GENAI_USE_VERTEXAI` in `google-genai` ≥ 2.10.

## Langfuse Cloud instead

Skip `docker compose` entirely. In `.env`, drop the `LANGFUSE_INIT_*` and infra
blocks, set `LANGFUSE_BASE_URL=https://cloud.langfuse.com` (or the `us.` / `jp.` /
`hipaa.` regional host), and paste the keys from your project's settings page.
No code changes.

## Layout

```
docker-compose.yml            vendored from the langfuse repo, unmodified
docker-compose.override.yml   local port remaps
demo.py                       runs one turn, prints the trace URL
research_agent/
  observability.py            the whole Langfuse integration
  agent.py                    coordinator + nested citation_analyst
  tools.py                    three function tools over a fixed corpus
```

## Versions

Pinned floors in `pyproject.toml`; this was built and verified against
`langfuse` 4.13.2, `google-adk` 2.4.0, `openinference-instrumentation-google-adk`
0.1.17, and the `langfuse/langfuse:3` server image.

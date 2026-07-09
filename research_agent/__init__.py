"""Research agent package.

`adk web` / `adk run` discover the agent by importing this package and reading
`root_agent`. Instrumenting here (non-strict) means the ADK dev UI is traced
too, not just `demo.py`.
"""

from .observability import init_observability

init_observability(strict=False)

from .agent import root_agent  # noqa: E402  (must follow instrumentation)

__all__ = ["root_agent"]

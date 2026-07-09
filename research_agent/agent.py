"""A two-level research agent, shaped to produce an interesting Langfuse trace.

    research_coordinator            (LLM)
    |- search_papers                (tool)
    |- fetch_paper_details          (tool)
    `- citation_analyst             (AgentTool -> nested LLM)
       `- compute_citation_stats    (tool)

The coordinator delegates to the analyst via AgentTool rather than `sub_agents`
so that it stays in control of the conversation and the analyst shows up as a
nested span underneath it. That nesting is the thing worth looking at in the
Langfuse UI -- a flat single-agent trace wouldn't show it.
"""

from __future__ import annotations

import os

from google.adk.agents import Agent
from google.adk.tools import AgentTool

from .tools import compute_citation_stats, fetch_paper_details, search_papers

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")


def _create_citation_analyst() -> Agent:
    """Build the analyst. A factory, not a module-level instance.

    ADK agents hold a parent pointer, so reusing one instance across two parents
    raises "agent already has a parent".
    """
    return Agent(
        name="citation_analyst",
        model=MODEL,
        description=(
            "Computes citation statistics for a set of papers and explains what "
            "they show. Give it a list of paper_ids."
        ),
        instruction=(
            "You are a bibliometrics analyst.\n"
            "Call compute_citation_stats with the paper_ids you were given.\n"
            "Then summarize the numbers in two or three sentences: the total, how "
            "citations are distributed across years, and which paper dominates.\n"
            "Quote the actual figures. Never invent a citation count."
        ),
        tools=[compute_citation_stats],
    )


root_agent = Agent(
    name="research_coordinator",
    model=MODEL,
    description="Answers questions about the research paper corpus.",
    instruction=(
        "You are a research assistant with access to a small corpus of NLP papers.\n"
        "\n"
        "Work in this order:\n"
        "1. Call search_papers to find papers relevant to the user's topic.\n"
        "2. Call fetch_paper_details on the papers that look most relevant, to get "
        "their abstracts.\n"
        "3. If the user asks anything about citations, impact, or influence, hand the "
        "paper_ids to the citation_analyst tool. Do not do the arithmetic yourself.\n"
        "\n"
        "Then answer in prose. Cite papers by title, not by id. If search_papers "
        "returns no results, say so plainly and mention which topics the corpus "
        "does cover -- do not invent papers."
    ),
    tools=[
        search_papers,
        fetch_paper_details,
        AgentTool(_create_citation_analyst()),
    ],
)

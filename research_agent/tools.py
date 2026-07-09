"""Tools for the research agent.

The corpus is a fixed, in-memory dict rather than a real search index. This demo
exists to show what an ADK run looks like in Langfuse, so the corpus is kept
local to make runs reproducible and to keep a flaky network call off the demo
path.

ADK derives each tool's JSON schema from its signature and docstring, so every
parameter needs a type hint and no default, and the docstring must describe the
args the model is expected to fill in.
"""

_PAPERS: dict[str, dict] = {
    "rag-2020": {
        "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
        "year": 2020,
        "citations": 4821,
        "keywords": ["rag", "retrieval", "generation", "knowledge"],
        "abstract": (
            "Combines a parametric seq2seq model with a non-parametric dense vector "
            "index of Wikipedia, retrieving passages at generation time."
        ),
    },
    "colbert-2020": {
        "title": "ColBERT: Efficient and Effective Passage Search via Contextualized Late Interaction",
        "year": 2020,
        "citations": 1930,
        "keywords": ["retrieval", "ranking", "late-interaction", "search"],
        "abstract": (
            "Introduces late interaction, encoding query and document separately and "
            "deferring their comparison to a cheap MaxSim operator."
        ),
    },
    "fid-2021": {
        "title": "Leveraging Passage Retrieval with Generative Models for Open Domain QA",
        "year": 2021,
        "citations": 1204,
        "keywords": ["rag", "retrieval", "question-answering", "fusion"],
        "abstract": (
            "Fusion-in-Decoder encodes retrieved passages independently and fuses them "
            "in the decoder, scaling gracefully with passage count."
        ),
    },
    "self-rag-2023": {
        "title": "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection",
        "year": 2023,
        "citations": 612,
        "keywords": ["rag", "self-reflection", "critique", "retrieval"],
        "abstract": (
            "Trains a model to emit reflection tokens deciding when to retrieve and "
            "whether its own output is supported by the retrieved evidence."
        ),
    },
    "hyde-2022": {
        "title": "Precise Zero-Shot Dense Retrieval without Relevance Labels",
        "year": 2022,
        "citations": 487,
        "keywords": ["retrieval", "zero-shot", "hypothetical-documents", "embeddings"],
        "abstract": (
            "HyDE generates a hypothetical answer document, embeds it, and uses that "
            "embedding to retrieve real documents without any relevance labels."
        ),
    },
    "lost-middle-2023": {
        "title": "Lost in the Middle: How Language Models Use Long Contexts",
        "year": 2023,
        "citations": 1533,
        "keywords": ["long-context", "evaluation", "retrieval", "attention"],
        "abstract": (
            "Shows model accuracy degrades when relevant information sits in the middle "
            "of a long input context, forming a U-shaped performance curve."
        ),
    },
}


def search_papers(topic: str) -> dict:
    """Search the research corpus for papers matching a topic.

    Args:
        topic: A free-text topic, for example "retrieval" or "long context".
            Matched against each paper's title and keywords.

    Returns:
        A dict with 'status' and a 'papers' list of {paper_id, title, year}.
    """
    needle = topic.lower().strip()
    terms = [t for t in needle.replace("-", " ").split() if t]

    hits = []
    for paper_id, paper in _PAPERS.items():
        haystack = f"{paper['title']} {' '.join(paper['keywords'])}".lower()
        if any(term in haystack for term in terms):
            hits.append({"paper_id": paper_id, "title": paper["title"], "year": paper["year"]})

    if not hits:
        return {
            "status": "no_results",
            "papers": [],
            "message": f"No papers matched {topic!r}. Known topics: rag, retrieval, long context.",
        }

    hits.sort(key=lambda p: p["year"])
    return {"status": "success", "papers": hits}


def fetch_paper_details(paper_id: str) -> dict:
    """Fetch the abstract and citation count for one paper.

    Args:
        paper_id: The identifier returned by search_papers, for example "rag-2020".

    Returns:
        A dict with 'status' and, on success, the paper's full record.
    """
    paper = _PAPERS.get(paper_id)
    if paper is None:
        return {
            "status": "not_found",
            "message": f"Unknown paper_id {paper_id!r}. Call search_papers first.",
        }

    return {"status": "success", "paper": {"paper_id": paper_id, **paper}}


def compute_citation_stats(paper_ids: list[str]) -> dict:
    """Compute citation statistics across a set of papers.

    Args:
        paper_ids: Identifiers to aggregate over, for example ["rag-2020", "fid-2021"].

    Returns:
        A dict with 'status' and, on success, a 'stats' object holding the total,
        mean, and per-year breakdown, plus the most-cited paper.
    """
    known = [pid for pid in paper_ids if pid in _PAPERS]
    unknown = [pid for pid in paper_ids if pid not in _PAPERS]

    if not known:
        return {
            "status": "not_found",
            "message": f"None of {paper_ids!r} are known papers.",
        }

    citations = {pid: _PAPERS[pid]["citations"] for pid in known}
    total = sum(citations.values())

    by_year: dict[int, int] = {}
    for pid in known:
        year = _PAPERS[pid]["year"]
        by_year[year] = by_year.get(year, 0) + _PAPERS[pid]["citations"]

    top_id = max(citations, key=lambda pid: citations[pid])

    return {
        "status": "success",
        "stats": {
            "paper_count": len(known),
            "total_citations": total,
            "mean_citations": round(total / len(known), 1),
            "citations_by_year": dict(sorted(by_year.items())),
            "most_cited": {
                "paper_id": top_id,
                "title": _PAPERS[top_id]["title"],
                "citations": citations[top_id],
            },
        },
        "skipped_unknown_ids": unknown,
    }

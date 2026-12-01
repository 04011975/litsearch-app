from __future__ import annotations

from collections.abc import Awaitable, Callable

from app.connector_capabilities import get_required_result_window
from app.connectors.semantic_scholar import MAX_PAGE_SIZE
from app.models.paper import Paper


async def collect_semantic_scholar_relevance(
    *,
    limit: int,
    fetch_page: Callable[
        [int, int],
        Awaitable[tuple[list[Paper], int]],
    ],
) -> list[Paper]:
    """Collect unique papers in their original relevance order."""

    result_window = get_required_result_window(
        "semantic_scholar",
        "relevance",
    )

    effective_limit = max(0, min(int(limit), result_window))

    if effective_limit == 0:
        return []

    page_size = min(MAX_PAGE_SIZE, result_window)
    papers: list[Paper] = []
    seen_ids: set[str] = set()

    page = 1

    while (page - 1) * page_size < result_window:
        batch, total = await fetch_page(page, page_size)

        for paper in batch:
            paper_id = (paper.id or "").strip()

            if not paper_id or paper_id in seen_ids:
                continue

            seen_ids.add(paper_id)
            papers.append(paper)

            if len(papers) >= effective_limit:
                return papers

        if page * page_size >= min(total, result_window):
            break

        page += 1

    return papers

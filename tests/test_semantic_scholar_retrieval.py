import asyncio

import pytest

from app.models.paper import Paper
from app.services.semantic_scholar_retrieval import (
    collect_semantic_scholar_relevance,
)


def test_collect_relevance_multiple_pages():
    calls = []

    async def fake_fetch_page(page, n):
        calls.append((page, n))
        offset = (page - 1) * n

        papers = [
            Paper(
                id=f"ss-{i}",
                source="semantic_scholar",
                title=f"Test paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
            )
            for i in range(offset + 1, min(offset + n, 1000) + 1)
        ]

        return papers, 1000

    papers = asyncio.run(
        collect_semantic_scholar_relevance(
            limit=250,
            fetch_page=fake_fetch_page,
        )
    )

    assert len(papers) == 250
    assert calls == [(1, 100), (2, 100), (3, 100)]

    assert [paper.id for paper in papers] == [
        f"ss-{i}" for i in range(1, 251)
    ]

    assert len({paper.id for paper in papers}) == 250


def test_collect_relevance_skips_duplicate_and_missing_ids():
    calls = []

    def make_paper(paper_id):
        return Paper(
            id=paper_id,
            source="semantic_scholar",
            title=f"Test paper {paper_id}",
            authors=["Test Author"],
            journal="Test Journal",
            year=2025,
        )

    async def fake_fetch_page(page, n):
        calls.append((page, n))

        if page == 1:
            return [
                make_paper("ss-1"),
                make_paper("ss-2"),
                make_paper("ss-2"),
                make_paper(""),
            ], 200

        if page == 2:
            return [
                make_paper("ss-1"),
                make_paper("ss-3"),
                make_paper("ss-4"),
            ], 200

        pytest.fail("Unexpected page requested")

    papers = asyncio.run(
        collect_semantic_scholar_relevance(
            limit=4,
            fetch_page=fake_fetch_page,
        )
    )

    assert calls == [(1, 100), (2, 100)]

    assert [paper.id for paper in papers] == [
        "ss-1",
        "ss-2",
        "ss-3",
        "ss-4",
    ]


def test_collect_relevance_continues_after_empty_filtered_page():
    calls = []

    def make_paper(paper_id):
        return Paper(
            id=paper_id,
            source="semantic_scholar",
            title=f"Test paper {paper_id}",
            authors=["Test Author"],
            journal="Test Journal",
            year=2025,
            abstract="Test abstract",
        )

    async def fake_fetch_page(page, n):
        calls.append((page, n))

        if page == 1:
            return [make_paper("ss-1")], 300

        if page == 2:
            return [], 300

        if page == 3:
            return [
                make_paper("ss-201"),
                make_paper("ss-202"),
            ], 300

        pytest.fail("Unexpected page requested")

    papers = asyncio.run(
        collect_semantic_scholar_relevance(
            limit=3,
            fetch_page=fake_fetch_page,
        )
    )

    assert calls == [(1, 100), (2, 100), (3, 100)]

    assert [paper.id for paper in papers] == [
        "ss-1",
        "ss-201",
        "ss-202",
    ]


@pytest.mark.parametrize(
    "requested_limit, expected_count",
    [
        (999, 999),
        (1000, 1000),
        (1001, 1000),
    ],
)
def test_collect_relevance_respects_result_window(
    requested_limit,
    expected_count,
):
    calls = []

    async def fake_fetch_page(page, n):
        calls.append((page, n))
        offset = (page - 1) * n

        papers = [
            Paper(
                id=f"ss-{i}",
                source="semantic_scholar",
                title=f"Test paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
            )
            for i in range(offset + 1, offset + n + 1)
        ]

        return papers, 5000

    papers = asyncio.run(
        collect_semantic_scholar_relevance(
            limit=requested_limit,
            fetch_page=fake_fetch_page,
        )
    )

    assert len(papers) == expected_count

    assert calls == [
        (page, 100) for page in range(1, 11)
    ]

    assert [paper.id for paper in papers] == [
        f"ss-{i}" for i in range(1, expected_count + 1)
    ]


def test_collect_relevance_stops_when_results_exhausted():
    calls = []

    async def fake_fetch_page(page, n):
        calls.append((page, n))
        offset = (page - 1) * n

        papers = [
            Paper(
                id=f"ss-{i}",
                source="semantic_scholar",
                title=f"Test paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
            )
            for i in range(
                offset + 1,
                min(offset + n, 135) + 1,
            )
        ]

        return papers, 135

    papers = asyncio.run(
        collect_semantic_scholar_relevance(
            limit=250,
            fetch_page=fake_fetch_page,
        )
    )

    assert len(papers) == 135

    assert calls == [(1, 100), (2, 100)]

    assert [paper.id for paper in papers] == [
        f"ss-{i}" for i in range(1, 136)
    ]


def test_collect_relevance_zero_limit_skips_fetch():
    calls = []

    async def fake_fetch_page(page, n):
        calls.append((page, n))
        pytest.fail("Connector must not be called for limit=0")

    papers = asyncio.run(
        collect_semantic_scholar_relevance(
            limit=0,
            fetch_page=fake_fetch_page,
        )
    )

    assert papers == []
    assert calls == []


def test_collect_relevance_propagates_connector_error():
    calls = []

    async def fake_fetch_page(page, n):
        calls.append((page, n))

        if page == 1:
            return [
                Paper(
                    id="ss-1",
                    source="semantic_scholar",
                    title="Test paper 1",
                    authors=["Test Author"],
                    journal="Test Journal",
                    year=2025,
                )
            ], 300

        if page == 2:
            raise RuntimeError("Simulated connector failure")

        pytest.fail("Unexpected page requested")

    with pytest.raises(
        RuntimeError,
        match="Simulated connector failure",
    ):
        asyncio.run(
            collect_semantic_scholar_relevance(
                limit=250,
                fetch_page=fake_fetch_page,
            )
        )

    assert calls == [(1, 100), (2, 100)]

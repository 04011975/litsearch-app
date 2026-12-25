from __future__ import annotations

from unittest.mock import patch

import pytest

from app.jobs.export_tasks import (
    ExportMetrics,
    _fetch_crossref_export_records,
    _new_cache_stats,
)


@pytest.fixture(autouse=True)
def crossref_export_batch_size(monkeypatch):
    monkeypatch.setattr(
        "app.jobs.export_tasks.CROSSREF_EXPORT_BATCH_SIZE",
        100,
    )


@pytest.mark.anyio
@patch("app.jobs.export_tasks.crossref_search")
async def test_fetch_crossref_export_records_passes_abstract_filter(
    mock_crossref_search,
) -> None:
    mock_crossref_search.return_value = ([], 0)

    await _fetch_crossref_export_records(
        r=None,
        job_id="test-job",
        source="crossref",
        q="cancer",
        sort="relevance",
        limit=20,
        meta={
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": "1",
        },
        tenant_id="test-tenant",
        cache_stats=_new_cache_stats(),
        metrics=ExportMetrics(),
    )

    assert mock_crossref_search.call_count == 1

    call = mock_crossref_search.call_args

    assert call.kwargs["year_min"] == 2020
    assert call.kwargs["year_max"] == 2025
    assert call.kwargs["has_abstract"] is True


@pytest.mark.anyio
@patch("app.jobs.export_tasks.crossref_search")
async def test_fetch_crossref_export_records_disables_abstract_filter(
    mock_crossref_search,
) -> None:
    mock_crossref_search.return_value = ([], 0)

    await _fetch_crossref_export_records(
        r=None,
        job_id="test-job",
        source="crossref",
        q="cancer",
        sort="relevance",
        limit=20,
        meta={
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": "0",
        },
        tenant_id="test-tenant",
        cache_stats=_new_cache_stats(),
        metrics=ExportMetrics(),
    )

    assert mock_crossref_search.call_count == 1
    assert mock_crossref_search.call_args.kwargs["has_abstract"] is False


@pytest.mark.anyio
@patch("app.jobs.export_tasks.crossref_search")
async def test_fetch_crossref_export_records_propagates_api_error(
    mock_crossref_search,
) -> None:
    from app.connectors.crossref import CrossrefSearchError
    from app.models.paper import Paper

    first_batch = [
        Paper(
            id=f"10.1234/async-{i}",
            source="crossref",
            title=f"Crossref async article {i}",
            authors=["Jane Doe"],
            journal="Example Journal",
            year=2025,
            doi=f"10.1234/async-{i}",
        )
        for i in range(100)
    ]

    mock_crossref_search.side_effect = [
        (first_batch, 200),
        CrossrefSearchError(
            "Crossref search failed (HTTP 503)."
        ),
    ]

    with pytest.raises(
        CrossrefSearchError,
        match="HTTP 503",
    ):
        await _fetch_crossref_export_records(
            r=None,
            job_id="test-job",
            source="crossref",
            q="cancer",
            sort="relevance",
            limit=200,
            meta={
                "year_min": "2020",
                "year_max": "2025",
                "has_abstract": "1",
            },
            tenant_id="test-tenant",
            cache_stats=_new_cache_stats(),
            metrics=ExportMetrics(),
        )

    assert mock_crossref_search.call_count == 2

    first_call, second_call = (
        mock_crossref_search.call_args_list
    )

    assert first_call.kwargs["page"] == 1
    assert second_call.kwargs["page"] == 2

    for call in (first_call, second_call):
        assert call.kwargs["n"] == 100
        assert call.kwargs["year_min"] == 2020
        assert call.kwargs["year_max"] == 2025
        assert call.kwargs["has_abstract"] is True


@pytest.mark.anyio
async def test_run_export_job_marks_crossref_failure() -> None:
    from unittest.mock import AsyncMock

    from app.connectors.crossref import CrossrefSearchError
    from app.jobs.export_tasks import run_export_job

    job_id = "test-crossref-failed-job"

    redis = AsyncMock()
    redis.hgetall.return_value = {
        b"source": b"crossref",
        b"q": b"cancer",
        b"sort": b"relevance",
        b"limit": b"200",
        b"fmt": b"csv",
        b"download_token": b"test-token",
        b"tenant_id": b"test-tenant",
        b"year_min": b"2020",
        b"year_max": b"2025",
        b"has_abstract": b"1",
    }

    error = CrossrefSearchError(
        "Crossref search failed (HTTP 503)."
    )

    with (
        patch(
            "app.jobs.export_tasks.set_job_progress",
            new_callable=AsyncMock,
        ) as mock_progress,
        patch(
            "app.jobs.export_tasks._fetch_crossref_export_records",
            new_callable=AsyncMock,
        ) as mock_fetch,
        patch(
            "app.jobs.export_tasks.mark_job_error",
            new_callable=AsyncMock,
        ) as mock_mark_error,
    ):
        mock_fetch.side_effect = error

        result = await run_export_job(
            {"redis": redis},
            job_id=job_id,
        )

    assert result["ok"] is False
    assert result["status"] == "failed"
    assert result["job_id"] == job_id
    assert result["error"] == repr(error)

    redis.hgetall.assert_awaited_once_with(
        f"export:job:{job_id}"
    )

    mock_progress.assert_awaited()
    mock_fetch.assert_awaited_once()

    mock_mark_error.assert_awaited_once_with(
        redis,
        job_id,
        source="crossref",
        collected=0,
        limit=200,
        error=repr(error),
    )


@pytest.mark.anyio
@patch("app.jobs.export_tasks.crossref_search")
async def test_fetch_crossref_export_records_collects_unique_dois_in_order(
    mock_crossref_search,
) -> None:
    from app.models.paper import Paper

    def make_batch(start: int, stop: int) -> list[Paper]:
        return [
            Paper(
                id=f"10.1234/crossref-{i}",
                source="crossref",
                title=f"Crossref article {i}",
                authors=["Jane Doe"],
                journal="Example Journal",
                year=2025,
                doi=f"10.1234/crossref-{i}",
            )
            for i in range(start, stop)
        ]

    mock_crossref_search.side_effect = [
        (make_batch(0, 100), 300),
        (make_batch(90, 190), 300),
        (make_batch(190, 290), 300),
    ]

    papers, metadata = await _fetch_crossref_export_records(
        r=None,
        job_id="test-crossref-unique-job",
        source="crossref",
        q="cancer",
        sort="relevance",
        limit=200,
        meta={},
        tenant_id="test-tenant",
        cache_stats=_new_cache_stats(),
        metrics=ExportMetrics(),
    )

    actual_dois = [paper.doi for paper in papers]

    expected_dois = [
        f"10.1234/crossref-{i}"
        for i in range(200)
    ]

    assert len(papers) == 200
    assert len(set(actual_dois)) == 200
    assert actual_dois == expected_dois

    assert mock_crossref_search.call_count == 3

    assert [
        call.kwargs["page"]
        for call in mock_crossref_search.call_args_list
    ] == [1, 2, 3]

    assert all(
        call.kwargs["n"] == 100
        for call in mock_crossref_search.call_args_list
    )

    assert metadata["duplicates_skipped"] == 10

@pytest.mark.anyio
@patch("app.jobs.export_tasks.crossref_search")
async def test_fetch_crossref_export_records_stops_when_results_exhausted(
    mock_crossref_search,
) -> None:
    from app.models.paper import Paper

    batch = [
        Paper(
            id=f"10.1234/crossref-{i}",
            source="crossref",
            title=f"Crossref article {i}",
            authors=["Jane Doe"],
            journal="Example Journal",
            year=2025,
            doi=f"10.1234/crossref-{i}",
        )
        for i in range(100)
    ]

    mock_crossref_search.side_effect = [
        (batch, 200),
        (batch, 200),
    ]

    papers, metadata = await _fetch_crossref_export_records(
        r=None,
        job_id="test-crossref-exhausted-job",
        source="crossref",
        q="cancer",
        sort="relevance",
        limit=200,
        meta={},
        tenant_id="test-tenant",
        cache_stats=_new_cache_stats(),
        metrics=ExportMetrics(),
    )

    assert len(papers) == 100
    assert len({paper.doi for paper in papers}) == 100
    assert [paper.doi for paper in papers] == [
        f"10.1234/crossref-{i}"
        for i in range(100)
    ]

    assert mock_crossref_search.call_count == 2
    assert metadata["total_count"] == 200
    assert metadata["pages_fetched"] == 2
    assert metadata["duplicates_skipped"] == 100

@pytest.mark.anyio
@patch("app.jobs.export_tasks.CROSSREF_BASIC_PAGING_LIMIT", 200)
@patch("app.jobs.export_tasks.crossref_search")
async def test_fetch_crossref_export_records_respects_result_window(
    mock_crossref_search,
) -> None:
    from app.models.paper import Paper

    batch = [
        Paper(
            id=f"10.1234/crossref-{i}",
            source="crossref",
            title=f"Crossref article {i}",
            authors=["Jane Doe"],
            journal="Example Journal",
            year=2025,
            doi=f"10.1234/crossref-{i}",
        )
        for i in range(100)
    ]

    mock_crossref_search.side_effect = [
        (batch, 50000),
        (batch, 50000),
    ]

    papers, metadata = await _fetch_crossref_export_records(
        r=None,
        job_id="test-crossref-result-window-job",
        source="crossref",
        q="cancer",
        sort="relevance",
        limit=200,
        meta={},
        tenant_id="test-tenant",
        cache_stats=_new_cache_stats(),
        metrics=ExportMetrics(),
    )

    assert len(papers) == 100
    assert len({paper.doi for paper in papers}) == 100

    assert mock_crossref_search.call_count == 2
    assert metadata["total_count"] == 50000
    assert metadata["pages_fetched"] == 2

    assert [
        call.kwargs["page"]
        for call in mock_crossref_search.call_args_list
    ] == [1, 2]

    assert metadata["duplicates_skipped"] == 100


@pytest.mark.anyio
@patch("app.jobs.export_tasks.crossref_search")
async def test_fetch_crossref_export_records_uses_large_batches(
    mock_crossref_search,
    monkeypatch,
) -> None:
    from app.models.paper import Paper

    monkeypatch.setattr(
        "app.jobs.export_tasks.CROSSREF_EXPORT_BATCH_SIZE",
        1000,
    )

    def make_batch(start: int, stop: int) -> list[Paper]:
        return [
            Paper(
                id=f"10.1234/crossref-{i}",
                source="crossref",
                title=f"Crossref article {i}",
                authors=["Jane Doe"],
                journal="Example Journal",
                year=2025,
                abstract="Example abstract",
                doi=f"10.1234/crossref-{i}",
            )
            for i in range(start, stop)
        ]

    mock_crossref_search.side_effect = [
        (make_batch(0, 1000), 3000),
        (make_batch(990, 1990), 3000),
        (make_batch(1990, 2990), 3000),
    ]

    papers, metadata = await _fetch_crossref_export_records(
        r=None,
        job_id="test-crossref-large-batch-job",
        source="crossref",
        q="cancer",
        sort="relevance",
        limit=2000,
        meta={
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": "1",
        },
        tenant_id="test-tenant",
        cache_stats=_new_cache_stats(),
        metrics=ExportMetrics(),
    )

    actual_dois = [paper.doi for paper in papers]

    expected_dois = [
        f"10.1234/crossref-{i}"
        for i in range(2000)
    ]

    assert len(papers) == 2000
    assert len(set(actual_dois)) == 2000
    assert actual_dois == expected_dois

    assert mock_crossref_search.call_count == 3

    assert [
        call.kwargs["page"]
        for call in mock_crossref_search.call_args_list
    ] == [1, 2, 3]

    for call in mock_crossref_search.call_args_list:
        assert call.kwargs["n"] == 1000
        assert call.kwargs["max_rows"] == 1000
        assert call.kwargs["sort"] == "relevance"
        assert call.kwargs["year_min"] == 2020
        assert call.kwargs["year_max"] == 2025
        assert call.kwargs["has_abstract"] is True

    assert metadata["total_count"] == 3000
    assert metadata["pages_fetched"] == 3
    assert metadata["duplicates_skipped"] == 10


@pytest.mark.anyio
@pytest.mark.parametrize("enabled", [True, False])
@patch("app.jobs.export_tasks.crossref_search")
async def test_crossref_export_filters_empty_abstracts(
    mock_crossref_search,
    enabled,
):
    from app.models.paper import Paper

    def make_paper(i, abstract):
        return Paper(
            id=f"10.1234/article-{i}",
            source="crossref",
            title=f"Article {i}",
            year=2024,
            doi=f"10.1234/article-{i}",
            abstract=abstract,
        )

    mock_crossref_search.side_effect = [
        ([
            make_paper(1, None),
            make_paper(2, "Abstract 2"),
            make_paper(3, "Abstract 3"),
        ], 6),
        ([
            make_paper(2, "Abstract 2"),
            make_paper(4, "Abstract 4"),
            make_paper(5, None),
        ], 6),
    ]

    papers, metadata = await _fetch_crossref_export_records(
        r=None,
        job_id="test-crossref-abstract-job",
        source="crossref",
        q="cancer",
        sort="relevance",
        limit=3,
        meta={"has_abstract": "1" if enabled else "0"},
        tenant_id="test-tenant",
        cache_stats=_new_cache_stats(),
        metrics=ExportMetrics(),
    )

    expected = [2, 3, 4] if enabled else [1, 2, 3]

    assert [p.doi for p in papers] == [
        f"10.1234/article-{i}" for i in expected
    ]
    assert mock_crossref_search.call_count == (2 if enabled else 1)
    assert metadata["duplicates_skipped"] == (1 if enabled else 0)

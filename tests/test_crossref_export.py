from __future__ import annotations

from unittest.mock import patch

import pytest

from app.jobs.export_tasks import (
    ExportMetrics,
    _fetch_crossref_export_records,
    _new_cache_stats,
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

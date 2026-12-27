import asyncio

import pytest

from app.jobs import export_tasks


def test_europe_pmc_async_export_passes_mesh_mode(monkeypatch):
    captured = {}

    async def fake_set_job_progress(*args, **kwargs):
        return None

    async def fake_throttle_or_sleep(*args, **kwargs):
        return None

    async def fake_cache_get_json(*args, **kwargs):
        return None

    async def fake_cache_set_json(*args, **kwargs):
        return None

    def fake_europe_pmc_search(*args, **kwargs):
        captured.update(kwargs)
        return [], 0, None

    monkeypatch.setattr(
        export_tasks,
        "set_job_progress",
        fake_set_job_progress,
    )
    monkeypatch.setattr(
        export_tasks,
        "_throttle_or_sleep",
        fake_throttle_or_sleep,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_set_json",
        fake_cache_set_json,
    )
    monkeypatch.setattr(
        export_tasks,
        "europe_pmc_search",
        fake_europe_pmc_search,
    )

    asyncio.run(
        export_tasks._fetch_europe_pmc_export_records(
            r=object(),
            job_id="test-job",
            source="europe_pmc",
            q="cancer",
            sort="relevance",
            limit=10,
            meta={
                "year_min": "",
                "year_max": "",
                "has_abstract": "0",
                "mesh": "Humans|Adolescent",
                "mesh_mode": "and",
            },
            tenant_id="test-tenant",
            cache_stats={
                "cache_hit_batches": 0,
                "cache_miss_batches": 0,
                "cache_hit_records": 0,
                "api_fetched_records": 0,
                "epmc_page_cache_hit_batches": 0,
                "epmc_page_cache_miss_batches": 0,
                "epmc_page_cache_hit_records": 0,
                "epmc_api_fetched_records": 0,
                "epmc_pages_fetched": 0,
            },
            metrics=object(),
        )
    )

    assert captured["mesh"] == "Humans|Adolescent"
    assert captured["mesh_mode"] == "and"


def test_europe_pmc_async_export_cache_key_includes_mesh_mode(monkeypatch):
    captured_payloads = []

    def fake_cache_key(prefix, payload):
        if prefix == "cache:epmc:export":
            captured_payloads.append(dict(payload))
        return "cache:epmc:export:test"

    async def fake_set_job_progress(*args, **kwargs):
        return None

    async def fake_throttle_or_sleep(*args, **kwargs):
        return None

    async def fake_cache_get_json(*args, **kwargs):
        return None

    async def fake_cache_set_json(*args, **kwargs):
        return None

    def fake_europe_pmc_search(*args, **kwargs):
        return [], 0, None

    monkeypatch.setattr(export_tasks, "_cache_key", fake_cache_key)
    monkeypatch.setattr(
        export_tasks,
        "set_job_progress",
        fake_set_job_progress,
    )
    monkeypatch.setattr(
        export_tasks,
        "_throttle_or_sleep",
        fake_throttle_or_sleep,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_set_json",
        fake_cache_set_json,
    )
    monkeypatch.setattr(
        export_tasks,
        "europe_pmc_search",
        fake_europe_pmc_search,
    )

    asyncio.run(
        export_tasks._fetch_europe_pmc_export_records(
            r=object(),
            job_id="test-job",
            source="europe_pmc",
            q="cancer",
            sort="relevance",
            limit=10,
            meta={
                "year_min": "",
                "year_max": "",
                "has_abstract": "0",
                "mesh": "Humans|Adolescent",
                "mesh_mode": "and",
            },
            tenant_id="test-tenant",
            cache_stats={
                "cache_hit_batches": 0,
                "cache_miss_batches": 0,
                "cache_hit_records": 0,
                "api_fetched_records": 0,
                "epmc_page_cache_hit_batches": 0,
                "epmc_page_cache_miss_batches": 0,
                "epmc_page_cache_hit_records": 0,
                "epmc_api_fetched_records": 0,
                "epmc_pages_fetched": 0,
            },
            metrics=object(),
        )
    )

    assert captured_payloads
    assert captured_payloads[0]["mesh"] == "Humans|Adolescent"
    assert captured_payloads[0]["mesh_mode"] == "and"


@pytest.mark.parametrize(
    "error_message",
    [
        "Europe PMC timed out",
        "Europe PMC temporary failure (HTTP 503)",
    ],
    ids=["timeout", "http-503"],
)
def test_europe_pmc_async_export_propagates_temporary_error(
    monkeypatch,
    error_message,
):
    from app.connectors.europe_pmc import EuropePmcTemporaryError

    api_calls = []
    cache_writes = []

    async def fake_async_noop(*args, **kwargs):
        return None

    async def fake_cache_get_json(*args, **kwargs):
        return None

    async def fake_cache_set_json(*args, **kwargs):
        cache_writes.append((args, kwargs))

    def fake_europe_pmc_search(*args, **kwargs):
        api_calls.append((args, kwargs))
        raise EuropePmcTemporaryError(error_message)

    monkeypatch.setattr(
        export_tasks,
        "set_job_progress",
        fake_async_noop,
    )
    monkeypatch.setattr(
        export_tasks,
        "_throttle_or_sleep",
        fake_async_noop,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_set_json",
        fake_cache_set_json,
    )
    monkeypatch.setattr(
        export_tasks,
        "europe_pmc_search",
        fake_europe_pmc_search,
    )

    with pytest.raises(EuropePmcTemporaryError) as exc_info:
        asyncio.run(
            export_tasks._fetch_europe_pmc_export_records(
                r=object(),
                job_id="test-job",
                source="europe_pmc",
                q="cancer",
                sort="relevance",
                limit=10,
                meta={
                    "year_min": "",
                    "year_max": "",
                    "has_abstract": "0",
                    "mesh": "",
                    "mesh_mode": "or",
                },
                tenant_id="test-tenant",
                cache_stats={
                    "cache_hit_batches": 0,
                    "cache_miss_batches": 0,
                    "cache_hit_records": 0,
                    "api_fetched_records": 0,
                    "epmc_page_cache_hit_batches": 0,
                    "epmc_page_cache_miss_batches": 0,
                    "epmc_page_cache_hit_records": 0,
                    "epmc_api_fetched_records": 0,
                    "epmc_pages_fetched": 0,
                },
                metrics=object(),
            )
        )

    assert str(exc_info.value) == error_message
    assert len(api_calls) == 1
    assert cache_writes == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "error_message",
    [
        "Europe PMC timed out",
        "Europe PMC temporary failure (HTTP 503)",
    ],
    ids=["timeout", "http-503"],
)
async def test_run_export_job_marks_europe_pmc_failure(
    error_message,
) -> None:
    from unittest.mock import AsyncMock, patch

    from app.connectors.europe_pmc import EuropePmcTemporaryError
    from app.jobs.export_tasks import run_export_job

    job_id = "test-europe-pmc-failed-job"

    redis = AsyncMock()
    redis.hgetall.return_value = {
        b"source": b"europe_pmc",
        b"q": b"cancer",
        b"sort": b"relevance",
        b"limit": b"200",
        b"fmt": b"csv",
        b"download_token": b"test-token",
        b"tenant_id": b"test-tenant",
        b"year_min": b"2020",
        b"year_max": b"2025",
        b"has_abstract": b"1",
        b"mesh": b"",
        b"mesh_mode": b"or",
    }

    error = EuropePmcTemporaryError(error_message)

    with (
        patch(
            "app.jobs.export_tasks.set_job_progress",
            new_callable=AsyncMock,
        ) as mock_progress,
        patch(
            "app.jobs.export_tasks._fetch_europe_pmc_export_records",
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
        source="europe_pmc",
        collected=0,
        limit=200,
        error=repr(error),
    )


def test_semantic_scholar_async_relevance_export_multiple_pages(
    monkeypatch,
):
    from app.models.paper import Paper

    calls = []

    async def fake_async_noop(*args, **kwargs):
        return None

    def fake_search_semantic_scholar(
        q,
        *,
        page=1,
        n=10,
        year_min=None,
        year_max=None,
        has_abstract=False,
    ):
        calls.append((page, n))

        # Simulate the connector's actual page-size limit.
        n = max(1, min(int(n), 100))
        offset = (page - 1) * n

        papers = [
            Paper(
                id=f"ss-bulk-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar bulk paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
                doi=f"10.1234/ss-bulk-{i}",
                abstract="Test abstract",
            )
            for i in range(offset + 1, min(offset + n, 1000) + 1)
        ]

        return papers, 1000

    monkeypatch.setenv(
        "SEMANTIC_SCHOLAR_EXPORT_BATCH_SIZE",
        "100",
    )

    for name in (
        "set_job_progress",
        "_throttle_or_sleep",
        "_cache_get_json",
        "_cache_set_json",
    ):
        monkeypatch.setattr(
            export_tasks,
            name,
            fake_async_noop,
        )

    monkeypatch.setattr(
        export_tasks,
        "search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    papers, summary = asyncio.run(
        export_tasks._fetch_semantic_scholar_export_records(
            r=object(),
            job_id="test-ss-relevance-export",
            source="semantic_scholar",
            q="semantic scholar bulk pagination regression",
            sort="relevance",
            limit=250,
            meta={
                "year_min": "",
                "year_max": "",
                "has_abstract": "0",
            },
            tenant_id="test-tenant",
            cache_stats=export_tasks._new_cache_stats(),
            metrics=export_tasks.ExportMetrics(),
        )
    )

    assert len(papers) == 250
    assert calls == [(1, 100), (2, 100), (3, 100)]

    assert [p.id for p in papers] == [
        f"10.1234/ss-bulk-{i}" for i in range(1, 251)
    ]

    assert summary["ss_mode_for_summary"] == "relevance"
    assert summary["ss_effective_limit"] == 250
    assert summary["requested_limit"] == 250


def test_semantic_scholar_async_relevance_export_page_cache(
    monkeypatch,
):
    from app.models.paper import Paper

    monkeypatch.setenv("SEMANTIC_SCHOLAR_EXPORT_CACHE_TTL_S", "600")

    calls = []
    cache = {}
    cache_writes = []
    throttle_calls = []

    async def fake_async_noop(*args, **kwargs):
        return None

    async def fake_cache_get_json(r, key):
        return cache.get(key)

    async def fake_cache_set_json(r, key, payload, ttl_s):
        cache[key] = payload
        cache_writes.append((key, payload, ttl_s))

    async def fake_throttle_or_sleep(*args, **kwargs):
        throttle_calls.append((args, kwargs))


    def fake_search_semantic_scholar(
        q,
        *,
        page=1,
        n=10,
        year_min=None,
        year_max=None,
        has_abstract=False,
    ):
        calls.append((page, n))

        n = max(1, min(int(n), 100))
        offset = (page - 1) * n

        papers = [
            Paper(
                id=f"ss-cache-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar cache paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
                doi=f"10.1234/ss-cache-{i}",
                abstract="Test abstract",
            )
            for i in range(offset + 1, min(offset + n, 250) + 1)
        ]

        return papers, 250

    monkeypatch.setattr(
        export_tasks,
        "set_job_progress",
        fake_async_noop,
    )

    monkeypatch.setattr(
        export_tasks,
        "_cache_get_json",
        fake_cache_get_json,
    )

    monkeypatch.setattr(
        export_tasks,
        "_cache_set_json",
        fake_cache_set_json,
    )

    monkeypatch.setattr(
        export_tasks,
        "_throttle_or_sleep",
        fake_throttle_or_sleep,
    )

    monkeypatch.setattr(
        export_tasks,
        "search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    cold_cache_stats = export_tasks._new_cache_stats()

    cold_papers, cold_summary = asyncio.run(
        export_tasks._fetch_semantic_scholar_export_records(
            r=object(),
            job_id="test-ss-relevance-cold-cache",
            source="semantic_scholar",
            q="semantic scholar relevance cache regression",
            sort="relevance",
            limit=350,
            meta={
                "year_min": "",
                "year_max": "",
                "has_abstract": "0",
            },
            tenant_id="test-tenant",
            cache_stats=cold_cache_stats,
            metrics=export_tasks.ExportMetrics(),
        )
    )

    assert len(cold_papers) == 250

    assert calls == [
        (1, 100),
        (2, 100),
        (3, 100),
    ]

    assert [p.id for p in cold_papers] == [
        f"10.1234/ss-cache-{i}" for i in range(1, 251)
    ]

    assert cold_summary["ss_mode_for_summary"] == "relevance"
    assert cold_summary["ss_effective_limit"] == 350
    assert cold_summary["requested_limit"] == 350

    assert len(cache) == 3
    assert len(cache_writes) == 3

    assert [
        len(payload["papers"])
        for _, payload, _ in cache_writes
    ] == [100, 100, 50]

    assert all(
        payload["total"] == 250
        for _, payload, _ in cache_writes
    )

    assert all(
        ttl_s == 600
        for _, _, ttl_s in cache_writes
    )

    assert len(throttle_calls) == 6

    calls.clear()
    cache_writes.clear()
    throttle_calls.clear()

    warm_cache_stats = export_tasks._new_cache_stats()

    warm_papers, warm_summary = asyncio.run(
        export_tasks._fetch_semantic_scholar_export_records(
            r=object(),
            job_id="test-ss-relevance-warm-cache",
            source="semantic_scholar",
            q="semantic scholar relevance cache regression",
            sort="relevance",
            limit=350,
            meta={
                "year_min": "2020",
                "year_max": "2024",
                "has_abstract": "0",
            },
            tenant_id="test-tenant",
            cache_stats=warm_cache_stats,
            metrics=export_tasks.ExportMetrics(),
        )
    )

    assert len(warm_papers) == 250

    assert [p.id for p in warm_papers] == [
        p.id for p in cold_papers
    ]

    assert [p.to_dict() for p in warm_papers] == [
        p.to_dict() for p in cold_papers
    ]

    assert warm_summary == cold_summary

    assert calls == []
    assert cache_writes == []
    assert throttle_calls == []

    assert len(cache) == 3

    assert cold_cache_stats["cache_hit_batches"] == 0
    assert cold_cache_stats["cache_miss_batches"] == 3
    assert cold_cache_stats["cache_hit_records"] == 0
    assert cold_cache_stats["api_fetched_records"] == 250

    assert warm_cache_stats["cache_hit_batches"] == 3
    assert warm_cache_stats["cache_miss_batches"] == 0
    assert warm_cache_stats["cache_hit_records"] == 250
    assert warm_cache_stats["api_fetched_records"] == 0

    expected_cache_keys = {
        export_tasks._cache_key(
            "cache:semantic_scholar:relevance:export:v2",
            {
                "q": "semantic scholar relevance cache regression",
                "page": page,
                "n": 100,
                "sort": "relevance",
                "year_min": None,
                "year_max": None,
                "has_abstract": False,
            },
        )
        for page in (1, 2, 3)
    }

    assert len(expected_cache_keys) == 3
    assert set(cache.keys()) == expected_cache_keys

    assert all(
        key.startswith(
            "cache:semantic_scholar:relevance:export:v2:"
        )
        for key in cache
    )


def test_semantic_scholar_async_relevance_export_ignores_legacy_cache(
    monkeypatch,
):
    from app.models.paper import Paper

    calls = []
    cache_reads = []
    cache_writes = []

    query = "semantic scholar legacy cache regression"

    legacy_key = export_tasks._cache_key(
        "cache:semantic_scholar:export",
        {
            "q": query,
            "page": 1,
            "n": 250,
            "sort": "relevance",
            "year_min": None,
            "year_max": None,
            "has_abstract": False,
        },
    )

    legacy_papers = [
        Paper(
            id=f"ss-legacy-{i}",
            source="semantic_scholar",
            title=f"Legacy cached paper {i}",
            authors=["Legacy Author"],
            journal="Legacy Journal",
            year=2024,
            doi=f"10.1234/ss-legacy-{i}",
            abstract="Legacy cached abstract",
        )
        for i in range(1, 101)
    ]

    legacy_payload = {
        "papers": [
            export_tasks._paper_to_dict_safe(p)
            for p in legacy_papers
        ],
    }

    cache = {
        legacy_key: legacy_payload,
    }

    async def fake_async_noop(*args, **kwargs):
        return None

    async def fake_cache_get_json(r, key):
        cache_reads.append(key)
        return cache.get(key)

    async def fake_cache_set_json(r, key, payload, ttl_s):
        cache[key] = payload
        cache_writes.append((key, payload, ttl_s))

    def fake_search_semantic_scholar(
        q,
        *,
        page=1,
        n=10,
        year_min=None,
        year_max=None,
        has_abstract=False,
    ):
        calls.append((page, n))

        n = max(1, min(int(n), 100))
        offset = (page - 1) * n

        papers = [
            Paper(
                id=f"ss-fresh-{i}",
                source="semantic_scholar",
                title=f"Fresh Semantic Scholar paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
                doi=f"10.1234/ss-fresh-{i}",
                abstract="Fresh test abstract",
            )
            for i in range(offset + 1, min(offset + n, 250) + 1)
        ]

        return papers, 250

    monkeypatch.setattr(
        export_tasks,
        "set_job_progress",
        fake_async_noop,
    )

    monkeypatch.setattr(
        export_tasks,
        "_throttle_or_sleep",
        fake_async_noop,
    )

    monkeypatch.setattr(
        export_tasks,
        "_cache_get_json",
        fake_cache_get_json,
    )

    monkeypatch.setattr(
        export_tasks,
        "_cache_set_json",
        fake_cache_set_json,
    )

    monkeypatch.setattr(
        export_tasks,
        "search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    cache_stats = export_tasks._new_cache_stats()

    papers, summary = asyncio.run(
        export_tasks._fetch_semantic_scholar_export_records(
            r=object(),
            job_id="test-ss-relevance-legacy-cache",
            source="semantic_scholar",
            q=query,
            sort="relevance",
            limit=250,
            meta={
                "year_min": "",
                "year_max": "",
                "has_abstract": "0",
            },
            tenant_id="test-tenant",
            cache_stats=cache_stats,
            metrics=export_tasks.ExportMetrics(),
        )
    )

    assert len(papers) == 250
    assert calls == [(1, 100), (2, 100), (3, 100)]

    assert [p.id for p in papers] == [
        f"10.1234/ss-fresh-{i}"
        for i in range(1, 251)
    ]

    assert summary["ss_mode_for_summary"] == "relevance"
    assert summary["ss_effective_limit"] == 250
    assert summary["requested_limit"] == 250

    assert legacy_key not in cache_reads
    assert cache[legacy_key] == legacy_payload

    assert len(cache_reads) == 3
    assert len(cache_writes) == 3
    assert len(cache) == 4

    assert all(
        key.startswith(
            "cache:semantic_scholar:relevance:export:v2:"
        )
        for key in cache_reads
    )

    assert all(
        key.startswith(
            "cache:semantic_scholar:relevance:export:v2:"
        )
        for key, _, _ in cache_writes
    )

    assert [
        len(payload["papers"])
        for _, payload, _ in cache_writes
    ] == [100, 100, 50]

    assert all(
        payload["total"] == 250
        for _, payload, _ in cache_writes
    )

    assert cache_stats["cache_hit_batches"] == 0
    assert cache_stats["cache_miss_batches"] == 3
    assert cache_stats["cache_hit_records"] == 0
    assert cache_stats["api_fetched_records"] == 250

@pytest.mark.parametrize(
    "requested_limit, expected_count",
    [
        (999, 999),
        (1000, 1000),
        (1001, 1000),
    ],
)
def test_semantic_scholar_async_relevance_export_result_window(
    monkeypatch,
    requested_limit,
    expected_count,
):
    from app.models.paper import Paper

    calls = []


    def fake_search_semantic_scholar(
        q,
        *,
        page=1,
        n=10,
        year_min=None,
        year_max=None,
        has_abstract=False,
    ):
        calls.append((page, n))

        n = max(1, min(int(n), 100))
        offset = (page - 1) * n

        papers = [
            Paper(
                id=f"ss-window-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar window paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
                doi=f"10.1234/ss-window-{i}",
                abstract="Test abstract",
            )
            for i in range(
                offset + 1,
                min(offset + n, 5000) + 1,
            )
        ]

        return papers, 5000


    async def fake_async_noop(*args, **kwargs):
        return None

    for name in (
        "set_job_progress",
        "_throttle_or_sleep",
        "_cache_get_json",
        "_cache_set_json",
    ):
        monkeypatch.setattr(
            export_tasks,
            name,
            fake_async_noop,
        )

    monkeypatch.setattr(
        export_tasks,
        "search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    papers, summary = asyncio.run(
        export_tasks._fetch_semantic_scholar_export_records(
            r=object(),
            job_id="test-ss-relevance-result-window",
            source="semantic_scholar",
            q="semantic scholar relevance result window regression",
            sort="relevance",
            limit=requested_limit,
            meta={
                "year_min": "",
                "year_max": "",
                "has_abstract": "0",
            },
            tenant_id="test-tenant",
            cache_stats=export_tasks._new_cache_stats(),
            metrics=export_tasks.ExportMetrics(),
        )
    )

    assert len(papers) == expected_count

    assert calls == [
        (page, 100)
        for page in range(1, 11)
    ]

    assert [p.id for p in papers] == [
        f"10.1234/ss-window-{i}"
        for i in range(1, expected_count + 1)
    ]

    assert summary["ss_mode_for_summary"] == "relevance"
    assert summary["requested_limit"] == requested_limit
    assert summary["ss_effective_limit"] == expected_count


def test_europe_pmc_async_export_uses_batches_of_200(monkeypatch):
    from app.models.paper import Paper

    monkeypatch.setenv("EPMC_EXPORT_BATCH_SIZE", "200")

    api_calls = []

    async def fake_async_noop(*args, **kwargs):
        return None

    async def fake_cache_get_json(*args, **kwargs):
        return None

    def fake_europe_pmc_search(*args, **kwargs):
        n = kwargs["n"]
        cursor = kwargs["cursor"]

        start = {
            "*": 0,
            "cursor-200": 200,
            "cursor-400": 400,
        }[cursor]

        api_calls.append((n, cursor))

        papers = [
            Paper(
                id=str(10000000 + i),
                source="europe_pmc",
                title=f"Test publication {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
                doi=f"10.1234/test-{i}",
            )
            for i in range(start, start + n)
        ]

        return papers, 1000, f"cursor-{start + n}"

    monkeypatch.setattr(
        export_tasks,
        "set_job_progress",
        fake_async_noop,
    )
    monkeypatch.setattr(
        export_tasks,
        "_throttle_or_sleep",
        fake_async_noop,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        export_tasks,
        "_cache_set_json",
        fake_async_noop,
    )
    monkeypatch.setattr(
        export_tasks,
        "europe_pmc_search",
        fake_europe_pmc_search,
    )

    cache_stats = {
        "cache_hit_batches": 0,
        "cache_miss_batches": 0,
        "cache_hit_records": 0,
        "api_fetched_records": 0,
        "epmc_page_cache_hit_batches": 0,
        "epmc_page_cache_miss_batches": 0,
        "epmc_page_cache_hit_records": 0,
        "epmc_api_fetched_records": 0,
        "epmc_pages_fetched": 0,
    }

    papers, cursor_info = asyncio.run(
        export_tasks._fetch_europe_pmc_export_records(
            r=object(),
            job_id="test-job",
            source="europe_pmc",
            q="cancer",
            sort="relevance",
            limit=450,
            meta={
                "year_min": "",
                "year_max": "",
                "has_abstract": "0",
                "mesh": "",
                "mesh_mode": "or",
            },
            tenant_id="test-tenant",
            cache_stats=cache_stats,
            metrics=object(),
        )
    )

    assert api_calls == [
        (200, "*"),
        (200, "cursor-200"),
        (50, "cursor-400"),
    ]

    assert len(papers) == 450
    assert len({paper.id for paper in papers}) == 450

    assert [paper.doi for paper in papers] == [
        f"10.1234/test-{i}"
        for i in range(450)
    ]

    assert cache_stats["epmc_pages_fetched"] == 3
    assert cache_stats["epmc_api_fetched_records"] == 450
    assert cache_stats["epmc_page_cache_miss_batches"] == 3
    assert cache_stats["epmc_page_cache_hit_batches"] == 0

    assert cursor_info["cursor"] == "cursor-450"
    assert cursor_info["final_cursor_present"] is True


def test_semantic_scholar_async_relevance_ignores_year_filters(
    monkeypatch,
):
    from app.models.paper import Paper

    calls = []

    async def fake_async_noop(*args, **kwargs):
        return None

    def fake_search_semantic_scholar(
        q,
        *,
        page=1,
        n=10,
        year_min=None,
        year_max=None,
        has_abstract=False,
    ):
        calls.append(
            {
                "year_min": year_min,
                "year_max": year_max,
                "has_abstract": has_abstract,
            }
        )

        return [
            Paper(
                id="ss-year-filter-regression",
                source="semantic_scholar",
                title="Semantic Scholar year filter regression",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
                doi="10.1234/ss-year-filter-regression",
                abstract="Test abstract",
            )
        ], 1

    for name in (
        "set_job_progress",
        "_throttle_or_sleep",
        "_cache_get_json",
        "_cache_set_json",
    ):
        monkeypatch.setattr(
            export_tasks,
            name,
            fake_async_noop,
        )

    monkeypatch.setattr(
        export_tasks,
        "search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    papers, summary = asyncio.run(
        export_tasks._fetch_semantic_scholar_export_records(
            r=object(),
            job_id="test-ss-relevance-year-filters",
            source="semantic_scholar",
            q="semantic scholar year filter regression",
            sort="relevance",
            limit=1,
            meta={
                "year_min": "2020",
                "year_max": "2024",
                "has_abstract": "1",
            },
            tenant_id="test-tenant",
            cache_stats=export_tasks._new_cache_stats(),
            metrics=export_tasks.ExportMetrics(),
        )
    )

    assert calls == [
        {
            "year_min": None,
            "year_max": None,
            "has_abstract": True,
        }
    ]

    assert len(papers) == 1
    assert papers[0].year == 2025
    assert summary["ss_mode_for_summary"] == "relevance"

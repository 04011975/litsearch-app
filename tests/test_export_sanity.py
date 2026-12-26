import io
import zipfile
import pytest

from app.models.paper import Paper


def test_export_pubmed_csv_page(client):
    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "pubmed",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2022",
            "has_abstract": 1,
            "mesh": "",
            "mesh_mode": "or",
        },
    )
    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    text = r.text
    assert "ID,Title,Authors,Journal,Year,DOI,PMCID,URL" in text
    assert len(text.splitlines()) >= 2


def test_export_pubmed_ris_page(client):
    r = client.get(
        "/export/ris",
        params={
            "q": "cancer",
            "source": "pubmed",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2022",
            "has_abstract": 1,
            "mesh": "",
            "mesh_mode": "or",
        },
    )
    assert r.status_code == 200
    assert "application/x-research-info-systems" in r.headers.get("content-type", "")
    text = r.text
    assert "TY  - JOUR" in text
    assert "ER  -" in text


def test_export_openalex_page_passes_abstract_filter(client, monkeypatch):
    calls = []

    def fake_openalex_search(*args, **kwargs):
        calls.append(kwargs)
        return ([], 0)

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["has_abstract"] is True


def test_export_openalex_page_abstract_filter_changes_cache_key(
    client,
    monkeypatch,
):
    cache_payloads = []

    def fake_make_cache_key(prefix, payload):
        if prefix == "export:openalex:page":
            cache_payloads.append(dict(payload))
        return f"{prefix}:test"

    def fake_openalex_search(*args, **kwargs):
        return ([], 0)

    monkeypatch.setattr(
        "app.main.make_cache_key",
        fake_make_cache_key,
    )
    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 0,
        },
    )

    assert r.status_code == 200

    payloads_without_abstract_filter = list(cache_payloads)
    cache_payloads.clear()

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    payloads_with_abstract_filter = list(cache_payloads)

    assert payloads_without_abstract_filter != payloads_with_abstract_filter

@pytest.mark.integration
def test_export_openalex_csv_page(client):
    r = client.get(
        "/export/csv",
        params={
            "q": "machine learning",
            "source": "openalex",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2021",
            "year_max": "2023",
        },
    )
    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    text = r.text
    assert "ID,Title,Authors,Journal,Year,DOI,PMCID,URL" in text
    assert len(text.splitlines()) >= 2


def test_export_openalex_bulk_passes_abstract_filter(client, monkeypatch):
    calls = []

    def fake_openalex_search(*args, **kwargs):
        calls.append(kwargs)
        return ([], 0)

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "bulk",
            "bulk_limit": 20,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["has_abstract"] is True


def test_export_openalex_bulk_abstract_filter_changes_cache_key(
    client,
    monkeypatch,
):
    cache_payloads = []

    def fake_make_cache_key(prefix, payload):
        if prefix == "export:openalex:bulk":
            cache_payloads.append(dict(payload))
        return f"{prefix}:test"

    def fake_openalex_search(*args, **kwargs):
        return ([], 0)

    monkeypatch.setattr(
        "app.main.make_cache_key",
        fake_make_cache_key,
    )
    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "bulk",
            "bulk_limit": 20,
            "sort": "relevance",
            "has_abstract": 0,
        },
    )

    assert r.status_code == 200
    payloads_without_abstract_filter = list(cache_payloads)

    cache_payloads.clear()

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "bulk",
            "bulk_limit": 20,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    payloads_with_abstract_filter = list(cache_payloads)

    assert payloads_without_abstract_filter != payloads_with_abstract_filter


def test_export_epmc_bulk_mesh_mode_changes_cache_key(
    client,
    monkeypatch,
):
    cache_payloads = []

    def fake_make_cache_key(prefix, payload):
        if prefix == "export:epmc:bulk":
            cache_payloads.append(dict(payload))
        return f"{prefix}:test"

    async def fake_europe_pmc_search(*args, **kwargs):
        return [], 0, None

    monkeypatch.setattr(
        "app.main.make_cache_key",
        fake_make_cache_key,
    )
    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    common_params = {
        "q": "cancer",
        "source": "europe_pmc",
        "scope": "bulk",
        "bulk_limit": 20,
        "sort": "relevance",
        "mesh": "Humans|Adolescent",
    }

    r = client.get(
        "/export/csv",
        params={
            **common_params,
            "mesh_mode": "or",
        },
    )

    assert r.status_code == 200
    payloads_or = list(cache_payloads)

    cache_payloads.clear()

    r = client.get(
        "/export/csv",
        params={
            **common_params,
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    payloads_and = list(cache_payloads)

    assert payloads_or
    assert payloads_and
    assert payloads_or != payloads_and


@pytest.mark.integration
def test_export_epmc_csv_page(client):
    r = client.get(
        "/export/csv",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2022",
            "has_abstract": 1,
            "cursor": "*",
        },
    )
    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    text = r.text
    assert "ID,Title,Authors,Journal,Year,DOI,PMCID,URL" in text
    assert len(text.splitlines()) >= 2


@pytest.mark.parametrize("export_format", ["csv", "ris", "xlsx"])
@pytest.mark.parametrize(
    "export_params",
    [
        {"scope": "page", "page": 1, "n": 10, "cursor": "*"},
        {"scope": "page", "page": 2, "n": 10, "cursor": "*"},
        {"scope": "bulk", "bulk_limit": 20},
    ],
    ids=["page", "cursor-advance", "bulk"],
)
@pytest.mark.parametrize(
    "error_message",
    [
        "Europe PMC timed out",
        "Europe PMC temporary failure (HTTP 503)",
    ],
    ids=["timeout", "http-503"],
)
def test_export_epmc_temporary_error_returns_502(
    client,
    monkeypatch,
    export_format,
    export_params,
    error_message,
):
    from app.connectors.europe_pmc import EuropePmcTemporaryError

    calls = []

    async def fake_europe_pmc_search(*args, **kwargs):
        calls.append(kwargs)
        raise EuropePmcTemporaryError(error_message)

    async def fake_cache_get_json(*args, **kwargs):
        return None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )
    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get_json,
    )

    response = client.get(
        f"/export/{export_format}",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "sort": "relevance",
            **export_params,
        },
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Europe PMC export failed because the search request "
        "could not be completed. Please try again later."
    )
    assert len(calls) == 1
    assert "content-disposition" not in response.headers


def test_export_doaj_csv_page(client, monkeypatch):
    def fake_doaj_search(
        q,
        *,
        page=1,
        n=10,
        year_min=None,
        year_max=None,
        has_abstract=False,
    ):
        return (
            [
                Paper(
                    id="doaj-test-1",
                    source="doaj",
                    title="DOAJ export test paper",
                    authors=["Test Author"],
                    journal="Test Journal",
                    year=2025,
                    doi="10.1234/doaj-test",
                    abstract="Test abstract",
                )
            ],
            1,
        )

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/export/csv",
        params={
            "q": "machine learning cancer",
            "source": "doaj",
            "scope": "page",
            "page": 1,
            "n": 10,
            "sort": "relevance",
            "year_min": "2025",
            "year_max": "2025",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")

    text = r.text
    assert "ID,Title,Authors,Journal,Year,DOI,PMCID,URL" in text
    assert "DOAJ export test paper" in text
    assert "10.1234/doaj-test" in text
    assert len(text.splitlines()) >= 2


def test_export_doaj_bulk_requires_async_job(client):
    r = client.get(
        "/export/csv",
        params={
            "q": "machine learning cancer",
            "source": "doaj",
            "scope": "bulk",
            "bulk_limit": 1000,
        },
    )

    assert r.status_code == 400
    assert (
        r.json()["detail"] == "DOAJ bulk export is only available via async export job."
    )


def test_export_semantic_scholar_csv_page(client, monkeypatch):
    def fake_search_semantic_scholar(
        q,
        *,
        page=1,
        n=10,
        year_min=None,
        year_max=None,
        has_abstract=False,
    ):
        return (
            [
                Paper(
                    id="ss-test-1",
                    source="semantic_scholar",
                    title="Semantic Scholar export test paper",
                    authors=["Test Author"],
                    journal="Test Journal",
                    year=2025,
                    doi="10.1234/ss-test",
                    abstract="Test abstract",
                )
            ],
            1,
        )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "machine learning cancer",
            "source": "semantic_scholar",
            "scope": "page",
            "page": 1,
            "n": 10,
            "sort": "relevance",
            "year_min": "2025",
            "year_max": "2025",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")

    text = r.text
    assert "Semantic Scholar export test paper" in text
    assert "10.1234/ss-test" in text
    assert len(text.splitlines()) >= 2


def test_export_pubmed_xlsx_page(client):
    r = client.get(
        "/export/xlsx",
        params={
            "q": "cancer",
            "source": "pubmed",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2022",
            "has_abstract": 1,
            "mesh": "",
            "mesh_mode": "or",
        },
    )
    assert r.status_code == 200
    assert (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        in r.headers.get("content-type", "")
    )

    # simpele sanity check: xlsx is een zip container
    data = io.BytesIO(r.content)
    assert zipfile.is_zipfile(data)


def test_export_pubmed_mesh_mode_preserved_with_mock(client, monkeypatch):
    async def fake_pubmed_search_page(*args, **kwargs):
        class FakeRes:
            pmids = ["12345"]
            count = 1
            webenv = "fake"
            query_key = "1"

        return FakeRes()

    async def fake_pubmed_fetch_details(*args, **kwargs):
        return [
            Paper(
                id="12345",
                source="pubmed",
                title="Mock PubMed Paper",
                authors=["Tester A"],
                journal="Mock Journal",
                year=2021,
                abstract="Mock abstract",
                doi=None,
                pmcid=None,
                url="https://pubmed.ncbi.nlm.nih.gov/12345/",
                mesh_terms=["Humans", "Adolescent"],
                has_full_text=False,
            )
        ]

    monkeypatch.setattr("app.main.pubmed_search_page", fake_pubmed_search_page)
    monkeypatch.setattr("app.main.pubmed_fetch_details", fake_pubmed_fetch_details)

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "pubmed",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2022",
            "has_abstract": 1,
            "mesh": "Humans|Adolescent",
            "mesh_mode": "or",
        },
    )
    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    assert "Mock PubMed Paper" in r.text


def test_export_pubmed_unsupported_date_asc_falls_back_to_relevance(
    client, monkeypatch
):
    received_sorts = []

    async def fake_pubmed_search_page(*args, **kwargs):
        received_sorts.append(kwargs.get("sort"))

        class FakeRes:
            pmids = []
            count = 0
            webenv = "fake"
            query_key = "1"

        return FakeRes()

    monkeypatch.setattr("app.main.pubmed_search_page", fake_pubmed_search_page)

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "pubmed",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "date_asc",
        },
    )

    assert r.status_code == 200
    assert received_sorts == ["relevance"]


def test_export_rejects_empty_query(client):
    r = client.get(
        "/export/csv",
        params={
            "q": "",
            "source": "pubmed",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
        },
    )
    assert r.status_code == 400


def test_export_rejects_unknown_source(client):
    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "unknown_source",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
        },
    )
    assert r.status_code == 422


def test_export_all_sources_csv_page(client, monkeypatch):
    async def fake_build_all_source_results(**kwargs):
        assert kwargs["page"] == 2
        assert kwargs["n"] == 10
        assert kwargs["sort"] == "relevance"
        assert kwargs["snapshot_id"] == "snapshot-test-123"
        assert "redis" in kwargs
        return {
            "papers": [
                Paper(
                    id="all-test-id",
                    source="openalex",
                    title="Mock All Sources Paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/all-test",
                    pmcid=None,
                    url="https://example.org/all-test",
                    mesh_terms=[],
                    has_full_text=False,
                )
            ],
            "all_papers": [],
            "total_count": 1,
            "duplicates_removed": 0,
            "source_counts": {"openalex": 1},
            "failed_sources": [],
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "all",
            "scope": "page",
            "page": 2,
            "n": 10,
            "sort": "relevance",
            "snapshot_id": "snapshot-test-123",
        },
    )

    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    assert "Mock All Sources Paper" in r.text


def test_export_all_sources_ris_page(client, monkeypatch):
    async def fake_build_all_source_results(**kwargs):
        assert kwargs["page"] == 2
        assert kwargs["n"] == 10
        assert kwargs["sort"] == "relevance"
        assert kwargs["snapshot_id"] == "snapshot-test-123"
        assert "redis" in kwargs

        return {
            "papers": [
                Paper(
                    id="all-test-id",
                    source="openalex",
                    title="Mock All Sources Paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Background\n<h4>Methods</h4>Study results",
                    doi="10.1234/all-test",
                    pmcid=None,
                    url="https://example.org/all-test",
                    mesh_terms=[],
                    has_full_text=False,
                )
            ],
            "all_papers": [],
            "total_count": 1,
            "duplicates_removed": 0,
            "source_counts": {"openalex": 1},
            "failed_sources": [],
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/export/ris",
        params={
            "q": "cancer",
            "source": "all",
            "scope": "page",
            "page": 2,
            "n": 10,
            "sort": "relevance",
            "snapshot_id": "snapshot-test-123",
        },
    )

    assert r.status_code == 200
    assert "application/x-research-info-systems" in r.headers.get("content-type", "")
    assert "TY  - JOUR" in r.text
    assert "Mock All Sources Paper" in r.text
    assert "ER  -" in r.text
    assert "AB  - Background Methods Study results" in r.text
    assert "<h4>" not in r.text
    assert "Background\n<h4>" not in r.text


def test_export_all_sources_xlsx_page(client, monkeypatch):
    async def fake_build_all_source_results(**kwargs):
        assert kwargs["page"] == 2
        assert kwargs["n"] == 10
        assert kwargs["sort"] == "relevance"
        assert kwargs["snapshot_id"] == "snapshot-test-123"
        assert "redis" in kwargs

        return {
            "papers": [
                Paper(
                    id="all-test-id",
                    source="openalex",
                    title="Mock All Sources Paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/all-test",
                    pmcid=None,
                    url="https://example.org/all-test",
                    mesh_terms=[],
                    has_full_text=False,
                )
            ],
            "all_papers": [],
            "total_count": 1,
            "duplicates_removed": 0,
            "source_counts": {"openalex": 1},
            "failed_sources": [],
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/export/xlsx",
        params={
            "q": "cancer",
            "source": "all",
            "scope": "page",
            "page": 2,
            "n": 10,
            "sort": "relevance",
            "snapshot_id": "snapshot-test-123",
        },
    )

    assert r.status_code == 200
    assert (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        in r.headers.get("content-type", "")
    )

    data = io.BytesIO(r.content)
    assert zipfile.is_zipfile(data)


def test_export_crossref_page_passes_abstract_filter(client, monkeypatch):
    calls = []

    def fake_crossref_search(*args, **kwargs):
        calls.append(kwargs)
        return ([], 0)

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "crossref",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["has_abstract"] is True


def test_export_crossref_bulk_passes_abstract_filter(client, monkeypatch):
    calls = []

    def fake_crossref_search(*args, **kwargs):
        calls.append(kwargs)
        return ([], 0)

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "crossref",
            "scope": "bulk",
            "bulk_limit": 20,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["has_abstract"] is True


def test_export_all_sources_bulk_requires_async_job(client):
    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "all",
            "scope": "bulk",
            "bulk_limit": 100,
            "page": 1,
            "n": 10,
            "sort": "relevance",
        },
    )

    assert r.status_code == 400
    assert (
        r.json()["detail"]
        == "All-sources bulk export is only available via async export job."
    )


def test_export_semantic_scholar_relevance_bulk_multiple_pages(
    client,
    monkeypatch,
):
    import csv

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

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    monkeypatch.setattr(
        client.app.state,
        "redis",
        None,
        raising=False,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "semantic scholar bulk pagination regression",
            "source": "semantic_scholar",
            "scope": "bulk",
            "sort": "relevance",
            "bulk_limit": 250,
        },
    )

    assert r.status_code == 200

    rows = list(csv.DictReader(io.StringIO(r.text)))

    assert len(rows) == 250
    assert calls == [(1, 100), (2, 100), (3, 100)]

    assert [row["ID"] for row in rows] == [
        f"ss-bulk-{i}" for i in range(1, 251)
    ]


def test_export_semantic_scholar_relevance_bulk_ignores_legacy_cache(
    client,
    monkeypatch,
):
    from app.main import make_cache_key
    from app.models.paper import Paper

    calls = []
    cache_reads = []
    cache_writes = []

    query = "semantic scholar direct legacy cache regression"

    legacy_key = make_cache_key(
        "export:semantic_scholar:bulk",
        {
            "q": query,
            "limit": 250,
            "mode": "relevance",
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

    legacy_payload = [
        p.to_dict()
        for p in legacy_papers
    ]

    cache = {
        legacy_key: legacy_payload,
    }

    async def fake_cache_get_json(redis, key):
        cache_reads.append(key)
        return cache.get(key)

    async def fake_cache_set_json(redis, key, payload, ttl_s):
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
        client.app.state,
        "redis",
        object(),
        raising=False,
    )

    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get_json,
    )

    monkeypatch.setattr(
        "app.main.cache_set_json",
        fake_cache_set_json,
    )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    response = client.get(
        "/export/csv",
        params={
            "q": query,
            "source": "semantic_scholar",
            "scope": "bulk",
            "sort": "relevance",
            "bulk_limit": 250,
        },
    )

    import csv
    import io

    assert response.status_code == 200

    rows = list(csv.DictReader(io.StringIO(response.text)))

    assert len(rows) == 250
    assert calls == [(1, 100), (2, 100), (3, 100)]

    assert [row["ID"] for row in rows] == [
        f"ss-fresh-{i}"
        for i in range(1, 251)
    ]

    assert legacy_key not in cache_reads
    assert cache[legacy_key] == legacy_payload

    new_key = make_cache_key(
        "export:semantic_scholar:relevance:bulk:v2",
        {
            "q": query,
            "limit": 250,
            "mode": "relevance",
            "sort": "relevance",
            "year_min": None,
            "year_max": None,
            "has_abstract": False,
        },
    )

    assert cache_reads == [new_key]
    assert len(cache_writes) == 1
    assert len(cache) == 2

    written_key, written_payload, written_ttl = cache_writes[0]

    assert written_key == new_key
    assert len(written_payload) == 250
    assert written_ttl == 900

    assert cache[new_key] == written_payload

    assert [p["id"] for p in written_payload] == [
        f"ss-fresh-{i}"
        for i in range(1, 251)
    ]


@pytest.mark.parametrize(
    "requested_limit, expected_status, expected_count",
    [
        (999, 200, 999),
        (1000, 200, 1000),
        (1001, 422, 0),
    ],
)
def test_export_semantic_scholar_relevance_bulk_result_window(
    client,
    monkeypatch,
    requested_limit,
    expected_status,
    expected_count,
):
    import csv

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

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    monkeypatch.setattr(
        client.app.state,
        "redis",
        None,
        raising=False,
    )
    r = client.get(
        "/export/csv",
        params={
            "q": "semantic scholar relevance result window regression",
            "source": "semantic_scholar",
            "scope": "bulk",
            "sort": "relevance",
            "bulk_limit": requested_limit,
        },
    )

    assert r.status_code == expected_status

    if expected_status == 422:
        assert calls == []

        assert r.json()["detail"] == (
            "Semantic Scholar relevance export is limited "
            "to the first 1000 results. "
            "Use Most recent first or Oldest first "
            "for larger exports."
        )

        return


    rows = list(csv.DictReader(io.StringIO(r.text)))

    assert len(rows) == expected_count

    assert calls == [
        (page, 100)
        for page in range(1, 11)
    ]

    assert [row["ID"] for row in rows] == [
        f"ss-window-{i}"
        for i in range(1, expected_count + 1)
    ]


@pytest.mark.parametrize(
    ("ui_sort", "api_sort"),
    [
        ("date_desc", "publicationDate:desc"),
        ("date_asc", "publicationDate:asc"),
    ],
)
def test_export_semantic_scholar_chronological_bulk_preserves_cache(
    client,
    monkeypatch,
    ui_sort,
    api_sort,
):
    import csv
    import io

    from app.main import make_cache_key
    from app.models.paper import Paper

    query = "semantic scholar chronological cache regression"

    expected_cache_key = make_cache_key(
        "export:semantic_scholar:bulk:v2",
        {
            "q": query,
            "limit": 250,
            "mode": "bulk",
            "sort": api_sort,
            "year_min": None,
            "year_max": None,
            "has_abstract": False,
        },
    )

    papers = [
        Paper(
            id=f"ss-chronological-{i}",
            source="semantic_scholar",
            title=f"Chronological Paper {i}",
            authors=["Test Author"],
            journal="Test Journal",
            year=2025,
        )
        for i in range(250)
    ]

    cached_results = {
        expected_cache_key: [
            paper.to_dict() for paper in papers
        ],
    }

    cache_reads = []

    async def fake_cache_get_json(redis, key):
        cache_reads.append(key)
        return cached_results.get(key)

    async def unexpected_cache_write(*args, **kwargs):
        pytest.fail(
            "Existing chronological cache must not be rewritten"
        )

    def unexpected_api_call(*args, **kwargs):
        pytest.fail(
            "Existing chronological cache must prevent API calls"
        )

    monkeypatch.setattr(
        client.app.state,
        "redis",
        object(),
        raising=False,
    )

    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get_json,
    )

    monkeypatch.setattr(
        "app.main.cache_set_json",
        unexpected_cache_write,
    )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar_bulk",
        unexpected_api_call,
    )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        unexpected_api_call,
    )

    response = client.get(
        "/export/csv",
        params={
            "q": query,
            "source": "semantic_scholar",
            "scope": "bulk",
            "sort": ui_sort,
            "bulk_limit": 250,
        },
    )

    assert response.status_code == 200
    assert cache_reads == [expected_cache_key]

    rows = list(
        csv.DictReader(io.StringIO(response.text))
    )

    assert len(rows) == 250

    assert [row["ID"] for row in rows] == [
        paper.id for paper in papers
    ]


@pytest.mark.parametrize(
    "page,n",
    [
        (1, 10),
        (200, 5),
        (34, 30),
        (1000, 1),
    ],
)


def test_export_semantic_scholar_relevance_page_ignores_bulk_limit(
    client,
    monkeypatch,
    page,
    n,
):
    import csv
    import io

    from app.models.paper import Paper

    calls = []

    expected_count = min(n, 1000 - (page - 1) * n)

    def fake_search_semantic_scholar(
        q,
        page=1,
        n=10,
        **kwargs,
    ):
        calls.append((page, n))

        papers = [
            Paper(
                id=f"ss-page-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar Page Paper {i}",
                authors=["Test Author"],
                journal="Test Journal",
                year=2025,
            )
            for i in range(expected_count)
        ]

        return papers, 1500

    monkeypatch.setattr(
        client.app.state,
        "redis",
        None,
        raising=False,
    )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_search_semantic_scholar,
    )

    response = client.get(
        "/export/csv",
        params={
            "q": "semantic scholar page limit regression",
            "source": "semantic_scholar",
            "scope": "page",
            "sort": "relevance",
            "page": page,
            "n": n,
            "bulk_limit": 2000,
        },
    )

    assert response.status_code == 200
    assert calls == [(page, n)]

    rows = list(
        csv.DictReader(io.StringIO(response.text))
    )

    assert len(rows) == expected_count

    assert [row["ID"] for row in rows] == [
        f"ss-page-{i}" for i in range(expected_count)
    ]

@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize(
    "page,n",
    [
        (201, 5),
        (35, 30),
    ],
)
def test_export_semantic_scholar_relevance_page_rejects_invalid_offset(
    client,
    monkeypatch,
    page,
    n,
    cached,
):
    from unittest.mock import AsyncMock, Mock

    from app.models.paper import Paper

    cached_papers = [
        Paper(
            id="ss-cached-1",
            source="semantic_scholar",
            title="Cached Semantic Scholar Paper",
            authors=["Test Author"],
            journal="Test Journal",
            year=2025,
        ).to_dict()
    ]

    fake_cache_get = AsyncMock(
        return_value=cached_papers if cached else None
    )

    fake_search = Mock(return_value=([], 1500))

    monkeypatch.setattr(
        client.app.state,
        "redis",
        object(),
        raising=False,
    )

    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get,
    )

    monkeypatch.setattr(
        "app.main.cache_set_json",
        AsyncMock(),
    )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_search,
    )

    response = client.get(
        "/export/csv",
        params={
            "q": "semantic scholar invalid page regression",
            "source": "semantic_scholar",
            "scope": "page",
            "sort": "relevance",
            "page": page,
            "n": n,
        },
    )

    assert response.status_code == 422

    fake_cache_get.assert_not_called()
    fake_search.assert_not_called()


@pytest.mark.parametrize(
    "sort,expected_api_sort",
    [
        ("date_desc", "publicationDate:desc"),
        ("date_asc", "publicationDate:asc"),
    ],
)
def test_export_semantic_scholar_chronological_page_beyond_relevance_window(
    client,
    monkeypatch,
    ss_pagination_redis,
    sort,
    expected_api_sort,
):
    import csv
    import io
    import json

    from unittest.mock import Mock
    from app.models.paper import Paper
    from app.services.semantic_scholar_pagination import (
        SemanticScholarPageState,
        build_request_signature,
        page_state_cache_key,
    )

    q = "semantic scholar chronological page regression"
    state_id = "current-page-state"

    papers = [
        Paper(
            id=f"ss-chronological-{i}",
            source="semantic_scholar",
            title=f"Chronological Paper {i}",
            authors=["Test Author"],
            journal="Test Journal",
            year=2025,
        )
        for i in range(5)
    ]

    fake_bulk_search = Mock(
        return_value=(papers, 5000, "next-page-token")
    )

    fake_relevance_search = Mock()

    monkeypatch.setattr(
        "app.services.semantic_scholar_pagination.search_semantic_scholar_bulk",
        fake_bulk_search,
    )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_relevance_search,
    )

    request_signature = build_request_signature(
        q=q,
        sort=expected_api_sort,
        year_min=None,
        year_max=None,
        has_abstract=False,
    )

    state = SemanticScholarPageState(
        batch_id=None,
        offset=0,
        page=201,
        page_size=5,
        previous_state_id="previous-page-state",
        pending_token="current-page-token",
    )

    ss_pagination_redis.data[
        page_state_cache_key(state_id)
    ] = json.dumps(
        {
            "request_signature": request_signature,
            "state": state.to_dict(),
        }
    )

    search_params = {
        "q": q,
        "source": "semantic_scholar",
        "sort": sort,
        "page": 201,
        "n": 5,
        "ss_state": state_id,
    }

    search_response = client.get(
        "/search",
        params=search_params,
    )

    assert search_response.status_code == 200
    assert int(search_response.context["page"]) == 201
    assert search_response.context["ss_state"] == state_id

    ui_ids = [
        paper["id"]
        for paper in search_response.context["papers"]
    ]

    assert ui_ids == [
        paper.id for paper in papers
    ]

    fake_bulk_search.assert_called_once_with(
        q,
        n=1000,
        token="current-page-token",
        sort=expected_api_sort,
        year_min=None,
        year_max=None,
        has_abstract=False,
    )

    fake_bulk_search.reset_mock()

    response = client.get(
        "/export/csv",
        params={
            **search_params,
            "scope": "page",
        },
    )

    assert response.status_code == 200

    fake_bulk_search.assert_not_called()
    fake_relevance_search.assert_not_called()

    rows = list(
        csv.DictReader(io.StringIO(response.text))
    )

    assert len(rows) == 5

    assert [row["ID"] for row in rows] == ui_ids

    assert [row["Title"] for row in rows] == [
        paper.title for paper in papers
    ]


@pytest.mark.parametrize(
    ("sort", "limit", "expected_status"),
    [
        ("relevance", 999, 200),
        ("relevance", 1000, 200),
        ("relevance", 1001, 422),
        ("relevance", 2000, 422),
        ("date_desc", 2000, 200),
        ("date_asc", 2000, 200),
    ],
)
def test_async_export_semantic_scholar_result_window(
    client,
    monkeypatch,
    sort,
    limit,
    expected_status,
):
    from unittest.mock import AsyncMock

    class FakeARQRedis:
        def __init__(self):
            self.hset = AsyncMock()
            self.expire = AsyncMock()
            self.enqueue_job = AsyncMock()

    fake_redis = FakeARQRedis()

    monkeypatch.setattr(
        "app.main.ARQ_REDIS",
        fake_redis,
    )

    response = client.post(
        "/export/job",
        params={
            "q": "semantic scholar export limit regression",
            "source": "semantic_scholar",
            "sort": sort,
            "fmt": "csv",
            "limit": limit,
        },
    )

    assert response.status_code == expected_status

    if expected_status == 422:
        assert "1000" in response.json()["detail"]

        fake_redis.hset.assert_not_awaited()
        fake_redis.expire.assert_not_awaited()
        fake_redis.enqueue_job.assert_not_awaited()

    else:
        data = response.json()

        assert data["status"] == "queued"
        assert data["job_id"]

        fake_redis.hset.assert_awaited_once()
        fake_redis.expire.assert_awaited_once()
        fake_redis.enqueue_job.assert_awaited_once()

        mapping = fake_redis.hset.call_args.kwargs["mapping"]

        assert mapping["limit"] == str(limit)
        assert mapping["sort"] == sort

        fake_redis.enqueue_job.assert_awaited_once_with(
            "run_export_job",
            job_id=data["job_id"],
            _job_id=f"export:{data['job_id']}",
        )


@pytest.mark.parametrize(
    "source,requested_sort,expected_sort",
    [
        ("pubmed", "date_asc", "relevance"),
        ("pubmed", "date_desc", "date_desc"),
        ("pubmed", "relevance", "relevance"),
        ("europe_pmc", "date_asc", "relevance"),
        ("europe_pmc", "date_desc", "relevance"),
        ("europe_pmc", "relevance", "relevance"),
        ("doaj", "date_asc", "relevance"),
        ("doaj", "date_desc", "relevance"),
        ("doaj", "relevance", "relevance"),
    ],
)
def test_async_export_source_sort_validation(
    client,
    monkeypatch,
    source,
    requested_sort,
    expected_sort,
):
    from unittest.mock import AsyncMock

    class FakeARQRedis:
        def __init__(self):
            self.hset = AsyncMock()
            self.expire = AsyncMock()
            self.enqueue_job = AsyncMock()

    fake_redis = FakeARQRedis()

    monkeypatch.setattr(
        "app.main.ARQ_REDIS",
        fake_redis,
    )

    response = client.post(
        "/export/job",
        params={
            "q": "async export sort validation regression",
            "source": source,
            "sort": requested_sort,
            "fmt": "csv",
            "limit": 100,
        },
    )

    assert response.status_code == 200

    fake_redis.hset.assert_awaited_once()

    mapping = fake_redis.hset.call_args.kwargs["mapping"]

    assert mapping["source"] == source
    assert mapping["sort"] == expected_sort

    fake_redis.enqueue_job.assert_awaited_once()


def test_export_crossref_page_api_error_returns_502(
    client, monkeypatch
):
    from app.connectors.crossref import CrossrefSearchError

    calls = []

    def fake_crossref_search(*args, **kwargs):
        calls.append(kwargs)
        raise CrossrefSearchError(
            "Crossref search rate limit exceeded (HTTP 429)."
        )

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "crossref",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 502

    assert r.json()["detail"] == (
        "Crossref export failed because the search "
        "request could not be completed. "
        "Please try again later."
    )

    assert "attachment" not in r.headers.get(
        "content-disposition", ""
    ).lower()

    assert len(calls) == 1
    assert calls[0]["page"] == 1
    assert calls[0]["n"] == 5
    assert calls[0]["has_abstract"] is True


def test_export_crossref_bulk_api_error_returns_502(
    client, monkeypatch
):
    from app.connectors.crossref import CrossrefSearchError
    from app.models.paper import Paper

    calls = []

    def fake_crossref_search(*args, **kwargs):
        calls.append(kwargs)

        if len(calls) == 1:
            papers = [
                Paper(
                    id=f"10.1234/bulk-{i}",
                    source="crossref",
                    title=f"Crossref bulk article {i}",
                    authors=["Jane Doe"],
                    journal="Example Journal",
                    year=2025,
                    doi=f"10.1234/bulk-{i}",
                )
                for i in range(100)
            ]

            return papers, 200

        raise CrossrefSearchError(
            "Crossref search failed (HTTP 503)."
        )

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "crossref",
            "scope": "bulk",
            "bulk_limit": 200,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 502

    assert r.json()["detail"] == (
        "Crossref export failed because the search "
        "request could not be completed. "
        "Please try again later."
    )

    assert "attachment" not in r.headers.get(
        "content-disposition", ""
    ).lower()

    assert "Crossref bulk article" not in r.text

    assert len(calls) == 2

    assert calls[0]["page"] == 1
    assert calls[1]["page"] == 2

    assert calls[0]["n"] == 100
    assert calls[1]["n"] == 100

    assert calls[0]["has_abstract"] is True
    assert calls[1]["has_abstract"] is True


def test_export_crossref_bulk_preserves_pagination_and_record_order(
    client, monkeypatch
):
    import csv
    import io

    from app.models.paper import Paper

    calls = []

    available_papers = [
        Paper(
            id=f"10.1234/pagination-{i}",
            source="crossref",
            title=f"Crossref pagination article {i}",
            authors=["Jane Doe"],
            journal="Example Journal",
            year=2025,
            abstract="Example abstract",
            doi=f"10.1234/pagination-{i}",
        )
        for i in range(1, 301)
    ]

    def fake_crossref_search(*args, **kwargs):
        calls.append(kwargs)

        page = kwargs["page"]
        n = kwargs["n"]

        offset = (page - 1) * n

        return (
            available_papers[offset:offset + n],
            len(available_papers),
        )

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "crossref",
            "scope": "bulk",
            "bulk_limit": 250,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200

    assert len(calls) == 3

    assert [call["page"] for call in calls] == [1, 2, 3]

    assert [call["n"] for call in calls] == [100, 100, 100]

    assert all(
        call["has_abstract"] is True
        for call in calls
    )

    assert all(
        call["sort"] == "relevance"
        for call in calls
    )

    rows = list(
        csv.DictReader(
            io.StringIO(r.text.lstrip("\ufeff"))
        )
    )

    assert len(rows) == 250

    exported_dois = [
        row["DOI"]
        for row in rows
    ]

    expected_dois = [
        f"10.1234/pagination-{i}"
        for i in range(1, 251)
    ]

    assert len(set(exported_dois)) == 250

    assert exported_dois == expected_dois

    assert [
        row["Title"]
        for row in rows
    ] == [
        f"Crossref pagination article {i}"
        for i in range(1, 251)
    ]


def test_export_openalex_page_api_error_returns_503(
    client, monkeypatch
):
    from app.connectors.openalex import OpenAlexTemporaryError

    calls = []

    def fake_openalex_search(*args, **kwargs):
        calls.append(kwargs)

        raise OpenAlexTemporaryError(
            "OpenAlex rate limit exceeded (HTTP 429) after retries"
        )

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 503

    assert r.json()["detail"] == (
        "OpenAlex export temporarily unavailable. "
        "Please try again later."
    )

    assert "attachment" not in r.headers.get(
        "content-disposition", ""
    ).lower()

    assert len(calls) == 1
    assert calls[0]["page"] == 1
    assert calls[0]["n"] == 5
    assert calls[0]["has_abstract"] is True


def test_export_openalex_bulk_api_error_returns_503(
    client, monkeypatch
):
    from app.connectors.openalex import OpenAlexTemporaryError
    from app.models.paper import Paper

    calls = []

    def fake_openalex_search(*args, **kwargs):
        calls.append(kwargs)

        if len(calls) == 1:
            papers = [
                Paper(
                    id=f"W{i + 1}",
                    source="openalex",
                    title=f"OpenAlex bulk article {i}",
                    authors=["Jane Doe"],
                    journal="Example Journal",
                    year=2025,
                    doi=f"10.1234/openalex-bulk-{i}",
                )
                for i in range(200)
            ]

            return papers, 400

        raise OpenAlexTemporaryError(
            "OpenAlex rate limit exceeded (HTTP 429) after retries"
        )

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "bulk",
            "bulk_limit": 400,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 503

    assert r.json()["detail"] == (
        "OpenAlex export temporarily unavailable. "
        "Please try again later."
    )

    assert "attachment" not in r.headers.get(
        "content-disposition", ""
    ).lower()

    assert "OpenAlex bulk article" not in r.text

    assert len(calls) == 2

    assert calls[0]["page"] == 1
    assert calls[1]["page"] == 2

    assert calls[0]["n"] == 200
    assert calls[1]["n"] == 200

    assert calls[0]["has_abstract"] is True
    assert calls[1]["has_abstract"] is True


def test_export_openalex_bulk_uses_fixed_page_size(client, monkeypatch):
    import csv
    import io

    from app.models.paper import Paper

    calls = []

    def fake_openalex_search(q, page, n, **kwargs):
        calls.append((page, n))
        start = (page - 1) * n
        return [
            Paper(
                id=f"W{i}",
                source="openalex",
                title=f"Publication {i}",
                doi=f"10.1234/test.{i}",
                year=2024,
            )
            for i in range(start + 1, start + n + 1)
        ], 1000

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "openalex",
            "scope": "bulk",
            "bulk_limit": 250,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert calls == [(1, 200), (2, 200)]

    rows = list(csv.DictReader(io.StringIO(r.text.lstrip("\ufeff"))))

    assert len(rows) == 250
    assert [row["DOI"] for row in rows] == [
        f"10.1234/test.{i}" for i in range(1, 251)
    ]


@pytest.mark.parametrize(
    "limit,expected_status",
    [
        (1000, 200),
        (1001, 422),
        (2000, 422),
    ],
)
def test_async_export_doaj_result_window(
    client, monkeypatch, limit, expected_status
):
    from unittest.mock import AsyncMock

    class FakeARQRedis:
        def __init__(self):
            self.hset = AsyncMock()
            self.expire = AsyncMock()
            self.enqueue_job = AsyncMock()

    fake_redis = FakeARQRedis()

    monkeypatch.setattr("app.main.ARQ_REDIS", fake_redis)

    response = client.post(
        "/export/job",
        params={
            "q": "doaj export limit regression",
            "source": "doaj",
            "sort": "relevance",
            "fmt": "csv",
            "limit": limit,
        },
    )

    assert response.status_code == expected_status

    if expected_status == 422:
        assert response.json()["detail"] == (
            "DOAJ export is limited to the first 1000 results."
        )

        fake_redis.hset.assert_not_awaited()
        fake_redis.expire.assert_not_awaited()
        fake_redis.enqueue_job.assert_not_awaited()

    else:
        assert response.json()["status"] == "queued"

        fake_redis.hset.assert_awaited_once()
        fake_redis.expire.assert_awaited_once()
        fake_redis.enqueue_job.assert_awaited_once()

        mapping = fake_redis.hset.call_args.kwargs["mapping"]

        assert mapping["limit"] == str(limit)
        assert mapping["source"] == "doaj"
        assert mapping["sort"] == "relevance"


@pytest.mark.parametrize("has_abstract", [0, 1])
def test_export_doaj_page_excludes_empty_abstracts(
    client, monkeypatch, has_abstract
):
    def fake_doaj_search(*args, **kwargs):
        assert kwargs["has_abstract"] is bool(has_abstract)

        return [
            Paper(
                id="d1",
                source="doaj",
                title="DOAJ valid abstract publication",
                year=2024,
                abstract="Valid abstract text",
            ),
            Paper(
                id="d2",
                source="doaj",
                title="DOAJ missing abstract publication",
                year=2024,
                abstract=None,
            ),
            Paper(
                id="d3",
                source="doaj",
                title="DOAJ empty abstract publication",
                year=2024,
                abstract="",
            ),
            Paper(
                id="d4",
                source="doaj",
                title="DOAJ whitespace abstract publication",
                year=2024,
                abstract="   ",
            ),
        ], 4

    monkeypatch.setattr(
        "app.main.doaj_search",
        fake_doaj_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "doaj",
            "scope": "page",
            "page": 1,
            "n": 10,
            "sort": "relevance",
            "has_abstract": has_abstract,
        },
    )

    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    assert "DOAJ valid abstract publication" in r.text

    invalid_titles = [
        "DOAJ missing abstract publication",
        "DOAJ empty abstract publication",
        "DOAJ whitespace abstract publication",
    ]

    for title in invalid_titles:
        if has_abstract:
            assert title not in r.text
        else:
            assert title in r.text

from app.models.paper import Paper

from app.main import _template_base_context

import asyncio
import html
import re
import pytest

def test_search_page_loads(client):
    r = client.get("/search")
    assert r.status_code == 200
    assert "Search Results" in r.text or "LitSearch" in r.text


def test_existing_paper_detail_pages_render(client, monkeypatch):
    import pytest

    sources = (
        "pubmed",
        "europe_pmc",
        "openalex",
        "semantic_scholar",
    )

    async def fake_fetch_detail(source, pid):
        return Paper(
            id=pid,
            source=source,
            title="Existing detail page regression test",
        )

    async def fake_enrich_paper_detail(paper):
        return paper

    monkeypatch.setattr(
        client.app.state,
        "fetch_detail_by_source",
        fake_fetch_detail,
    )
    monkeypatch.setattr(
        client.app.state,
        "enrich_paper_detail",
        fake_enrich_paper_detail,
    )

    for source in sources:
        response = client.get(f"/paper/{source}/12345")

        assert response.status_code == 200, source
        assert "Existing detail page regression test" in response.text


def test_search_rejects_unsupported_lookup_mode(client):
    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "isbn",
            "q": "example",
        },
    )

    assert response.status_code == 422


def test_homepage_offers_exact_doi_lookup(client):
    response = client.get("/")

    assert response.status_code == 200
    assert 'value="crossref"' in response.text
    assert 'name="lookup"' in response.text
    assert 'value="doi"' in response.text
    assert 'id="search_mode"' in response.text
    assert 'value="identifier"' in response.text
    assert 'id="lookup_mode"' in response.text
    assert 'value="doi"' in response.text


def test_exact_doi_lookup_rejects_unsupported_source(client):
    for source in ("pubmed", "crossref"):
        response = client.get(
            "/search",
            params={
                "source": source,
                "lookup": "doi",
                "q": "10.1000/example",
            },
        )

        assert response.status_code == 422
        assert response.json()["detail"] == (
            "Exact DOI lookup is currently supported only for All Sources."
        )


def test_all_sources_exact_doi_lookup_uses_central_pipeline(
    client, monkeypatch
):
    import app.main as main

    calls = []

    async def fake_lookup_doi(identifier):
        calls.append(identifier)

        from app.doi_lookup import DoiLookupResult

        return DoiLookupResult(doi=identifier)

    monkeypatch.setattr(
        main,
        "lookup_doi",
        fake_lookup_doi,
        raising=False,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "doi",
            "q": "https://doi.org/10.1000/Example",
        },
    )

    assert response.status_code == 200
    assert calls == ["10.1000/example"]
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0


def test_all_sources_exact_pmid_lookup_uses_central_pipeline(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import PmidLookupResult

    calls = []

    async def fake_lookup_pmid(identifier):
        calls.append(identifier)
        return PmidLookupResult(pmid=identifier)

    monkeypatch.setattr(
        main,
        "lookup_pmid",
        fake_lookup_pmid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmid",
            "q": " 12345678 ",
        },
    )

    assert response.status_code == 200
    assert calls == ["12345678"]
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0
    assert response.context["lookup"] == "pmid"


def test_all_sources_exact_pmcid_lookup_uses_central_pipeline(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import PmcidLookupResult

    calls = []

    async def fake_lookup_pmcid(identifier):
        calls.append(identifier)
        return PmcidLookupResult(pmcid=identifier)

    monkeypatch.setattr(
        main,
        "lookup_pmcid",
        fake_lookup_pmcid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmcid",
            "q": "  pmc1234567  ",
        },
    )

    assert response.status_code == 200
    assert calls == ["PMC1234567"]
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0
    assert response.context["lookup"] == "pmcid"


def test_all_sources_exact_pmcid_lookup_rejects_invalid_pmcid(
    client, monkeypatch
):
    import app.main as main

    async def fake_lookup_pmcid(identifier):
        raise AssertionError(
            "Invalid PMCID must not trigger central lookup"
        )

    monkeypatch.setattr(
        main,
        "lookup_pmcid",
        fake_lookup_pmcid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmcid",
            "q": "ABC123",
        },
    )

    assert response.status_code == 200
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0
    assert response.context["error"] == "Invalid PMCID identifier."
    assert response.context["lookup"] == "pmcid"


def test_all_sources_exact_pmcid_lookup_displays_found_paper(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import PmcidLookupResult
    from app.models.paper import Paper

    paper = Paper(
        id="PMC1234567",
        source="europe_pmc",
        title="Example PMCID publication",
        pmcid="PMC1234567",
    )

    async def fake_lookup_pmcid(identifier):
        assert identifier == "PMC1234567"
        return PmcidLookupResult(
            pmcid=identifier,
            paper=paper,
            found_in=["europe_pmc"],
        )

    monkeypatch.setattr(
        main,
        "lookup_pmcid",
        fake_lookup_pmcid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmcid",
            "q": "PMC1234567",
        },
    )

    assert response.status_code == 200
    assert response.context["total_count"] == 1
    assert len(response.context["papers"]) == 1
    assert response.context["papers"][0]["title"] == (
        "Example PMCID publication"
    )
    assert response.context["found_in"] == ["europe_pmc"]
    assert response.context["lookup"] == "pmcid"


def test_all_sources_exact_pmcid_lookup_reports_failed_source(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import PmcidLookupResult

    async def fake_lookup_pmcid(identifier):
        assert identifier == "PMC1234567"
        return PmcidLookupResult(
            pmcid=identifier,
            failed_sources=["europe_pmc"],
        )

    monkeypatch.setattr(
        main,
        "lookup_pmcid",
        fake_lookup_pmcid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmcid",
            "q": "PMC1234567",
        },
    )

    assert response.status_code == 200
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0
    assert response.context["failed_sources"] == ["europe_pmc"]
    assert response.context["warning"] == (
        "Exact PMCID lookup could not check these sources: europe_pmc"
    )
    assert response.context["lookup"] == "pmcid"


def test_exact_pmcid_lookup_rejects_unsupported_source(
    client, monkeypatch
):
    import app.main as main

    async def fake_lookup_pmcid(identifier):
        raise AssertionError(
            "Unsupported source must not trigger PMCID lookup"
        )

    monkeypatch.setattr(
        main,
        "lookup_pmcid",
        fake_lookup_pmcid,
    )

    response = client.get(
        "/search",
        params={
            "source": "crossref",
            "lookup": "pmcid",
            "q": "PMC1234567",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Exact PMCID lookup is currently supported only for All Sources."
    )


def test_all_sources_exact_pmid_lookup_rejects_invalid_pmid(
    client, monkeypatch
):
    import app.main as main

    async def fake_lookup_pmid(identifier):
        raise AssertionError(
            "Invalid PMID must not trigger central lookup"
        )

    monkeypatch.setattr(
        main,
        "lookup_pmid",
        fake_lookup_pmid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmid",
            "q": "ABC123",
        },
    )

    assert response.status_code == 200
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0
    assert response.context["error"] == "Invalid PMID identifier."
    assert response.context["lookup"] == "pmid"


def test_all_sources_exact_pmid_lookup_displays_found_paper(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import PmidLookupResult
    from app.models.paper import Paper

    paper = Paper(
        id="12345678",
        source="pubmed",
        title="Example PMID publication",
    )

    async def fake_lookup_pmid(identifier):
        assert identifier == "12345678"
        return PmidLookupResult(
            pmid=identifier,
            paper=paper,
            found_in=["pubmed"],
        )

    monkeypatch.setattr(
        main,
        "lookup_pmid",
        fake_lookup_pmid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmid",
            "q": "12345678",
        },
    )

    assert response.status_code == 200
    assert response.context["total_count"] == 1
    assert len(response.context["papers"]) == 1
    assert response.context["papers"][0]["title"] == (
        "Example PMID publication"
    )
    assert response.context["found_in"] == ["pubmed"]
    assert response.context["lookup"] == "pmid"

def test_all_sources_exact_pmid_lookup_reports_failed_source(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import PmidLookupResult

    async def fake_lookup_pmid(identifier):
        assert identifier == "12345678"
        return PmidLookupResult(
            pmid=identifier,
            failed_sources=["pubmed"],
        )

    monkeypatch.setattr(
        main,
        "lookup_pmid",
        fake_lookup_pmid,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmid",
            "q": "12345678",
        },
    )

    assert response.status_code == 200
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0
    assert response.context["failed_sources"] == ["pubmed"]
    assert response.context["warning"] == (
        "Exact PMID lookup could not check these sources: pubmed"
    )
    assert response.context["lookup"] == "pmid"


def test_exact_pmid_lookup_rejects_unsupported_source(
    client, monkeypatch
):
    import app.main as main

    async def fake_lookup_pmid(identifier):
        raise AssertionError(
            "Unsupported source must not trigger PMID lookup"
        )

    monkeypatch.setattr(
        main,
        "lookup_pmid",
        fake_lookup_pmid,
    )

    response = client.get(
        "/search",
        params={
            "source": "crossref",
            "lookup": "pmid",
            "q": "12345678",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Exact PMID lookup is currently supported only for All Sources."
    )


def test_search_interface_shows_exact_pmid_lookup_option(client):
    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmid",
            "q": "ABC123",
        },
    )

    assert response.status_code == 200

    html = response.text

    assert 'value="identifier"' in html
    assert re.search(
        r'<option[^>]*value="pmid"[^>]*selected',
        html,
    )
    assert 'value="pmid" selected' in html
    assert 'value="" selected' not in html


def test_search_interface_shows_exact_pmcid_lookup_option(client):
    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "pmcid",
            "q": "ABC123",
        },
    )

    assert response.status_code == 200

    html = response.text

    assert 'value="identifier"' in html
    assert re.search(
        r'<option[^>]*value="pmcid"[^>]*selected',
        html,
    )
    assert 'value="pmcid" selected' in html
    assert (
        html.index('<select id="lookup_mode"')
        < html.index('value="pmcid" selected')
        < html.index("</select>", html.index('<select id="lookup_mode"'))
    )
    assert 'value="" selected' not in html


def test_all_sources_exact_doi_lookup_rejects_invalid_doi(
    client, monkeypatch
):
    import app.main as main

    async def fake_lookup_doi(identifier):
        raise AssertionError(
            "Invalid DOI must not trigger central lookup"
        )

    monkeypatch.setattr(
        main,
        "lookup_doi",
        fake_lookup_doi,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "doi",
            "q": "not-a-valid-doi",
        },
    )

    assert response.status_code == 200
    assert response.context["papers"] == []
    assert response.context["total_count"] == 0
    assert response.context["error"] == "Invalid DOI identifier."


def test_all_sources_exact_doi_lookup_displays_found_paper(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import DoiLookupResult

    paper = Paper(
        id="10.1000/example",
        source="pubmed",
        title="All Sources Exact DOI Test Article",
        doi="10.1000/example",
    )

    async def fake_lookup_doi(identifier):
        assert identifier == "10.1000/example"

        return DoiLookupResult(
            doi=identifier,
            paper=paper,
            found_in=["pubmed", "crossref"],
        )

    monkeypatch.setattr(
        main,
        "lookup_doi",
        fake_lookup_doi,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "doi",
            "q": "https://doi.org/10.1000/Example",
        },
    )

    assert response.status_code == 200
    assert "All Sources Exact DOI Test Article" in response.text
    assert response.context["total_count"] == 1
    assert len(response.context["papers"]) == 1
    assert response.context["found_in"] == ["pubmed", "crossref"]


def test_all_sources_exact_doi_lookup_preserves_failed_sources(
    client, monkeypatch
):
    import app.main as main
    from app.doi_lookup import DoiLookupResult

    paper = Paper(
        id="10.1000/example",
        source="pubmed",
        title="DOI Lookup With Partial Source Failure",
        doi="10.1000/example",
    )

    async def fake_lookup_doi(identifier):
        assert identifier == "10.1000/example"

        return DoiLookupResult(
            doi=identifier,
            paper=paper,
            found_in=["pubmed", "crossref"],
            failed_sources=["semantic_scholar"],
        )

    monkeypatch.setattr(
        main,
        "lookup_doi",
        fake_lookup_doi,
    )

    response = client.get(
        "/search",
        params={
            "source": "all",
            "lookup": "doi",
            "q": "10.1000/example",
        },
    )

    assert response.status_code == 200
    assert response.context["total_count"] == 1
    assert response.context["found_in"] == ["pubmed", "crossref"]
    assert response.context["failed_sources"] == ["semantic_scholar"]
    assert "DOI Lookup With Partial Source Failure" in response.text
    assert response.context["warning"] == (
        "Exact DOI lookup could not check these sources: semantic_scholar"
    )
    assert "Exact DOI lookup could not check these sources: semantic_scholar" in response.text


def test_template_context_exposes_semantic_scholar_last_capability(client):
    request = client.get("/search").request

    context = _template_base_context(
        request,
        q="glioblastoma",
        source="semantic_scholar",
        n=5,
        page=2,
        sort="relevance",
        year_min="",
        year_max="",
        has_abstract=0,
        mesh="",
    )

    assert context["supports_last"] is False


def test_template_context_exposes_previous_capability(client):
    request = client.get("/search").request

    context = _template_base_context(
        request,
        q="glioblastoma",
        source="semantic_scholar",
        n=5,
        page=2,
        sort="relevance",
        year_min="",
        year_max="",
        has_abstract=0,
        mesh="",
    )

    assert context["supports_previous"] is True


def test_template_context_exposes_semantic_scholar_mode_year_capability(client):
    request = client.get("/search").request

    relevance_context = _template_base_context(
        request,
        q="glioblastoma",
        source="semantic_scholar",
        n=5,
        page=1,
        sort="relevance",
        year_min="",
        year_max="",
        has_abstract=0,
        mesh="",
        mode="relevance",
    )

    bulk_context = _template_base_context(
        request,
        q="glioblastoma",
        source="semantic_scholar",
        n=5,
        page=1,
        sort="date_desc",
        year_min="2020",
        year_max="2025",
        has_abstract=0,
        mesh="",
        mode="bulk",
    )

    assert relevance_context["supports_year_filter"] is False
    assert bulk_context["supports_year_filter"] is True


def test_template_context_exposes_europe_pmc_mesh_capability(client):
    request = client.get("/search").request

    context = _template_base_context(
        request,
        q="glioblastoma",
        source="europe_pmc",
        n=5,
        page=1,
        sort="relevance",
        year_min="",
        year_max="",
        has_abstract=0,
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    assert context["supports_mesh_filter"] is True
    assert context["mesh_mode"] == "and"


def test_pubmed_search_page_has_results(client):
    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "pubmed",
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
    assert "PubMed" in r.text
    assert "records retrieved" in r.text


def test_pubmed_mesh_mode_preserved_in_html(client, monkeypatch):
    calls = []

    async def fake_pubmed_search_page(*args, **kwargs):
        calls.append(args[0])

        class FakeRes:
            pmids = ["12345"]
            count = 1
            webenv = "fake_webenv"
            query_key = "1"

        return FakeRes()

    async def fake_pubmed_fetch_details(*args, **kwargs):
        return [
            Paper(
                id="12345",
                source="pubmed",
                title="Test paper",
                authors=["Tester A"],
                journal="Test Journal",
                year=2021,
                abstract="Test abstract",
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
        "/search",
        params={
            "q": "cancer",
            "source": "pubmed",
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
    assert 'name="mesh_mode"' in r.text
    assert "MeSH: OR" in r.text
    assert 'value="Humans|Adolescent"' in r.text

    assert len(calls) == 1
    assert calls[0] == (
        '(cancer) AND '
        '("2020"[Date - Publication] : "2022"[Date - Publication]) AND '
        'hasabstract[text] AND '
        '("Humans"[MeSH Terms] OR "Adolescent"[MeSH Terms])'
    )

def test_pubmed_unsupported_date_asc_falls_back_to_relevance(client, monkeypatch):
    received_sorts = []

    async def fake_pubmed_search_page(*args, **kwargs):
        received_sorts.append(kwargs.get("sort"))

        class FakeRes:
            pmids = []
            count = 0
            webenv = "fake_webenv"
            query_key = "1"

        return FakeRes()

    async def fake_pubmed_fetch_details(*args, **kwargs):
        return []

    monkeypatch.setattr(
        "app.main.pubmed_search_page",
        fake_pubmed_search_page,
    )
    monkeypatch.setattr(
        "app.main.pubmed_fetch_details",
        fake_pubmed_fetch_details,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "pubmed",
            "n": 5,
            "sort": "date_asc",
        },
    )

    assert r.status_code == 200
    assert received_sorts == ["relevance"]


def test_pubmed_sort_options_match_capabilities(client, monkeypatch):
    async def fake_pubmed_search_page(*args, **kwargs):
        class FakeRes:
            pmids = []
            count = 0
            webenv = "fake_webenv"
            query_key = "1"

        return FakeRes()

    async def fake_pubmed_fetch_details(*args, **kwargs):
        return []

    monkeypatch.setattr(
        "app.main.pubmed_search_page",
        fake_pubmed_search_page,
    )
    monkeypatch.setattr(
        "app.main.pubmed_fetch_details",
        fake_pubmed_fetch_details,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "pubmed",
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert '<option value="relevance"' in r.text
    assert '<option value="date_desc"' in r.text
    assert '<option value="date_asc"' not in r.text


def test_epmc_search_shows_source(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id="epmc-1",
                source="europe_pmc",
                title="Glioblastoma test paper",
                authors=["Tester A"],
                journal="Test Journal",
                year=2021,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url="https://europepmc.org/article/MED/1",
                mesh_terms=[],
                has_full_text=False,
            )
        ]
        return papers, 1, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2022",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert "Europe PMC" in r.text
    assert "Glioblastoma test paper" in r.text


def test_europe_pmc_previous_navigation_goes_to_previous_page(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"epmc-{i}",
                source="europe_pmc",
                title=f"Europe PMC paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://europepmc.org/article/MED/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(100)
        ]
        return papers, 200, "next-cursor"

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", object())

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 2,
            "n": 5,
            "sort": "relevance",
            "cursor": "*",
        },
    )

    assert r.status_code == 200
    assert ">Previous</a>" in r.text
    assert "page=1" in r.text
    assert ">Last</a>" in r.text

    assert 'id="goto_page_input"' in r.text
    assert 'id="goto_page_input"\n      type="number"\n      name="page"' in r.text
    assert (
        'name="page"\n'
        '      value="2"\n'
        '      min="1"\n'
        '      max="40"\n'
        '      style="width: 5rem;"\n'
        "      disabled" not in r.text
    )


def test_europe_pmc_previous_navigation_preserves_mesh_mode(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"epmc-{i}",
                source="europe_pmc",
                title=f"Europe PMC paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://europepmc.org/article/MED/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(100)
        ]
        return papers, 200, "next-cursor"

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", object())

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 2,
            "n": 5,
            "sort": "relevance",
            "cursor": "*",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    previous_href = (
        r.text.split(">Previous</a>")[0].rsplit('href="', 1)[-1].split('"', 1)[0]
    )

    assert "mesh_mode=and" in previous_href


def test_europe_pmc_cache_key_distinguishes_mesh_mode():
    from app.main import _epmc_cache_key_filtered

    or_key = _epmc_cache_key_filtered(
        "cancer",
        n=10,
        sort="relevance",
        mesh="Humans|Adolescent",
        mesh_mode="or",
    )

    and_key = _epmc_cache_key_filtered(
        "cancer",
        n=10,
        sort="relevance",
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    assert or_key != and_key


def test_europe_pmc_build_key_distinguishes_mesh_mode():
    from app.main import _epmc_build_key_filtered

    or_key = _epmc_build_key_filtered(
        "cancer",
        n=10,
        sort="relevance",
        mesh="Humans|Adolescent",
        mesh_mode="or",
    )
    and_key = _epmc_build_key_filtered(
        "cancer",
        n=10,
        sort="relevance",
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    assert or_key != and_key


def test_europe_pmc_next_navigation_preserves_mesh_mode(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"epmc-{i}",
                source="europe_pmc",
                title=f"Europe PMC paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://europepmc.org/article/MED/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(100)
        ]
        return papers, 200, "next-cursor"

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", object())

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "cursor": "*",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    next_href = r.text.split(">Next</a>")[0].rsplit('href="', 1)[-1].split('"', 1)[0]

    assert "mesh_mode=and" in next_href


def test_europe_pmc_previous_navigation_uses_previous_chunk_cursor(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"epmc-{i}",
                source="europe_pmc",
                title=f"Europe PMC paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://europepmc.org/article/MED/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(100)
        ]
        return papers, 1000, "next-cursor"

    def fake_get_cursor_for_chunk(*args, **kwargs):
        if kwargs.get("chunk") == 1:
            return "previous-chunk-cursor"
        return None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )
    monkeypatch.setattr(
        "app.main._epmc_get_cursor_for_chunk",
        fake_get_cursor_for_chunk,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 101,
            "n": 5,
            "sort": "relevance",
            "cursor": "current-chunk-cursor",
        },
    )

    assert r.status_code == 200
    assert ">Previous</a>" in r.text
    assert "page=100" in r.text
    assert "cursor=previous-chunk-cursor" in r.text


def test_europe_pmc_next_chunk_navigation_preserves_mesh_mode(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"epmc-{i}",
                source="europe_pmc",
                title=f"Europe PMC paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://europepmc.org/article/MED/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(100)
        ]
        return papers, 1000, "next-cursor"

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 100,
            "n": 5,
            "sort": "relevance",
            "cursor": "*",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    next_href = r.text.split(">Next</a>")[0].rsplit('href="', 1)[-1].split('"', 1)[0]

    assert "page=101" in next_href
    assert "cursor=next-cursor" in next_href
    assert "mesh_mode=and" in next_href


def test_europe_pmc_search_compat_forwards_mesh_mode(monkeypatch):
    from app.main import _europe_pmc_search_compat_async

    captured_kwargs = {}

    async def fake_run_sync(func, *args, **kwargs):
        captured_kwargs.update(kwargs)
        return [], 0, None

    monkeypatch.setattr("app.main._run_sync", fake_run_sync)

    asyncio.run(
        _europe_pmc_search_compat_async(
            "cancer",
            n=10,
            cursor="*",
            sort="relevance",
            mesh="Humans|Adolescent",
            mesh_mode="and",
        )
    )

    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"


def test_europe_pmc_search_passes_mesh_mode(
    client,
    monkeypatch,
):
    captured_kwargs = {}
    calls = []

    async def fake_europe_pmc_search(*args, **kwargs):
        calls.append(args)
        captured_kwargs.update(kwargs)
        return [], 0, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "n": 10,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": "1",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"
    assert len(calls) == 1
    assert calls[0] == ("cancer",)
    assert captured_kwargs["n"] == 100
    assert captured_kwargs["sort"] == "relevance"
    assert captured_kwargs["year_min"] == 2020
    assert captured_kwargs["year_max"] == 2025
    assert captured_kwargs["has_abstract"] == 1


def test_europe_pmc_search_passes_mesh_mode_to_template_context(
    client,
    monkeypatch,
):
    captured_context = {}

    async def fake_europe_pmc_search(*args, **kwargs):
        return [], 0, None

    original_template_response = __import__(
        "app.main",
        fromlist=["templates"],
    ).templates.TemplateResponse

    def capture_template_response(request, name, context, *args, **kwargs):
        captured_context.update(context)
        return original_template_response(
            request,
            name,
            context,
            *args,
            **kwargs,
        )

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )
    monkeypatch.setattr(
        "app.main.templates.TemplateResponse",
        capture_template_response,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "n": 10,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured_context["mesh_mode"] == "and"


def test_europe_pmc_shows_mesh_filter_controls(
    client,
    monkeypatch,
):
    async def fake_europe_pmc_search(*args, **kwargs):
        return [], 0, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "n": 10,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert 'id="mesh_input"' in r.text
    assert 'id="mesh_mode"' in r.text


def test_all_sources_does_not_show_partial_mesh_filter_controls(
    client,
    monkeypatch,
):
    async def fake_build_all_source_results(*args, **kwargs):
        return {
            "papers": [],
            "all_papers": [],
            "total_count": 0,
            "duplicates_removed": 0,
            "source_counts": {},
            "failed_sources": [],
            "snapshot_id": "snapshot-test-123",
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "all",
            "n": 10,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert 'id="mesh_input"' not in r.text
    assert 'id="mesh_mode"' not in r.text


def test_europe_pmc_reset_filters_preserves_mesh_parameters(
    client,
    monkeypatch,
):
    async def fake_europe_pmc_search(*args, **kwargs):
        return [], 0, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    reset_href = (
        r.text.split("Reset filters")[0].rsplit('href="', 1)[-1].split('"', 1)[0]
    )

    assert "mesh=" in reset_href
    assert "mesh_mode=or" in reset_href


def test_europe_pmc_goto_page_preserves_mesh_filters(
    client,
    monkeypatch,
):
    async def fake_europe_pmc_search(*args, **kwargs):
        return [], 100, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    goto_form = r.text.split('id="goto_form"', 1)[1].split("</form>", 1)[0]

    assert 'name="mesh" value="Humans|Adolescent"' in goto_form
    assert 'name="mesh_mode" value="and"' in goto_form


def test_europe_pmc_page_export_links_preserve_mesh_filters(
    client,
    monkeypatch,
):
    async def fake_europe_pmc_search(*args, **kwargs):
        return [], 100, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    csv_href = (
        r.text.split(">CSV (current page)</a>")[0]
        .rsplit('href="', 1)[-1]
        .split('"', 1)[0]
    )
    ris_href = (
        r.text.split(">RIS (current page)</a>")[0]
        .rsplit('href="', 1)[-1]
        .split('"', 1)[0]
    )

    for href in (csv_href, ris_href):
        assert "mesh=Humans%7CAdolescent" in href
        assert "mesh_mode=and" in href


def test_europe_pmc_async_export_params_preserve_mesh_filters(
    client,
    monkeypatch,
):
    async def fake_europe_pmc_search(*args, **kwargs):
        return [], 100, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    build_params = r.text.split("function buildParams()", 1)[1].split(
        "return params;", 1
    )[0]

    assert 'params.set("mesh", "Humans|Adolescent");' in build_params
    assert 'params.set("mesh_mode", "and");' in build_params


def test_europe_pmc_empty_query_passes_mesh_mode_to_template_context(
    client,
    monkeypatch,
):
    captured = {}

    def fake_template_response(request, name, context):
        captured.update(context)

        from starlette.responses import HTMLResponse

        return HTMLResponse("ok")

    monkeypatch.setattr(
        "app.main.templates.TemplateResponse",
        fake_template_response,
    )

    r = client.get(
        "/search",
        params={
            "q": "",
            "source": "europe_pmc",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured["mesh"] == "Humans|Adolescent"
    assert captured["mesh_mode"] == "and"


def test_europe_pmc_deep_paging_unavailable_passes_mesh_mode_to_template_context(
    client,
    monkeypatch,
):
    captured = {}

    def fake_template_response(request, name, context):
        captured.update(context)

        from starlette.responses import HTMLResponse

        return HTMLResponse("ok")

    monkeypatch.setattr(
        "app.main.templates.TemplateResponse",
        fake_template_response,
    )
    monkeypatch.setattr(
        "app.main._redis",
        None,
    )
    monkeypatch.setattr(
        "app.main.ARQ_REDIS",
        None,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "page": 2,
            "n": 10,
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured["allow_deep_paging"] is False
    assert captured["mesh"] == "Humans|Adolescent"
    assert captured["mesh_mode"] == "and"


def test_europe_pmc_build_status_passes_mesh_mode_to_template_context(
    client,
    monkeypatch,
):
    captured = {}

    def fake_template_response(request, name, context):
        captured.update(context)

        from starlette.responses import HTMLResponse

        return HTMLResponse("ok")

    async def fake_enqueue_build(*args, **kwargs):
        return None

    async def fake_hgetall(*args, **kwargs):
        return {
            b"status": b"queued",
            b"built_up_to_chunk": b"0",
        }

    class FakeRedis:
        async def hgetall(self, *args, **kwargs):
            return await fake_hgetall(*args, **kwargs)

    monkeypatch.setattr(
        "app.main.templates.TemplateResponse",
        fake_template_response,
    )
    monkeypatch.setattr(
        "app.main._redis",
        FakeRedis(),
    )
    monkeypatch.setattr(
        "app.main.ARQ_REDIS",
        FakeRedis(),
    )
    monkeypatch.setattr(
        "app.main._epmc_get_cursor_for_chunk",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.main._epmc_enqueue_build",
        fake_enqueue_build,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "page": 2,
            "n": 10,
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured["epmc_building"] is True
    assert captured["mesh"] == "Humans|Adolescent"
    assert captured["mesh_mode"] == "and"


def test_europe_pmc_unsupported_sort_falls_back_to_relevance(client, monkeypatch):
    received_sorts = []

    async def fake_europe_pmc_search(*args, **kwargs):
        received_sorts.append(kwargs.get("sort"))
        return [], 0, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "n": 5,
            "sort": "date_desc",
        },
    )

    assert r.status_code == 200
    assert received_sorts == ["relevance"]


def test_europe_pmc_enqueue_build_accepts_mesh_mode():
    import inspect

    from app.main import _epmc_enqueue_build

    parameter = inspect.signature(_epmc_enqueue_build).parameters["mesh_mode"]

    assert parameter.default == "or"


def test_europe_pmc_enqueue_build_forwards_mesh_mode(monkeypatch):
    import asyncio

    import app.main as main

    class FakeRedis:
        def __init__(self):
            self.enqueued_kwargs = None

        async def hgetall(self, key):
            return {}

        async def hset(self, key, mapping):
            return None

        async def expire(self, key, seconds):
            return None

        async def enqueue_job(self, name, **kwargs):
            self.enqueued_kwargs = kwargs

    fake_redis = FakeRedis()
    monkeypatch.setattr(main, "ARQ_REDIS", fake_redis)

    asyncio.run(
        main._epmc_enqueue_build(
            "cancer",
            n=10,
            sort="relevance",
            target_page=2,
            mesh="Humans|Adolescent",
            mesh_mode="and",
        )
    )

    assert fake_redis.enqueued_kwargs["mesh_mode"] == "and"


def test_europe_pmc_deep_paging_route_forwards_mesh_mode_to_enqueue(
    client,
    monkeypatch,
):
    captured_kwargs = {}

    async def fake_enqueue_build(*args, **kwargs):
        captured_kwargs.update(kwargs)

    class FakeRedis:
        async def hgetall(self, key):
            return {}

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", FakeRedis())
    monkeypatch.setattr(
        "app.main._epmc_get_cursor_for_chunk",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.main._epmc_enqueue_build",
        fake_enqueue_build,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 101,
            "n": 5,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"


def test_europe_pmc_last_navigation_preserves_mesh_mode(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"epmc-{i}",
                source="europe_pmc",
                title=f"Europe PMC paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://europepmc.org/article/MED/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(100)
        ]
        return papers, 200, "next-cursor"

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", object())

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 2,
            "n": 5,
            "sort": "relevance",
            "cursor": "*",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    last_href = r.text.split(">Last</a>")[0].rsplit('href="', 1)[-1].split('"', 1)[0]

    assert "mesh_mode=and" in last_href


def test_europe_pmc_page_export_links_preserve_mesh_mode(client, monkeypatch):
    async def fake_europe_pmc_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"epmc-{i}",
                source="europe_pmc",
                title=f"Europe PMC paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://europepmc.org/article/MED/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(100)
        ]
        return papers, 200, "next-cursor"

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", object())

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 2,
            "n": 5,
            "sort": "relevance",
            "cursor": "*",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    csv_href = (
        r.text.split(">CSV (current page)</a>")[0]
        .rsplit('href="', 1)[-1]
        .split('"', 1)[0]
    )
    ris_href = (
        r.text.split(">RIS (current page)</a>")[0]
        .rsplit('href="', 1)[-1]
        .split('"', 1)[0]
    )

    assert "mesh_mode=and" in csv_href
    assert "mesh_mode=and" in ris_href


def test_europe_pmc_deep_paging_route_forwards_mesh_mode_to_build_key(
    client,
    monkeypatch,
):
    captured_kwargs = {}

    async def fake_enqueue_build(*args, **kwargs):
        return None

    def fake_build_key(*args, **kwargs):
        captured_kwargs.update(kwargs)
        return "epmc:build:test"

    class FakeRedis:
        async def hgetall(self, key):
            return {}

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", FakeRedis())
    monkeypatch.setattr(
        "app.main._epmc_get_cursor_for_chunk",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "app.main._epmc_enqueue_build",
        fake_enqueue_build,
    )
    monkeypatch.setattr(
        "app.main._epmc_build_key_filtered",
        fake_build_key,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 101,
            "n": 5,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"


def test_europe_pmc_cached_cursor_redirect_preserves_mesh_mode(
    client,
    monkeypatch,
):
    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", object())
    monkeypatch.setattr(
        "app.main._epmc_get_cursor_for_chunk",
        lambda *args, **kwargs: "cached-cursor",
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 101,
            "n": 5,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
        follow_redirects=False,
    )

    assert r.status_code in (302, 307)
    location = r.headers["location"]

    assert "cursor=cached-cursor" in location
    assert "mesh_mode=and" in location


def test_europe_pmc_built_cursor_redirect_preserves_mesh_mode(
    client,
    monkeypatch,
):
    cursor_results = iter([None, "built-cursor"])

    async def fake_enqueue_build(*args, **kwargs):
        return None

    monkeypatch.setattr("app.main._redis", object())
    monkeypatch.setattr("app.main.ARQ_REDIS", object())
    monkeypatch.setattr(
        "app.main._epmc_get_cursor_for_chunk",
        lambda *args, **kwargs: next(cursor_results),
    )
    monkeypatch.setattr(
        "app.main._epmc_enqueue_build",
        fake_enqueue_build,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "europe_pmc",
            "page": 101,
            "n": 5,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
        follow_redirects=False,
    )

    assert r.status_code in (302, 307)
    location = r.headers["location"]

    assert "cursor=built-cursor" in location
    assert "mesh_mode=and" in location


def test_semantic_scholar_relevance_previous_navigation(client, monkeypatch):
    def fake_semantic_scholar_search(*args, **kwargs):
        papers = [
            Paper(
                id=f"ss-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://www.semanticscholar.org/paper/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(5)
        ]
        return papers, 50

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_semantic_scholar_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 2,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert ">Previous</a>" in r.text

    goto_form = r.text.split('id="goto_form"', 1)[1].split(
        "</form>", 1
    )[0]

    goto_input = goto_form.split('id="goto_page_input"', 1)[1].split(
        ">", 1
    )[0]

    assert 'type="number"' in goto_input
    assert 'name="page"' in goto_input
    assert 'value="2"' in goto_input
    assert 'min="1"' in goto_input
    assert 'max="10"' in goto_input
    assert "disabled" not in goto_input

    goto_button = goto_form.split("<button", 1)[1].split(
        ">", 1
    )[0]

    assert 'type="submit"' in goto_button
    assert "disabled" not in goto_button

    assert "page=1" in r.text


def test_semantic_scholar_relevance_rate_limit_error_ui(
    client, monkeypatch
):
    from app.connectors.semantic_scholar import SemanticScholarError

    def fake_semantic_scholar_search(*args, **kwargs):
        raise SemanticScholarError(
            "Semantic Scholar rate limit reached (HTTP 429)"
        )

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_semantic_scholar_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "machine learning cancer",
            "source": "semantic_scholar",
            "page": 2,
            "n": 10,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert r.context["request_failed"] is True
    assert r.context["papers"] == []
    assert r.context["page"] == 2

    assert "Semantic Scholar rate limit reached (HTTP 429)" in r.text
    assert "Semantic Scholar request failed." in r.text

    assert "records retrieved" not in r.text
    assert "No records retrieved." not in r.text

    assert 'id="goto_form"' not in r.text
    assert 'id="goto_page_input"' not in r.text

    assert ">Previous</a>" not in r.text
    assert ">Next</a>" not in r.text
    assert ">Last</a>" not in r.text

    assert "CSV (current page)" not in r.text
    assert "RIS (current page)" not in r.text

    assert 'id="export_limit"' not in r.text
    assert 'id="export_fmt"' not in r.text
    assert 'id="export_start_btn"' not in r.text


def test_semantic_scholar_relevance_direct_page_jump(client, monkeypatch):
    calls = []

    def fake_semantic_scholar_search(*args, **kwargs):
        calls.append((args, kwargs))

        offset = (kwargs["page"] - 1) * kwargs["n"]

        papers = [
            Paper(
                id=f"ss-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://www.semanticscholar.org/paper/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(offset, offset + kwargs["n"])
        ]

        return papers, 5000

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_semantic_scholar_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 50,
            "n": 10,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1

    args, kwargs = calls[0]

    assert args[0] == "glioblastoma"
    assert kwargs["page"] == 50
    assert kwargs["n"] == 10
    assert kwargs["has_abstract"] is True

    assert r.context["page"] == 50
    assert r.context["total_pages"] == 100
    assert r.context["supports_page_jump"] is True
    assert r.context["sort"] == "relevance"

    assert "Semantic Scholar paper 490</h3>" in r.text
    assert "Semantic Scholar paper 499</h3>" in r.text
    assert "Semantic Scholar paper 489</h3>" not in r.text
    assert "Semantic Scholar paper 500</h3>" not in r.text


def test_semantic_scholar_relevance_page_beyond_result_window_is_clamped(
    client, monkeypatch
):
    calls = []

    def fake_semantic_scholar_search(*args, **kwargs):
        calls.append(kwargs)

        papers = [
            Paper(
                id=f"ss-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://www.semanticscholar.org/paper/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(5)
        ]

        return papers, 5000

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_semantic_scholar_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 201,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["page"] == 200
    assert calls[0]["n"] == 5

    assert (
        'name="page"\n      value="200"\n      min="1"\n      max="200"'
        in r.text
    )
    assert ">Next</a>" not in r.text
    assert ">Previous</a>" in r.text

    assert r.context["supports_last"] is False
    assert ">Last</a>" not in r.text
    assert r.context["last_url"] is None

    assert r.context["total_count"] == 5000
    assert r.context["total_pages"] == 200

    from html import unescape
    from urllib.parse import parse_qs, urlsplit
    import re

    assert int(r.context["page"]) == 200

    export_links = re.findall(
        r'href="(/export/(?:csv|ris)\?[^"]+)"',
        r.text,
    )

    assert len(export_links) == 2

    export_formats = set()

    for link in export_links:
        parsed_url = urlsplit(unescape(link))
        params = parse_qs(parsed_url.query)

        export_formats.add(parsed_url.path)

        assert params["q"] == ["glioblastoma"]
        assert params["source"] == ["semantic_scholar"]
        assert params["scope"] == ["page"]
        assert params["page"] == ["200"]
        assert params["n"] == ["5"]
        assert params["sort"] == ["relevance"]

    assert export_formats == {
        "/export/csv",
        "/export/ris",
    }


def test_semantic_scholar_relevance_disables_year_filter(client, monkeypatch):
    calls = []

    def fake_semantic_scholar_search(*args, **kwargs):
        calls.append((args, kwargs))
        return [], 0

    monkeypatch.setattr(
        "app.main.search_semantic_scholar",
        fake_semantic_scholar_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": "1",
        },
    )

    assert r.status_code == 200

    year_min_input = re.search(
        r'<input\s+name="year_min".*?>',
        r.text,
        re.DOTALL,
    )
    year_max_input = re.search(
        r'<input\s+name="year_max".*?>',
        r.text,
        re.DOTALL,
    )

    assert year_min_input is not None
    assert year_max_input is not None
    assert "disabled" in year_min_input.group(0)
    assert "disabled" in year_max_input.group(0)

    assert len(calls) == 1

    args, kwargs = calls[0]

    assert args == ("glioblastoma",)
    assert kwargs["page"] == 1
    assert kwargs["n"] == 5
    assert kwargs["has_abstract"] is True
    assert kwargs["year_min"] is None
    assert kwargs["year_max"] is None


def test_semantic_scholar_bulk_page_beyond_relevance_window_is_not_clamped(
    client,
    monkeypatch,
    ss_pagination_redis,
):
    from app.services.semantic_scholar_pagination import (
        SemanticScholarPageState,
        build_request_signature,
        page_state_cache_key,
    )
    import json

    calls = []

    def fake_semantic_scholar_bulk_search(*args, **kwargs):
        calls.append(kwargs)

        papers = [
            Paper(
                id=f"ss-bulk-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar bulk paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://www.semanticscholar.org/paper/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(5)
        ]

        return papers, 5000, "next-page-token"

    monkeypatch.setattr(
        "app.services.semantic_scholar_pagination.search_semantic_scholar_bulk",
        fake_semantic_scholar_bulk_search,
    )

    state_id = "current-page-state"

    request_signature = build_request_signature(
        q="glioblastoma",
        sort="publicationDate:desc",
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

    ss_pagination_redis.data[page_state_cache_key(state_id)] = json.dumps(
        {
            "request_signature": request_signature,
            "state": state.to_dict(),
        }
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 201,
            "n": 5,
            "sort": "date_desc",
            "ss_state": state_id,
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["n"] == 1000
    assert calls[0]["token"] == "current-page-token"

    assert int(r.context["page"]) == 201
    assert r.context["total_count"] == 5000
    assert r.context["total_pages"] == 1000

    assert r.context["supports_last"] is False
    assert r.context["last_url"] is None
    assert ">Last</a>" not in r.text

    assert r.context["next_url"] is not None

    from html import unescape
    from urllib.parse import parse_qs, urlsplit
    import re

    next_params = parse_qs(
        urlsplit(r.context["next_url"]).query
    )

    assert next_params["page"] == ["202"]
    assert next_params["ss_state"][0] != state_id
    assert "token" not in next_params
    assert ">Next</a>" in r.text

    export_links = re.findall(
        r'href="(/export/(?:csv|ris)\?[^"]+)"',
        r.text,
    )

    assert len(export_links) == 2

    export_formats = set()

    for link in export_links:
        parsed_url = urlsplit(unescape(link))
        params = parse_qs(parsed_url.query)

        export_formats.add(parsed_url.path)

        assert params["q"] == ["glioblastoma"]
        assert params["source"] == ["semantic_scholar"]
        assert params["scope"] == ["page"]
        assert params["page"] == ["201"]
        assert params["n"] == ["5"]
        assert params["sort"] == ["date_desc"]
        assert params["ss_state"] == [state_id]
        assert "token" not in params

    assert export_formats == {
        "/export/csv",
        "/export/ris",
    }


def test_semantic_scholar_bulk_enables_year_filter(
    client,
    monkeypatch,
    ss_pagination_redis,
):
    calls = []

    def fake_semantic_scholar_bulk(*args, **kwargs):
        calls.append((args, kwargs))
        return [], 0, None

    monkeypatch.setattr(
        "app.services.semantic_scholar_pagination.search_semantic_scholar_bulk",
        fake_semantic_scholar_bulk,
    )

    r = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 1,
            "n": 5,
            "sort": "date_desc",
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": "1",
        },
    )

    assert r.status_code == 200

    year_min_input = re.search(
        r'<input\s+name="year_min".*?>',
        r.text,
        re.DOTALL,
    )
    year_max_input = re.search(
        r'<input\s+name="year_max".*?>',
        r.text,
        re.DOTALL,
    )

    assert year_min_input is not None
    assert year_max_input is not None
    assert "disabled" not in year_min_input.group(0)
    assert "disabled" not in year_max_input.group(0)

    assert len(calls) == 1

    args, kwargs = calls[0]

    assert args == ("glioblastoma",)
    assert kwargs["n"] == 1000
    assert kwargs["token"] is None
    assert kwargs["sort"] == "publicationDate:desc"
    assert kwargs["year_min"] == 2020
    assert kwargs["year_max"] == 2025
    assert kwargs["has_abstract"] is True


@pytest.mark.parametrize("sort", ["date_desc", "date_asc"])
def test_semantic_scholar_bulk_without_next_token_disables_next_navigation(
    client,
    monkeypatch,
    ss_pagination_redis,
    sort,
):
    calls = []

    def fake_semantic_scholar_bulk_search(*args, **kwargs):
        calls.append(kwargs)

        papers = [
            Paper(
                id=f"ss-bulk-final-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar bulk paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://www.semanticscholar.org/paper/{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in range(10)
        ]

        return papers, 100, None

    monkeypatch.setattr(
        "app.services.semantic_scholar_pagination.search_semantic_scholar_bulk",
        fake_semantic_scholar_bulk_search,
    )

    page_1 = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 1,
            "n": 5,
            "sort": sort,
        },
    )

    assert page_1.status_code == 200
    assert len(calls) == 1
    assert calls[0]["n"] == 1000
    assert calls[0]["token"] is None

    assert [p["id"] for p in page_1.context["papers"]] == [
        f"ss-bulk-final-{i}" for i in range(5)
    ]

    assert page_1.context["supports_page_jump"] is False

    goto_form = page_1.text.split('id="goto_form"', 1)[1].split(
        "</form>", 1
    )[0]

    goto_input = goto_form.split('id="goto_page_input"', 1)[1].split(
        ">", 1
    )[0]

    assert "disabled" in goto_input

    goto_button = goto_form.split("<button", 1)[1].split(
        ">", 1
    )[0]

    assert "disabled" in goto_button

    page_2 = client.get(page_1.context["next_url"])

    assert page_2.status_code == 200
    assert len(calls) == 1

    assert [p["id"] for p in page_2.context["papers"]] == [
        f"ss-bulk-final-{i}" for i in range(5, 10)
    ]

    assert page_2.context["ss_mode"] == "bulk"
    assert int(page_2.context["page"]) == 2
    assert page_2.context["total_count"] == 100
    assert page_2.context["total_pages"] == 20
    assert page_2.context["next_url"] is None

    assert ">Next</a>" not in page_2.text
    assert '<span class="muted">Next</span>' in page_2.text

    assert page_2.context["supports_page_jump"] is False

    goto_form = page_2.text.split('id="goto_form"', 1)[1].split(
        "</form>", 1
    )[0]

    goto_input = goto_form.split('id="goto_page_input"', 1)[1].split(
        ">", 1
    )[0]

    assert "disabled" in goto_input

    goto_button = goto_form.split("<button", 1)[1].split(
        ">", 1
    )[0]

    assert "disabled" in goto_button


def test_semantic_scholar_bulk_previous_navigation_uses_cached_state(
    client,
    monkeypatch,
    ss_pagination_redis,
):
    from urllib.parse import parse_qs, urlsplit

    calls = []

    def fake_semantic_scholar_bulk(*args, **kwargs):
        token = kwargs.get("token")
        calls.append(token)

        if token is None:
            indices = range(7)
            next_token = "second-batch-token"
        elif token == "second-batch-token":
            indices = range(7, 15)
            next_token = None
        else:
            pytest.fail(f"Unexpected token: {token}")

        papers = [
            Paper(
                id=f"ss-bulk-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar bulk paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://www.semanticscholar.org/paper/bulk-{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in indices
        ]

        return papers, 15, next_token

    monkeypatch.setattr(
        "app.services.semantic_scholar_pagination.search_semantic_scholar_bulk",
        fake_semantic_scholar_bulk,
    )

    page_1 = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 1,
            "n": 5,
            "sort": "date_desc",
        },
    )

    assert page_1.status_code == 200
    assert calls == [None]

    assert [p["id"] for p in page_1.context["papers"]] == [
        f"ss-bulk-{i}" for i in range(5)
    ]

    assert page_1.context["next_url"] is not None

    page_2 = client.get(page_1.context["next_url"])

    assert page_2.status_code == 200
    assert calls == [None, "second-batch-token"]

    assert [p["id"] for p in page_2.context["papers"]] == [
        f"ss-bulk-{i}" for i in range(5, 10)
    ]

    assert page_2.context["next_url"] is not None

    page_3 = client.get(page_2.context["next_url"])

    assert page_3.status_code == 200
    assert calls == [None, "second-batch-token"]

    assert [p["id"] for p in page_3.context["papers"]] == [
        f"ss-bulk-{i}" for i in range(10, 15)
    ]

    assert page_3.context["next_url"] is None
    assert page_3.context["previous_url"] is not None
    assert ">Previous</a>" in page_3.text

    previous_params = parse_qs(
        urlsplit(page_3.context["previous_url"]).query
    )

    assert previous_params["page"] == ["2"]
    assert previous_params["ss_state"] == [
        page_2.context["ss_state"]
    ]
    assert "token" not in previous_params

    previous_page = client.get(
        page_3.context["previous_url"]
    )

    assert previous_page.status_code == 200
    assert int(previous_page.context["page"]) == 2

    assert previous_page.context["papers"] == (
        page_2.context["papers"]
    )

    assert calls == [None, "second-batch-token"]


def test_semantic_scholar_bulk_page_two_previous_restores_first_page(
    client,
    monkeypatch,
    ss_pagination_redis,
):
    from urllib.parse import parse_qs, urlsplit

    calls = []

    def fake_semantic_scholar_bulk(*args, **kwargs):
        token = kwargs.get("token")
        calls.append(token)

        if token is None:
            indices = range(5)
            next_token = "second-batch-token"
        elif token == "second-batch-token":
            indices = range(5, 10)
            next_token = None
        else:
            pytest.fail(f"Unexpected token: {token}")

        papers = [
            Paper(
                id=f"ss-bulk-{i}",
                source="semantic_scholar",
                title=f"Semantic Scholar bulk paper {i}",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url=f"https://www.semanticscholar.org/paper/bulk-{i}",
                mesh_terms=[],
                has_full_text=False,
            )
            for i in indices
        ]

        return papers, 10, next_token

    monkeypatch.setattr(
        "app.services.semantic_scholar_pagination.search_semantic_scholar_bulk",
        fake_semantic_scholar_bulk,
    )

    page_1 = client.get(
        "/search",
        params={
            "q": "glioblastoma",
            "source": "semantic_scholar",
            "page": 1,
            "n": 5,
            "sort": "date_desc",
        },
    )

    assert page_1.status_code == 200
    assert calls == [None]

    assert [p["id"] for p in page_1.context["papers"]] == [
        f"ss-bulk-{i}" for i in range(5)
    ]

    assert page_1.context["previous_url"] is None
    assert page_1.context["next_url"] is not None

    page_2 = client.get(page_1.context["next_url"])

    assert page_2.status_code == 200
    assert calls == [None, "second-batch-token"]

    assert [p["id"] for p in page_2.context["papers"]] == [
        f"ss-bulk-{i}" for i in range(5, 10)
    ]

    assert page_2.context["next_url"] is None

    match = re.search(
        r'href="([^"]+)">Previous</a>',
        page_2.text,
    )
    assert match is not None

    previous_href = html.unescape(match.group(1))

    previous_params = parse_qs(
        urlsplit(previous_href).query
    )

    assert previous_params["page"] == ["1"]
    assert previous_params["ss_state"] == [
        page_1.context["ss_state"]
    ]
    assert "token" not in previous_params

    restored_page = client.get(previous_href)

    assert restored_page.status_code == 200
    assert int(restored_page.context["page"]) == 1

    assert restored_page.context["papers"] == (
        page_1.context["papers"]
    )

    assert restored_page.context["ss_state"] == (
        page_1.context["ss_state"]
    )

    assert restored_page.context["previous_url"] is None

    assert restored_page.context["next_url"] == (
        page_1.context["next_url"]
    )

    assert calls == [None, "second-batch-token"]


def test_openalex_search_shows_source(client, monkeypatch):
    def fake_openalex_search(*args, **kwargs):
        papers = [
            Paper(
                id="W123456789",
                source="openalex",
                title="Machine learning test paper",
                authors=["Tester A"],
                journal="Test Journal",
                year=2022,
                abstract="Test abstract",
                doi=None,
                pmcid=None,
                url="https://openalex.org/W123456789",
                mesh_terms=[],
                has_full_text=False,
            )
        ]
        return papers, 1

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "machine learning",
            "source": "openalex",
            "n": 5,
            "sort": "relevance",
            "year_min": "2021",
            "year_max": "2023",
        },
    )

    assert r.status_code == 200
    assert "OpenAlex" in r.text
    assert "Machine learning test paper" in r.text


def test_pubmed_export_csv_current_page(client):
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


def test_europe_pmc_export_csv_current_page_passes_mesh_mode(
    client,
    monkeypatch,
):
    captured_kwargs = {}

    async def fake_europe_pmc_search(*args, **kwargs):
        captured_kwargs.update(kwargs)
        return [], 0, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "scope": "page",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"


def test_europe_pmc_export_csv_page_2_passes_mesh_mode_while_advancing_cursor(
    client,
    monkeypatch,
):
    captured_calls = []

    async def fake_europe_pmc_search(*args, **kwargs):
        captured_calls.append(kwargs)
        return [], 100, "next-cursor"

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "scope": "page",
            "page": 2,
            "n": 5,
            "sort": "relevance",
            "cursor": "*",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert len(captured_calls) >= 2
    assert captured_calls[0]["mesh"] == "Humans|Adolescent"
    assert captured_calls[0]["mesh_mode"] == "and"


def test_europe_pmc_export_csv_bulk_passes_mesh_mode(
    client,
    monkeypatch,
):
    captured_kwargs = {}

    async def fake_europe_pmc_search(*args, **kwargs):
        captured_kwargs.update(kwargs)
        return [], 0, None

    monkeypatch.setattr(
        "app.main._europe_pmc_search_compat_async",
        fake_europe_pmc_search,
    )

    r = client.get(
        "/export/csv",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "scope": "bulk",
            "limit": 5,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert "text/csv" in r.headers.get("content-type", "")
    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"


def test_doaj_only_offers_relevance_sort(client, monkeypatch):
    def fake_doaj_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="doaj-test-id",
                    source="doaj",
                    title="Test DOAJ paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doaj.org/article/doaj-test-id",
                    mesh_terms=[],
                    has_full_text=True,
                )
            ],
            1,
        )

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "doaj",
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert '<option value="relevance"' in r.text
    assert '<option value="date_desc"' not in r.text
    assert '<option value="date_asc"' not in r.text
    assert '<select name="has_abstract">' in r.text


def test_doaj_unsupported_sort_falls_back_to_relevance(client, monkeypatch):
    def fake_doaj_search(*args, **kwargs):
        return [], 0

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "doaj",
            "n": 5,
            "sort": "date_desc",
        },
    )

    assert r.status_code == 200
    assert '<option value="relevance" selected>' in r.text


def test_doaj_pagination_respects_max_result_window(client, monkeypatch):
    def fake_doaj_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="doaj-test-id",
                    source="doaj",
                    title="Test DOAJ paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doaj.org/article/doaj-test-id",
                    mesh_terms=[],
                    has_full_text=True,
                )
            ],
            11722,
        )

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "doaj",
            "n": 10,
            "page": 1,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert "11,722" in r.text
    assert "page <strong>1</strong>" in r.text
    assert "of <strong>100</strong>" in r.text
    assert "page=100" in r.text
    assert "page=101" not in r.text
    assert 'max="100"' in r.text


def test_doaj_page_beyond_result_window_is_clamped_before_connector(
    client, monkeypatch
):
    called_page = None

    def fake_doaj_search(*args, **kwargs):
        nonlocal called_page
        called_page = kwargs["page"]
        return (
            [
                Paper(
                    id="doaj-test-id",
                    source="doaj",
                    title="Test DOAJ paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doaj.org/article/doaj-test-id",
                    mesh_terms=[],
                    has_full_text=True,
                )
            ],
            11722,
        )

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "doaj",
            "n": 10,
            "page": 101,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert called_page == 100
    assert "page <strong>100</strong>" in r.text
    assert "of <strong>100</strong>" in r.text


def test_doaj_export_limit_stops_at_1000(client, monkeypatch):
    def fake_doaj_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="doaj-test-id",
                    source="doaj",
                    title="Test DOAJ paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doaj.org/article/doaj-test-id",
                    mesh_terms=[],
                    has_full_text=True,
                )
            ],
            1,
        )

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "doaj",
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert '<option value="1000" selected>First 1000</option>' in r.text
    assert '<option value="2000">First 2000</option>' not in r.text


def test_pubmed_export_limit_still_offers_2000(client):
    r = client.get(
        "/search",
        params={
            "q": "",
            "source": "pubmed",
        },
    )

    assert r.status_code == 200
    assert '<option value="2000">First 2000</option>' in r.text


def test_all_sources_snapshot_id_is_preserved_in_navigation_and_export(
    client,
    monkeypatch,
):
    async def fake_build_all_source_results(**kwargs):
        return {
            "papers": [
                Paper(
                    id="p1",
                    source="pubmed",
                    title="Paper 1",
                    year=2025,
                    doi="10.1234/p1",
                )
            ],
            "all_papers": [
                Paper(
                    id="p1",
                    source="pubmed",
                    title="Paper 1",
                    year=2025,
                    doi="10.1234/p1",
                ),
                Paper(
                    id="p2",
                    source="openalex",
                    title="Paper 2",
                    year=2025,
                    doi="10.1234/p2",
                ),
            ],
            "total_count": 2,
            "duplicates_removed": 0,
            "source_counts": {
                "pubmed": 1,
                "openalex": 1,
            },
            "failed_sources": [],
            "snapshot_id": "snapshot-test-123",
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "all",
            "page": 1,
            "n": 1,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert r.context["snapshot_id"] == "snapshot-test-123"

    next_link = next(
        line for line in r.text.splitlines() if ">Next</a>" in line
    )

    last_link = next(
        line for line in r.text.splitlines() if ">Last</a>" in line
    )

    assert "page=2" in next_link
    assert "snapshot_id=snapshot-test-123" in next_link

    assert "page=2" in last_link
    assert "snapshot_id=snapshot-test-123" in last_link

    csv_link = next(
        line for line in r.text.splitlines() if 'href="/export/csv?' in line
    )

    ris_link = next(
        line for line in r.text.splitlines() if 'href="/export/ris?' in line
    )

    assert "snapshot_id=snapshot-test-123" in csv_link
    assert "snapshot_id=snapshot-test-123" in ris_link


def test_all_sources_search_passes_mesh_mode(
    client,
    monkeypatch,
):
    captured_kwargs = {}

    async def fake_build_all_source_results(**kwargs):
        captured_kwargs.update(kwargs)
        return {
            "papers": [],
            "all_papers": [],
            "total_count": 0,
            "duplicates_removed": 0,
            "source_counts": {},
            "failed_sources": [],
            "snapshot_id": "snapshot-test-123",
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "all",
            "page": 1,
            "n": 10,
            "sort": "relevance",
            "year_min": 2020,
            "year_max": 2025,
            "has_abstract": 1,
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200
    assert captured_kwargs["year_min"] == 2020
    assert captured_kwargs["year_max"] == 2025
    assert captured_kwargs["has_abstract"] == 1
    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"


def test_all_sources_previous_navigation_preserves_snapshot_id(
    client,
    monkeypatch,
):
    async def fake_build_all_source_results(**kwargs):
        assert kwargs["snapshot_id"] == "snapshot-test-123"
        assert kwargs["page"] == 2

        return {
            "papers": [
                Paper(
                    id="p2",
                    source="openalex",
                    title="Paper 2",
                    year=2025,
                    doi="10.1234/p2",
                )
            ],
            "all_papers": [
                Paper(
                    id="p1",
                    source="pubmed",
                    title="Paper 1",
                    year=2025,
                    doi="10.1234/p1",
                ),
                Paper(
                    id="p2",
                    source="openalex",
                    title="Paper 2",
                    year=2025,
                    doi="10.1234/p2",
                ),
            ],
            "total_count": 2,
            "duplicates_removed": 0,
            "source_counts": {
                "pubmed": 1,
                "openalex": 1,
            },
            "failed_sources": [],
            "snapshot_id": "snapshot-test-123",
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "all",
            "page": 2,
            "n": 1,
            "sort": "relevance",
            "snapshot_id": "snapshot-test-123",
        },
    )

    assert r.status_code == 200

    previous_link = next(
        line for line in r.text.splitlines() if ">Previous</a>" in line
    )

    assert "page=1" in previous_link
    assert "snapshot_id=snapshot-test-123" in previous_link


def test_all_sources_previous_navigation_preserves_mesh_mode(
    client,
    monkeypatch,
):
    async def fake_build_all_source_results(**kwargs):
        return {
            "papers": [
                Paper(
                    id="p2",
                    source="pubmed",
                    title="Paper 2",
                    year=2025,
                    doi="10.1234/p2",
                )
            ],
            "all_papers": [
                Paper(
                    id="p1",
                    source="pubmed",
                    title="Paper 1",
                    year=2025,
                    doi="10.1234/p1",
                ),
                Paper(
                    id="p2",
                    source="pubmed",
                    title="Paper 2",
                    year=2025,
                    doi="10.1234/p2",
                ),
            ],
            "total_count": 2,
            "duplicates_removed": 0,
            "source_counts": {
                "pubmed": 2,
            },
            "failed_sources": [],
            "snapshot_id": "snapshot-test-123",
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "all",
            "page": 2,
            "n": 1,
            "sort": "relevance",
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
            "snapshot_id": "snapshot-test-123",
        },
    )

    assert r.status_code == 200

    previous_link = next(
        line for line in r.text.splitlines() if ">Previous</a>" in line
    )

    assert "mesh=Humans%7CAdolescent" in previous_link
    assert "mesh_mode=and" in previous_link


def test_all_sources_goto_page_preserves_snapshot_id(
    client,
    monkeypatch,
):
    async def fake_build_all_source_results(**kwargs):
        return {
            "papers": [
                Paper(
                    id="p1",
                    source="pubmed",
                    title="Paper 1",
                    year=2025,
                    doi="10.1234/p1",
                )
            ],
            "all_papers": [
                Paper(
                    id="p1",
                    source="pubmed",
                    title="Paper 1",
                    year=2025,
                    doi="10.1234/p1",
                ),
                Paper(
                    id="p2",
                    source="openalex",
                    title="Paper 2",
                    year=2025,
                    doi="10.1234/p2",
                ),
            ],
            "total_count": 2,
            "duplicates_removed": 0,
            "source_counts": {
                "pubmed": 1,
                "openalex": 1,
            },
            "failed_sources": [],
            "snapshot_id": "snapshot-test-123",
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "all",
            "page": 1,
            "n": 1,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200

    goto_form = r.text.split('<form id="goto_form"', 1)[1].split("</form>", 1)[0]

    assert (
        '<input type="hidden" name="snapshot_id" '
        'value="snapshot-test-123">'
    ) in goto_form


def test_doaj_previous_navigation_goes_to_previous_page(
    client,
    monkeypatch,
):
    def fake_doaj_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="doaj-test-id",
                    source="doaj",
                    title="Test DOAJ paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doaj.org/article/doaj-test-id",
                    mesh_terms=[],
                    has_full_text=True,
                )
            ],
            15,
        )

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "doaj",
            "page": 2,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200

    previous_link = next(
        line for line in r.text.splitlines() if ">Previous</a>" in line
    )

    assert "page=1" in previous_link


def test_openalex_previous_navigation_goes_to_previous_page(
    client,
    monkeypatch,
):
    def fake_openalex_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="openalex-test-id",
                    source="openalex",
                    title="Test OpenAlex paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://openalex.org/W123456789",
                    mesh_terms=[],
                    has_full_text=True,
                )
            ],
            15,
        )

    monkeypatch.setattr("app.main.openalex_search", fake_openalex_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 2,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200

    previous_link = next(
        line for line in r.text.splitlines() if ">Previous</a>" in line
    )

    assert "page=1" in previous_link


def test_crossref_previous_navigation_goes_to_previous_page(
    client,
    monkeypatch,
):
    def fake_crossref_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="crossref-test-id",
                    source="crossref",
                    title="Test Crossref paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doi.org/10.1234/example",
                    mesh_terms=[],
                    has_full_text=False,
                )
            ],
            15,
        )

    monkeypatch.setattr("app.main.crossref_search", fake_crossref_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "crossref",
            "page": 2,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200

    previous_link = next(
        line for line in r.text.splitlines() if ">Previous</a>" in line
    )

    assert "page=1" in previous_link


def test_crossref_search_passes_abstract_filter(client, monkeypatch):
    captured = {}

    def fake_crossref_search(*args, **kwargs):
        captured.update(kwargs)
        return [], 0

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "crossref",
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert captured["has_abstract"] is True


def test_crossref_shows_abstract_filter(client, monkeypatch):
    def fake_crossref_search(*args, **kwargs):
        return [], 0

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "crossref",
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert '<select name="has_abstract">' in r.text


def test_crossref_abstract_filter_is_preserved_in_next_link(client, monkeypatch):
    def fake_crossref_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="crossref-test-id",
                    source="crossref",
                    title="Test Crossref paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doi.org/10.1234/example",
                    mesh_terms=[],
                    has_full_text=False,
                )
            ],
            15,
        )

    monkeypatch.setattr(
        "app.main.crossref_search",
        fake_crossref_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "crossref",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200

    next_link = next(line for line in r.text.splitlines() if ">Next</a>" in line)

    assert "page=2" in next_link
    assert "has_abstract=1" in next_link


def test_crossref_pagination_respects_max_result_window(client, monkeypatch):
    def fake_crossref_search(*args, **kwargs):
        return (
            [
                Paper(
                    id="10.1234/example",
                    source="crossref",
                    title="Test Crossref paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doi.org/10.1234/example",
                    mesh_terms=[],
                    has_full_text=False,
                )
            ],
            6147144,
        )

    monkeypatch.setattr("app.main.crossref_search", fake_crossref_search)

    r = client.get(
        "/search",
        params={
            "q": "machine learning cancer",
            "source": "crossref",
            "n": 10,
            "page": 1,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert "page <strong>1</strong>" in r.text
    assert "of <strong>1000</strong>" in r.text
    assert "page=1000" in r.text
    assert "page=1001" not in r.text
    assert 'max="1000"' in r.text


def test_crossref_page_beyond_result_window_is_clamped_before_connector(
    client, monkeypatch
):
    called_page = None

    def fake_crossref_search(*args, **kwargs):
        nonlocal called_page
        called_page = kwargs["page"]
        return (
            [
                Paper(
                    id="10.1234/example",
                    source="crossref",
                    title="Test Crossref paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://doi.org/10.1234/example",
                    mesh_terms=[],
                    has_full_text=False,
                )
            ],
            6147144,
        )

    monkeypatch.setattr("app.main.crossref_search", fake_crossref_search)

    r = client.get(
        "/search",
        params={
            "q": "machine learning cancer",
            "source": "crossref",
            "n": 10,
            "page": 1001,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert called_page == 1000
    assert "page <strong>1000</strong>" in r.text
    assert "of <strong>1000</strong>" in r.text


def test_pubmed_previous_navigation_goes_to_previous_page(
    client,
    monkeypatch,
):
    async def fake_pubmed_search_page(*args, **kwargs):
        class FakeRes:
            pmids = ["12345"]
            count = 15
            webenv = "fake_webenv"
            query_key = "1"

        return FakeRes()

    async def fake_pubmed_fetch_details(*args, **kwargs):
        return [
            Paper(
                id="12345",
                source="pubmed",
                title="Test PubMed paper",
                authors=["Tester A"],
                journal="Test Journal",
                year=2024,
                abstract="Test abstract",
                doi="10.1234/example",
                pmcid=None,
                url="https://pubmed.ncbi.nlm.nih.gov/12345/",
                mesh_terms=[],
                has_full_text=False,
            )
        ]

    monkeypatch.setattr(
        "app.main.pubmed_search_page",
        fake_pubmed_search_page,
    )
    monkeypatch.setattr(
        "app.main.pubmed_fetch_details",
        fake_pubmed_fetch_details,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "pubmed",
            "page": 2,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200

    previous_link = next(
        line for line in r.text.splitlines() if ">Previous</a>" in line
    )

    assert "page=1" in previous_link


def test_openalex_shows_abstract_filter(client, monkeypatch):
    def fake_openalex_search(*args, **kwargs):
        return [], 0

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 1,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert '<select name="has_abstract">' in r.text


def test_openalex_search_passes_abstract_filter(client, monkeypatch):
    async def fake_cache_get_json(redis, key):
        return None

    async def fake_cache_set_json(redis, key, value, ttl):
        return None

    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        "app.main.cache_set_json",
        fake_cache_set_json,
    )

    calls = []

    def fake_openalex_search(*args, **kwargs):
        calls.append(kwargs)
        return ([], 0)

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["year_min"] == 2020
    assert calls[0]["year_max"] == 2025
    assert calls[0]["has_abstract"] is True


def test_openalex_page_one_fetches_upstream_only_once(client, monkeypatch):
    async def fake_cache_get_json(redis, key):
        return None

    async def fake_cache_set_json(redis, key, value, ttl):
        return None

    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        "app.main.cache_set_json",
        fake_cache_set_json,
    )

    calls = []

    def fake_openalex_search(*args, **kwargs):
        calls.append(
            {
                "page": kwargs.get("page"),
                "n": kwargs.get("n"),
            }
        )
        return (
            [
                Paper(
                    id="openalex-test-id",
                    source="openalex",
                    title="Test OpenAlex paper",
                    authors=["Tester A"],
                    journal="Test Journal",
                    year=2024,
                    abstract="Test abstract",
                    doi="10.1234/example",
                    pmcid=None,
                    url="https://openalex.org/W123456789",
                    mesh_terms=[],
                    has_full_text=True,
                )
            ],
            15,
        )

    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 1,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert len(calls) == 1
    assert calls[0]["page"] == 1
    assert calls[0]["n"] == 5


def test_openalex_temporary_error_does_not_cache_results(client, monkeypatch):
    from app.connectors.openalex import OpenAlexTemporaryError

    cache_writes = []

    async def fake_cache_get_json(redis, key):
        return None

    async def fake_cache_set_json(redis, key, value, ttl):
        cache_writes.append((key, value))

    def fake_openalex_search(*args, **kwargs):
        raise OpenAlexTemporaryError("HTTP 429")

    monkeypatch.setattr(
        "app.main.cache_get_json", fake_cache_get_json
    )
    monkeypatch.setattr(
        "app.main.cache_set_json", fake_cache_set_json
    )
    monkeypatch.setattr(
        "app.main.openalex_search", fake_openalex_search
    )

    response = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 1,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert response.status_code == 200
    assert "tijdelijk" in response.text.lower()
    assert cache_writes == []


def test_openalex_abstract_filter_changes_cache_keys(client, monkeypatch):
    cache_keys = []

    async def fake_cache_get_json(redis, key):
        cache_keys.append(key)
        return None

    async def fake_cache_set_json(redis, key, value, ttl):
        return None

    def fake_openalex_search(*args, **kwargs):
        return ([], 0)

    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        "app.main.cache_set_json",
        fake_cache_set_json,
    )
    monkeypatch.setattr(
        "app.main.openalex_search",
        fake_openalex_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 0,
        },
    )

    assert r.status_code == 200
    keys_without_abstract_filter = list(cache_keys)

    cache_keys.clear()

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 1,
            "n": 5,
            "sort": "relevance",
            "has_abstract": 1,
        },
    )

    assert r.status_code == 200
    keys_with_abstract_filter = list(cache_keys)

    assert keys_without_abstract_filter != keys_with_abstract_filter


def test_openalex_page_temporary_error_does_not_cache(client, monkeypatch):
    from app.connectors.openalex import OpenAlexTemporaryError

    cache_writes = []

    async def fake_cache_get_json(redis, key):
        if key.startswith("cache:openalex:meta"):
            return {"total_count": 15}
        return None

    async def fake_cache_set_json(redis, key, value, ttl):
        cache_writes.append((key, value))

    def fake_openalex_search(*args, **kwargs):
        raise OpenAlexTemporaryError("HTTP 429")

    monkeypatch.setattr("app.main.cache_get_json", fake_cache_get_json)
    monkeypatch.setattr("app.main.cache_set_json", fake_cache_set_json)
    monkeypatch.setattr("app.main.openalex_search", fake_openalex_search)

    response = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 2,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert response.status_code == 200
    assert "tijdelijk" in response.text.lower()
    assert cache_writes == []


def test_openalex_uses_cached_page_without_upstream_call(client, monkeypatch):
    async def fake_cache_get_json(redis, key):
        if key.startswith("cache:openalex:meta"):
            return {"total_count": 15}

        if key.startswith("cache:openalex:page"):
            return {
                "papers": [
                    Paper(
                        id="cached-openalex-id",
                        source="openalex",
                        title="Cached OpenAlex paper",
                        authors=["Cached Author"],
                        journal="Cached Journal",
                        year=2024,
                        abstract="Cached abstract",
                        doi="10.1234/cached",
                        pmcid=None,
                        url="https://openalex.org/W987654321",
                        mesh_terms=[],
                        has_full_text=True,
                    ).to_dict()
                ]
            }

        return None

    def fail_openalex_search(*args, **kwargs):
        raise AssertionError("openalex_search should not be called on a page cache hit")

    monkeypatch.setattr(
        "app.main.cache_get_json",
        fake_cache_get_json,
    )
    monkeypatch.setattr(
        "app.main.openalex_search",
        fail_openalex_search,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "openalex",
            "page": 1,
            "n": 5,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert "Cached OpenAlex paper" in r.text


def test_all_sources_search_renders_crossref_failure_warning(
    client,
    monkeypatch,
):
    pubmed_paper = Paper(
        id="p1",
        source="pubmed",
        title="PubMed article during Crossref failure",
        year=2025,
        doi="10.1234/p1",
    )

    openalex_paper = Paper(
        id="p2",
        source="openalex",
        title="OpenAlex article during Crossref failure",
        year=2024,
        doi="10.1234/p2",
    )

    async def fake_build_all_source_results(**kwargs):
        return {
            "papers": [
                pubmed_paper,
                openalex_paper,
            ],
            "all_papers": [
                pubmed_paper,
                openalex_paper,
            ],
            "total_count": 2,
            "duplicates_removed": 0,
            "source_counts": {
                "pubmed": 1,
                "openalex": 1,
                "crossref": 0,
                "doaj": 0,
                "europe_pmc": 0,
                "semantic_scholar": 0,
            },
            "failed_sources": ["crossref"],
            "snapshot_id": "snapshot-crossref-failure",
        }

    monkeypatch.setattr(
        "app.main.build_all_source_results",
        fake_build_all_source_results,
    )

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "all",
            "page": 1,
            "n": 10,
            "sort": "relevance",
        },
    )

    assert r.status_code == 200
    assert r.context["total_count"] == 2

    assert pubmed_paper.title in r.text
    assert openalex_paper.title in r.text

    warning = r.context["warning"]

    assert "0 duplicates removed" in warning

    assert (
        "All Sources retrieves a limited set of records from each database "
        "and does not retrieve all available matching publications."
    ) in warning

    assert (
        "Let op: de zoekresultaten zijn mogelijk onvolledig."
    ) in warning

    assert (
        "De volgende bronnen konden niet worden geraadpleegd: crossref"
    ) in warning

    assert (
        "De volgende bronnen konden niet worden geraadpleegd: crossref"
    ) in r.text

    assert r.context["snapshot_id"] == (
        "snapshot-crossref-failure"
    )


@pytest.mark.parametrize("has_abstract", [0, 1])
def test_doaj_search_excludes_empty_abstracts(
    client, monkeypatch, has_abstract
):
    from app.models.paper import Paper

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
                title="DOAJ empty abstract publication",
                year=2024,
                abstract=None,
            ),
        ], 2

    monkeypatch.setattr("app.main.doaj_search", fake_doaj_search)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "doaj",
            "n": 10,
            "sort": "relevance",
            "has_abstract": has_abstract,
        },
    )

    assert r.status_code == 200
    assert "DOAJ valid abstract publication" in r.text

    import re

    assert re.search(
        r"<strong>2</strong>\s+records retrieved",
        r.text,
    )

    expected_shown = 1 if has_abstract else 2
    assert f"{expected_shown} results shown on this page" in r.text

    if has_abstract:
        assert "DOAJ empty abstract publication" not in r.text
        assert "DOAJ result counts are based" in r.text
    else:
        assert "DOAJ empty abstract publication" in r.text
        assert "DOAJ result counts are based" not in r.text


def test_all_sources_search_page_beyond_last_page_is_consistent(
    client,
    monkeypatch,
):
    from app.models.paper import Paper

    papers = [
        Paper(
            id=f"p{i}",
            source="pubmed",
            title=f"Boundary Paper {i}",
            year=2025,
            doi=f"10.1234/p{i}",
        )
        for i in range(1, 6)
    ]

    calls = []

    async def fake_fetch_all_source_candidates(*args, **kwargs):
        calls.append(kwargs)
        return {
            "combined_raw": papers,
            "source_counts": {"pubmed": 5},
            "failed_sources": [],
        }

    monkeypatch.setattr(
        "app.all_sources.fetch_all_source_candidates",
        fake_fetch_all_source_candidates,
    )

    response = client.get(
        "/search",
        params={
            "q": "pagination boundary validation",
            "source": "all",
            "page": 5,
            "n": 2,
            "sort": "relevance",
        },
    )

    assert response.status_code == 200

    ctx = response.context

    assert ctx["page"] == 3
    assert ctx["total_pages"] == 3
    assert ctx["total_count"] == 5

    assert len(ctx["papers"]) == 1
    assert ctx["papers"][0]["title"] == "Boundary Paper 5"

    assert ctx["previous_url"] is not None
    assert "page=2" in ctx["previous_url"]
    assert ctx["next_url"] is None

    assert "Boundary Paper 5" in response.text
    assert len(calls) == 1


@pytest.mark.parametrize("building", [False, True])
def test_europe_pmc_fallback_export_links_preserve_filters(
    client,
    monkeypatch,
    building,
):
    from html import unescape
    from urllib.parse import parse_qs, urlsplit

    if building:
        async def fake_enqueue_build(*args, **kwargs):
            return None

        class FakeRedis:
            async def hgetall(self, *args, **kwargs):
                return {
                    b"status": b"queued",
                    b"built_up_to_chunk": b"0",
                }

        monkeypatch.setattr("app.main._redis", FakeRedis())
        monkeypatch.setattr("app.main.ARQ_REDIS", FakeRedis())
        monkeypatch.setattr(
            "app.main._epmc_get_cursor_for_chunk",
            lambda *args, **kwargs: None,
        )
        monkeypatch.setattr(
            "app.main._epmc_enqueue_build",
            fake_enqueue_build,
        )
    else:
        monkeypatch.setattr("app.main._redis", None)
        monkeypatch.setattr("app.main.ARQ_REDIS", None)

    r = client.get(
        "/search",
        params={
            "q": "cancer",
            "source": "europe_pmc",
            "page": 2,
            "n": 10,
            "year_min": "2020",
            "year_max": "2025",
            "has_abstract": 1,
            "mesh": "Humans|Adolescent",
            "mesh_mode": "and",
        },
    )

    assert r.status_code == 200

    if building:
        assert "Constructing cursor chain for deep paging." in r.text
    else:
        assert "Europe PMC deep paging requires Redis" in r.text

    expected_filters = {
        "year_min": ["2020"],
        "year_max": ["2025"],
        "has_abstract": ["1"],
        "mesh": ["Humans|Adolescent"],
        "mesh_mode": ["and"],
    }

    for fmt in ("csv", "ris"):
        marker = f">{fmt.upper()} (current page)</a>"
        assert marker in r.text

        href = (
            r.text.split(marker, 1)[0]
            .rsplit('href="', 1)[-1]
            .split('"', 1)[0]
        )

        parsed = urlsplit(unescape(href))
        params = parse_qs(parsed.query)

        assert parsed.path == f"/export/{fmt}"
        assert params["source"] == ["europe_pmc"]
        assert params["scope"] == ["page"]
        assert params["page"] == ["2"]
        assert params["q"] == ["cancer"]

        for key, expected in expected_filters.items():
            assert params.get(key) == expected, (
                f"{fmt}: missing or incorrect filter {key}"
            )

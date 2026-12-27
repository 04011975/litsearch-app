from __future__ import annotations

from unittest.mock import AsyncMock, Mock, patch

import pytest

from app.all_sources import (
    fetch_all_source_candidates,
    interleave_by_source,
)
from app.models.paper import Paper


def _paper(pid: str, source: str) -> Paper:
    return Paper(
        id=pid,
        source=source,
        title=f"Paper {pid}",
        year=2025,
        doi=f"10.1234/{pid}",
    )


def test_interleave_by_source_includes_doaj_in_expected_order() -> None:
    papers = [
        _paper("p1", "pubmed"),
        _paper("o1", "openalex"),
        _paper("c1", "crossref"),
        _paper("d1", "doaj"),
        _paper("e1", "europe_pmc"),
        _paper("s1", "semantic_scholar"),
        _paper("p2", "pubmed"),
        _paper("o2", "openalex"),
        _paper("c2", "crossref"),
        _paper("d2", "doaj"),
        _paper("e2", "europe_pmc"),
        _paper("s2", "semantic_scholar"),
    ]

    result = interleave_by_source(papers)

    assert [paper.source for paper in result] == [
        "pubmed",
        "openalex",
        "crossref",
        "doaj",
        "europe_pmc",
        "semantic_scholar",
        "pubmed",
        "openalex",
        "crossref",
        "doaj",
        "europe_pmc",
        "semantic_scholar",
    ]


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_includes_doaj(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    pubmed_result = Mock()
    pubmed_result.pmids = ["1"]
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = [_paper("p1", "pubmed")]

    mock_openalex_search.return_value = ([_paper("o1", "openalex")], 1)
    mock_crossref_search.return_value = ([_paper("c1", "crossref")], 1)

    mock_doaj_search.return_value = (
        [
            Paper(
                id="d1",
                source="doaj",
                title="Paper d1",
                year=2025,
                doi="10.1234/d1",
                abstract="Valid DOAJ abstract text",
            ),
        ],
        1,
    )

    mock_europe_pmc_search.return_value = (
        [_paper("e1", "europe_pmc")],
        1,
        None,
    )
    mock_semantic_scholar_search.return_value = (
        [_paper("s1", "semantic_scholar")],
        1,
    )

    result = await fetch_all_source_candidates(
        q="machine learning cancer",
        candidate_n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
    )

    assert mock_openalex_search.call_args.kwargs["title_only"] is False

    assert result["source_counts"] == {
        "pubmed": 1,
        "openalex": 1,
        "crossref": 1,
        "doaj": 1,
        "europe_pmc": 1,
        "semantic_scholar": 1,
    }

    assert result["failed_sources"] == []

    assert [paper.source for paper in result["combined_raw"]] == [
        "pubmed",
        "openalex",
        "crossref",
        "doaj",
        "europe_pmc",
        "semantic_scholar",
    ]

    mock_doaj_search.assert_called_once_with(
        "machine learning cancer",
        page=1,
        n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        title_only=False,
    )


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_passes_title_only_to_openalex(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    pubmed_result = Mock()
    pubmed_result.pmids = []
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = []

    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_doaj_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    await fetch_all_source_candidates(
        q="Machine Learning in Cancer",
        candidate_n=20,
        title_only=True,
    )

    assert mock_openalex_search.call_args.kwargs["title_only"] is True

    assert mock_doaj_search.call_args.kwargs["title_only"] is True

    assert mock_pubmed_search_page.call_args.args[0] == (
        "Machine[Title] AND Learning[Title] AND Cancer[Title]"
    )

    assert mock_crossref_search.call_args.kwargs["title_only"] is True

    assert mock_europe_pmc_search.call_args.kwargs["title_only"] is True

    assert mock_semantic_scholar_search.call_args.args[0] == "Machine Learning in Cancer"


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_title_search_pubmed_query_removes_punctuation(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    pubmed_result = Mock()
    pubmed_result.pmids = []
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = []

    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_doaj_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    await fetch_all_source_candidates(
        q="COVID-19: Diagnosis and Treatment",
        candidate_n=20,
        title_only=True,
    )

    assert mock_pubmed_search_page.call_args.args[0] == (
        "COVID-19[Title] AND Diagnosis[Title] AND Treatment[Title]"
    )


@pytest.mark.anyio
@patch("app.all_sources.build_pubmed_term")
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_passes_mesh_mode_to_pubmed(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
    mock_build_pubmed_term,
) -> None:
    mock_build_pubmed_term.return_value = (
        '(cancer) AND ("Humans"[MeSH Terms] AND "Adolescent"[MeSH Terms])'
    )

    pubmed_result = Mock()
    pubmed_result.pmids = []
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = []

    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_doaj_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    await fetch_all_source_candidates(
        q="cancer",
        candidate_n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    mock_build_pubmed_term.assert_called_once_with(
        "cancer",
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_passes_abstract_filter_to_openalex(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    pubmed_result = Mock()
    pubmed_result.pmids = []
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = []

    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_doaj_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    await fetch_all_source_candidates(
        q="cancer",
        candidate_n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
    )

    mock_openalex_search.assert_called_once_with(
        "cancer",
        page=1,
        n=20,
        sort="relevance_score:desc",
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        title_only=False,
    )


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_passes_abstract_filter_to_crossref(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    pubmed_result = Mock()
    pubmed_result.pmids = []
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = []

    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_doaj_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    await fetch_all_source_candidates(
        q="cancer",
        candidate_n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
    )

    mock_crossref_search.assert_called_once_with(
        "cancer",
        page=1,
        n=20,
        sort="relevance",
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        title_only=False,
    )


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_isolates_doaj_failure(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    pubmed_result = Mock()
    pubmed_result.pmids = ["1"]
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = [_paper("p1", "pubmed")]

    mock_openalex_search.return_value = ([_paper("o1", "openalex")], 1)
    mock_crossref_search.return_value = ([_paper("c1", "crossref")], 1)
    mock_doaj_search.side_effect = RuntimeError("DOAJ unavailable")
    mock_europe_pmc_search.return_value = (
        [_paper("e1", "europe_pmc")],
        1,
        None,
    )
    mock_semantic_scholar_search.return_value = (
        [_paper("s1", "semantic_scholar")],
        1,
    )

    result = await fetch_all_source_candidates(
        q="machine learning cancer",
        candidate_n=20,
    )

    assert result["source_counts"]["doaj"] == 0
    assert result["failed_sources"] == ["doaj"]

    sources = [paper.source for paper in result["combined_raw"]]

    assert sources == [
        "pubmed",
        "openalex",
        "crossref",
        "europe_pmc",
        "semantic_scholar",
    ]


@pytest.mark.anyio
@patch("app.all_sources.fetch_all_source_candidates")
async def test_build_all_source_results_includes_doaj_after_dedup(
    mock_fetch_all_source_candidates,
) -> None:
    from app.all_sources import build_all_source_results

    papers = [
        _paper("p1", "pubmed"),
        _paper("o1", "openalex"),
        _paper("c1", "crossref"),
        _paper("d1", "doaj"),
        _paper("e1", "europe_pmc"),
        _paper("s1", "semantic_scholar"),
    ]

    mock_fetch_all_source_candidates.return_value = {
        "combined_raw": papers,
        "source_counts": {
            "pubmed": 1,
            "openalex": 1,
            "crossref": 1,
            "doaj": 1,
            "europe_pmc": 1,
            "semantic_scholar": 1,
        },
        "failed_sources": [],
    }

    result = await build_all_source_results(
        q="machine learning cancer",
        sort="relevance",
        limit=None,
        page=1,
        n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    mock_fetch_all_source_candidates.assert_awaited_once()

    captured_kwargs = mock_fetch_all_source_candidates.call_args.kwargs

    assert captured_kwargs["year_min"] == 2020
    assert captured_kwargs["year_max"] == 2025
    assert captured_kwargs["has_abstract"] is True
    assert captured_kwargs["mesh"] == "Humans|Adolescent"
    assert captured_kwargs["mesh_mode"] == "and"

    assert result["duplicates_removed"] == 0
    assert result["source_counts"]["doaj"] == 1
    assert result["failed_sources"] == []

    assert [paper.source for paper in result["papers"]] == [
        "pubmed",
        "openalex",
        "crossref",
        "doaj",
        "europe_pmc",
        "semantic_scholar",
    ]

class _FakeRedis:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def get(self, key: str):
        return self.data.get(key)

    async def set(self, key: str, value: str, ex: int | None = None):
        self.data[key] = value
        return True


@pytest.mark.anyio
@patch("app.all_sources.fetch_all_source_candidates")
async def test_build_all_source_results_reuses_snapshot_across_pages(
    mock_fetch_all_source_candidates,
) -> None:
    from app.all_sources import build_all_source_results

    first_papers = [
        _paper("p1", "pubmed"),
        _paper("p2", "pubmed"),
        _paper("p3", "pubmed"),
        _paper("p4", "pubmed"),
    ]

    changed_papers = [
        _paper("x1", "pubmed"),
        _paper("x2", "pubmed"),
        _paper("x3", "pubmed"),
        _paper("x4", "pubmed"),
    ]

    mock_fetch_all_source_candidates.side_effect = [
        {
            "combined_raw": first_papers,
            "source_counts": {"pubmed": 4},
            "failed_sources": ["openalex"],
        },
        {
            "combined_raw": changed_papers,
            "source_counts": {"pubmed": 4},
            "failed_sources": [],
        },
    ]

    redis = _FakeRedis()

    page_1 = await build_all_source_results(
        q="machine learning cancer",
        sort="relevance",
        limit=None,
        page=1,
        n=2,
        redis=redis,
    )

    snapshot_id = page_1["snapshot_id"]

    page_2 = await build_all_source_results(
        q="machine learning cancer",
        sort="relevance",
        limit=None,
        page=2,
        n=2,
        redis=redis,
        snapshot_id=snapshot_id,
    )

    assert snapshot_id
    assert page_2["snapshot_id"] == snapshot_id

    assert [paper.id for paper in page_1["papers"]] == ["p1", "p2"]
    assert [paper.id for paper in page_2["papers"]] == ["p3", "p4"]

    assert page_1["total_count"] == 4
    assert page_2["total_count"] == 4

    assert page_1["failed_sources"] == ["openalex"]
    assert page_2["failed_sources"] == ["openalex"]

    assert mock_fetch_all_source_candidates.await_count == 1


@pytest.mark.anyio
@patch("app.all_sources.fetch_all_source_candidates")
async def test_build_all_source_results_reuses_snapshot_on_same_page(
    mock_fetch_all_source_candidates,
) -> None:
    from app.all_sources import build_all_source_results

    mock_fetch_all_source_candidates.return_value = {
        "combined_raw": [
            _paper("p1", "pubmed"),
            _paper("p2", "pubmed"),
            _paper("p3", "pubmed"),
            _paper("p4", "pubmed"),
        ],
        "source_counts": {"pubmed": 4},
        "failed_sources": [],
    }

    redis = _FakeRedis()

    first = await build_all_source_results(
        q="machine learning cancer",
        sort="relevance",
        limit=None,
        page=1,
        n=2,
        redis=redis,
    )

    snapshot_id = first["snapshot_id"]
    assert snapshot_id

    repeated = await build_all_source_results(
        q="machine learning cancer",
        sort="relevance",
        limit=None,
        page=1,
        n=2,
        redis=redis,
        snapshot_id=snapshot_id,
    )

    assert repeated["snapshot_id"] == snapshot_id
    assert [paper.id for paper in first["papers"]] == ["p1", "p2"]
    assert [paper.id for paper in repeated["papers"]] == ["p1", "p2"]
    assert repeated["total_count"] == first["total_count"] == 4

    mock_fetch_all_source_candidates.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "changed_params",
    [
        {"q": "beta"},
        {"year_min": 2021},
        {"year_max": 2024},
        {"has_abstract": True},
        {"mesh": "Humans"},
        {"mesh_mode": "and"},
    ],
    ids=[
        "different-query",
        "different-year-min",
        "different-year-max",
        "different-abstract-filter",
        "different-mesh",
        "different-mesh-mode",
    ],
)
@patch("app.all_sources.fetch_all_source_candidates")
async def test_build_all_source_results_rejects_snapshot_for_different_query(
    mock_fetch_all_source_candidates,
    changed_params,
) -> None:
    from app.all_sources import build_all_source_results

    alpha_papers = [
        _paper("a1", "pubmed"),
        _paper("a2", "pubmed"),
    ]

    beta_papers = [
        _paper("b1", "pubmed"),
        _paper("b2", "pubmed"),
    ]

    mock_fetch_all_source_candidates.side_effect = [
        {
            "combined_raw": alpha_papers,
            "source_counts": {"pubmed": 2},
            "failed_sources": [],
        },
        {
            "combined_raw": beta_papers,
            "source_counts": {"pubmed": 2},
            "failed_sources": [],
        },
    ]

    redis = _FakeRedis()

    base_params = {
        "q": "alpha",
        "sort": "relevance",
        "limit": None,
        "page": 1,
        "n": 2,
        "year_min": 2020,
        "year_max": 2025,
        "has_abstract": False,
        "mesh": "Humans|Adolescent",
        "mesh_mode": "or",
    }

    alpha = await build_all_source_results(
        **base_params,
        redis=redis,
    )

    alpha_snapshot_id = alpha["snapshot_id"]

    assert alpha_snapshot_id is not None

    updated_params = {
        **base_params,
        **changed_params,
    }

    beta = await build_all_source_results(
        **updated_params,
        redis=redis,
        snapshot_id=alpha_snapshot_id,
    )

    assert [paper.id for paper in alpha["papers"]] == ["a1", "a2"]
    assert [paper.id for paper in beta["papers"]] == ["b1", "b2"]

    assert beta["snapshot_id"] is not None
    assert beta["snapshot_id"] != alpha_snapshot_id
    assert mock_fetch_all_source_candidates.await_count == 2


@pytest.mark.anyio
@patch("app.all_sources.fetch_all_source_candidates")
async def test_build_all_source_results_does_not_return_snapshot_id_when_store_fails(
    mock_fetch_all_source_candidates,
) -> None:
    from app.all_sources import build_all_source_results

    mock_fetch_all_source_candidates.return_value = {
        "combined_raw": [
            _paper("p1", "pubmed"),
            _paper("p2", "pubmed"),
        ],
        "source_counts": {"pubmed": 2},
        "failed_sources": [],
    }

    class FailingRedis:
        async def get(self, key: str):
            return None

        async def set(self, key: str, value: str, ex: int | None = None):
            raise RuntimeError("Redis unavailable")

    result = await build_all_source_results(
        q="cancer",
        sort="relevance",
        limit=None,
        page=1,
        n=2,
        redis=FailingRedis(),
    )

    assert [paper.id for paper in result["papers"]] == ["p1", "p2"]
    assert result["snapshot_id"] is None
    assert mock_fetch_all_source_candidates.await_count == 1


@pytest.mark.anyio
@patch("app.all_sources.fetch_all_source_candidates")
async def test_build_all_source_results_rebuilds_expired_snapshot_with_new_id(
    mock_fetch_all_source_candidates,
) -> None:
    from app.all_sources import build_all_source_results

    first_papers = [
        _paper("p1", "pubmed"),
        _paper("p2", "pubmed"),
    ]

    refreshed_papers = [
        _paper("x1", "pubmed"),
        _paper("x2", "pubmed"),
    ]

    mock_fetch_all_source_candidates.side_effect = [
        {
            "combined_raw": first_papers,
            "source_counts": {"pubmed": 2},
            "failed_sources": [],
        },
        {
            "combined_raw": refreshed_papers,
            "source_counts": {"pubmed": 2},
            "failed_sources": [],
        },
    ]

    redis = _FakeRedis()

    first = await build_all_source_results(
        q="cancer",
        sort="relevance",
        limit=None,
        page=1,
        n=2,
        redis=redis,
    )

    old_snapshot_id = first["snapshot_id"]
    assert old_snapshot_id

    # Simulate an expired Redis snapshot.
    redis.data.clear()

    refreshed = await build_all_source_results(
        q="cancer",
        sort="relevance",
        limit=None,
        page=1,
        n=2,
        redis=redis,
        snapshot_id=old_snapshot_id,
    )

    assert [paper.id for paper in refreshed["papers"]] == ["x1", "x2"]
    assert refreshed["snapshot_id"]
    assert refreshed["snapshot_id"] != old_snapshot_id
    assert mock_fetch_all_source_candidates.await_count == 2


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_passes_mesh_mode_to_europe_pmc(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    pubmed_result = Mock()
    pubmed_result.pmids = []
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = []

    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_doaj_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    await fetch_all_source_candidates(
        q="cancer",
        candidate_n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    mock_europe_pmc_search.assert_called_once_with(
        "cancer",
        n=20,
        cursor="*",
        sort="relevance",
        year_min=2020,
        year_max=2025,
        has_abstract=True,
        mesh="Humans|Adolescent",
        mesh_mode="and",
        title_only=False,
    )


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_passes_filters_to_semantic_scholar(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    mock_pubmed_search_page.return_value.pmids = []
    mock_pubmed_fetch_details.return_value = []
    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_doaj_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    result = await fetch_all_source_candidates(
        q="cancer",
        candidate_n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
    )

    mock_semantic_scholar_search.assert_called_once_with(
        "cancer",
        page=1,
        n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=True,
    )

    assert result["failed_sources"] == []


@pytest.mark.anyio
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_isolates_crossref_failure(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
) -> None:
    from app.connectors.crossref import CrossrefSearchError

    pubmed_result = Mock()
    pubmed_result.pmids = ["1"]
    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = [
        _paper("p1", "pubmed")
    ]

    mock_openalex_search.return_value = (
        [_paper("o1", "openalex")],
        1,
    )

    mock_crossref_search.side_effect = CrossrefSearchError(
        "Crossref search rate limit exceeded (HTTP 429)."
    )

    mock_doaj_search.return_value = (
        [_paper("d1", "doaj")],
        1,
    )

    mock_europe_pmc_search.return_value = (
        [_paper("e1", "europe_pmc")],
        1,
        None,
    )

    mock_semantic_scholar_search.return_value = (
        [_paper("s1", "semantic_scholar")],
        1,
    )

    result = await fetch_all_source_candidates(
        q="machine learning cancer",
        candidate_n=20,
    )

    assert result["source_counts"] == {
        "pubmed": 1,
        "openalex": 1,
        "crossref": 0,
        "doaj": 1,
        "europe_pmc": 1,
        "semantic_scholar": 1,
    }

    assert result["failed_sources"] == ["crossref"]

    sources = [
        paper.source for paper in result["combined_raw"]
    ]

    assert sources == [
        "pubmed",
        "openalex",
        "doaj",
        "europe_pmc",
        "semantic_scholar",
    ]

    assert len(result["combined_raw"]) == 5

    mock_crossref_search.assert_called_once()


@pytest.mark.anyio
@pytest.mark.parametrize("has_abstract", [False, True])
@patch("app.all_sources.search_semantic_scholar")
@patch("app.all_sources.europe_pmc_search")
@patch("app.all_sources.doaj_search")
@patch("app.all_sources.crossref_search")
@patch("app.all_sources.openalex_search")
@patch("app.all_sources.pubmed_fetch_details", new_callable=AsyncMock)
@patch("app.all_sources.pubmed_search_page", new_callable=AsyncMock)
async def test_fetch_all_source_candidates_doaj_excludes_empty_abstracts(
    mock_pubmed_search_page,
    mock_pubmed_fetch_details,
    mock_openalex_search,
    mock_crossref_search,
    mock_doaj_search,
    mock_europe_pmc_search,
    mock_semantic_scholar_search,
    has_abstract,
) -> None:
    from app.models.paper import Paper

    pubmed_result = Mock()
    pubmed_result.pmids = []

    mock_pubmed_search_page.return_value = pubmed_result
    mock_pubmed_fetch_details.return_value = []

    mock_openalex_search.return_value = ([], 0)
    mock_crossref_search.return_value = ([], 0)
    mock_europe_pmc_search.return_value = ([], 0, None)
    mock_semantic_scholar_search.return_value = ([], 0)

    mock_doaj_search.return_value = (
        [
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
        ],
        4,
    )

    result = await fetch_all_source_candidates(
        q="cancer",
        candidate_n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=has_abstract,
    )

    mock_doaj_search.assert_called_once_with(
        "cancer",
        page=1,
        n=20,
        year_min=2020,
        year_max=2025,
        has_abstract=has_abstract,
        title_only=False,
    )

    assert result["failed_sources"] == []

    expected_ids = (
        ["d1"] if has_abstract
        else ["d1", "d2", "d3", "d4"]
    )

    assert [
        paper.id
        for paper in result["combined_raw"]
        if paper.source == "doaj"
    ] == expected_ids


@pytest.mark.parametrize(
    ("year", "publication_date", "expected"),
    [
        (1800, None, 1800),
        (2024, None, 2024),
        (2199, None, 2199),
        (1799, None, None),
        (2200, None, None),
        (2646, None, None),
        (None, None, None),
        (None, "2024-06-15", 2024),
        (None, "2646-01-01", None),
        (None, "1401-01-01", None),
        (None, "invalid", None),
        (2646, "2646-01-01", None),
    ],
)
def test_all_year_value_respects_normalization_range(
    year,
    publication_date,
    expected,
) -> None:
    from app.all_sources import all_year_value

    paper = Paper(
        id="year-test",
        source="doaj",
        title="Publication year validation",
        year=year,
        publication_date=publication_date,
    )

    assert all_year_value(paper) == expected


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("sort", "expected_titles"),
    [
        (
            "date_asc",
            [
                "Paper A",
                "Paper C",
                "Paper B",
                "Paper D",
                "Paper E",
                "Paper F",
            ],
        ),
        (
            "date_desc",
            [
                "Paper B",
                "Paper D",
                "Paper C",
                "Paper A",
                "Paper E",
                "Paper F",
            ],
        ),
    ],
)
async def test_all_sources_chronological_snapshot_pagination(
    sort,
    expected_titles,
) -> None:
    from app.all_sources import build_all_source_results

    records = [
        ("b", "openalex", "Paper B", 2024, "10.1234/b"),
        ("e", "doaj", "Paper E", 2646, "10.1234/e"),
        ("a", "pubmed", "Paper A", 2020, "10.1234/a"),
        ("f", "semantic_scholar", "Paper F", None, "10.1234/f"),
        ("d", "europe_pmc", "Paper D", 2024, "10.1234/d"),
        ("c", "crossref", "Paper C", 2022, "10.1234/c"),
        ("a-duplicate", "crossref", "Paper A", 2020, "10.1234/a"),
    ]

    papers = [
        Paper(
            id=pid,
            source=source,
            title=title,
            year=year,
            doi=doi,
        )
        for pid, source, title, year, doi in records
    ]

    redis = _FakeRedis()

    with patch(
        "app.all_sources.fetch_all_source_candidates",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = {
            "combined_raw": papers,
            "source_counts": {
                "pubmed": 1,
                "openalex": 1,
                "crossref": 2,
                "doaj": 1,
                "europe_pmc": 1,
                "semantic_scholar": 1,
            },
            "failed_sources": [],
        }

        first = await build_all_source_results(
            q="chronological validation",
            sort=sort,
            limit=None,
            page=1,
            n=4,
            redis=redis,
        )

        snapshot_id = first["snapshot_id"]
        assert snapshot_id

        second = await build_all_source_results(
            q="chronological validation",
            sort=sort,
            limit=None,
            page=2,
            n=4,
            redis=redis,
            snapshot_id=snapshot_id,
        )

        assert first["total_count"] == 6
        assert second["total_count"] == 6

        assert first["duplicates_removed"] == 1
        assert second["duplicates_removed"] == 1

        assert len(first["papers"]) == 4
        assert len(second["papers"]) == 2

        assert second["snapshot_id"] == snapshot_id

        combined = first["papers"] + second["papers"]

        assert [p.title for p in combined] == expected_titles
        assert len({p.doi for p in combined}) == 6

        assert [p.title for p in first["all_papers"]] == expected_titles
        assert [p.title for p in second["all_papers"]] == expected_titles

        assert next(
            p.year for p in combined if p.title == "Paper E"
        ) == 2646

        assert mock_fetch.await_count == 1


@pytest.mark.anyio
async def test_all_sources_page_beyond_last_page_is_clamped() -> None:
    from app.all_sources import build_all_source_results

    papers = [
        _paper(f"p{i}", "pubmed")
        for i in range(1, 6)
    ]

    with patch(
        "app.all_sources.fetch_all_source_candidates",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = {
            "combined_raw": papers,
            "source_counts": {"pubmed": 5},
            "failed_sources": [],
        }

        result = await build_all_source_results(
            q="pagination boundary validation",
            sort="relevance",
            limit=None,
            page=5,
            n=2,
        )

        assert result["total_count"] == 5
        assert len(result["papers"]) == 1
        assert result["papers"][0].id == "p5"
        assert mock_fetch.await_count == 1


@pytest.mark.anyio
async def test_all_sources_snapshot_page_beyond_last_page_is_clamped() -> None:
    from app.all_sources import build_all_source_results

    papers = [
        _paper(f"p{i}", "pubmed")
        for i in range(1, 6)
    ]

    redis = _FakeRedis()

    with patch(
        "app.all_sources.fetch_all_source_candidates",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = {
            "combined_raw": papers,
            "source_counts": {"pubmed": 5},
            "failed_sources": [],
        }

        first = await build_all_source_results(
            q="snapshot pagination boundary validation",
            sort="relevance",
            limit=None,
            page=1,
            n=2,
            redis=redis,
        )

        snapshot_id = first["snapshot_id"]
        assert snapshot_id

        result = await build_all_source_results(
            q="snapshot pagination boundary validation",
            sort="relevance",
            limit=None,
            page=5,
            n=2,
            redis=redis,
            snapshot_id=snapshot_id,
        )

        assert first["total_count"] == 5
        assert [p.id for p in first["papers"]] == ["p1", "p2"]

        assert result["total_count"] == 5
        assert len(result["papers"]) == 1
        assert result["papers"][0].id == "p5"
        assert result["snapshot_id"] == snapshot_id
        assert mock_fetch.await_count == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("record_count", "page", "expected_ids"),
    [
        (5, 0, ["p1", "p2"]),
        (5, -1, ["p1", "p2"]),
        (0, 1, []),
        (0, 5, []),
    ],
)
async def test_all_sources_pagination_boundary_cases(
    record_count,
    page,
    expected_ids,
) -> None:
    from app.all_sources import build_all_source_results

    papers = [
        _paper(f"p{i}", "pubmed")
        for i in range(1, record_count + 1)
    ]

    redis = _FakeRedis()

    with patch(
        "app.all_sources.fetch_all_source_candidates",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = {
            "combined_raw": papers,
            "source_counts": {"pubmed": record_count},
            "failed_sources": [],
        }

        first = await build_all_source_results(
            q="pagination boundary cases",
            sort="relevance",
            limit=None,
            page=page,
            n=2,
            redis=redis,
        )

        snapshot_id = first["snapshot_id"]
        assert snapshot_id

        second = await build_all_source_results(
            q="pagination boundary cases",
            sort="relevance",
            limit=None,
            page=page,
            n=2,
            redis=redis,
            snapshot_id=snapshot_id,
        )

        for result in (first, second):
            assert result["total_count"] == record_count
            assert len(result["all_papers"]) == record_count
            assert [p.id for p in result["papers"]] == expected_ids
            assert result["duplicates_removed"] == 0

        assert second["snapshot_id"] == snapshot_id
        assert mock_fetch.await_count == 1

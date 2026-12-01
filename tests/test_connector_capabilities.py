import pytest

from app.connector_capabilities import (
    CONNECTOR_CAPABILITIES,
    get_search_mode_capabilities,
    get_search_source_capabilities,
    get_search_source_supported_sorts,
)


def test_all_expected_sources_are_registered():
    assert set(CONNECTOR_CAPABILITIES) == {
        "all",
        "pubmed",
        "europe_pmc",
        "openalex",
        "crossref",
        "doaj",
        "semantic_scholar",
    }


@pytest.mark.parametrize(
    ("source", "pagination_type"),
    [
        ("all", "snapshot"),
        ("pubmed", "page"),
        ("europe_pmc", "cursor"),
        ("openalex", "page"),
        ("crossref", "page"),
        ("doaj", "page"),
    ],
)
def test_default_pagination_types(source, pagination_type):
    capabilities = get_search_mode_capabilities(source)

    assert capabilities.pagination_type == pagination_type


def test_semantic_scholar_relevance_capabilities():
    capabilities = get_search_mode_capabilities(
        "semantic_scholar",
        "relevance",
    )

    assert capabilities.pagination_type == "page"
    assert capabilities.supported_sorts == ("relevance",)
    assert capabilities.supports_previous is True
    assert capabilities.supports_last is False
    assert capabilities.supports_page_jump is False
    assert capabilities.max_result_window == 1000


def test_semantic_scholar_bulk_capabilities():
    capabilities = get_search_mode_capabilities(
        "semantic_scholar",
        "bulk",
    )

    assert capabilities.pagination_type == "token"
    assert capabilities.supported_sorts == ("date_desc", "date_asc")
    assert capabilities.supports_previous is True
    assert capabilities.supports_last is False
    assert capabilities.supports_page_jump is False
    assert capabilities.supports_year_filter is True


def test_pubmed_ui_sorts_match_default_mode():
    assert get_search_source_supported_sorts("pubmed") == (
        "relevance",
        "date_desc",
    )


def test_pubmed_oldest_first_is_not_declared_supported():
    capabilities = get_search_mode_capabilities("pubmed")

    assert "date_desc" in capabilities.supported_sorts
    assert "date_asc" not in capabilities.supported_sorts


def test_doaj_result_window_is_declared():
    capabilities = get_search_mode_capabilities("doaj")

    assert capabilities.max_result_window == 1000


def test_crossref_result_window_is_declared():
    capabilities = get_search_mode_capabilities("crossref")

    assert capabilities.max_result_window == 10000


def test_doaj_supports_relevance_sort_only():
    capabilities = get_search_mode_capabilities("doaj")

    assert capabilities.supported_sorts == ("relevance",)


def test_search_source_default_mode_is_used():
    connector = get_search_source_capabilities("semantic_scholar")
    capabilities = get_search_mode_capabilities("semantic_scholar")

    assert connector.default_mode == "relevance"
    assert capabilities is connector.modes["relevance"]


def test_europe_pmc_filter_capabilities():
    capabilities = get_search_mode_capabilities("europe_pmc")

    assert capabilities.supports_year_filter is True
    assert capabilities.supports_abstract_filter is True
    assert capabilities.supports_mesh_filter is True


def test_all_sources_does_not_expose_partial_mesh_filter():
    capabilities = get_search_mode_capabilities("all")

    assert capabilities.supports_mesh_filter is False


def test_semantic_scholar_relevance_filter_capabilities():
    capabilities = get_search_mode_capabilities(
        "semantic_scholar",
        "relevance",
    )

    assert capabilities.supports_year_filter is False
    assert capabilities.supports_abstract_filter is True


def test_openalex_filter_capabilities():
    capabilities = get_search_mode_capabilities("openalex")

    assert capabilities.supports_year_filter is True
    assert capabilities.supports_abstract_filter is True
    assert capabilities.supports_mesh_filter is False


def test_crossref_filter_capabilities():
    capabilities = get_search_mode_capabilities("crossref")

    assert capabilities.supports_year_filter is True
    assert capabilities.supports_abstract_filter is True
    assert capabilities.supports_mesh_filter is False


def test_semantic_scholar_ui_sorts_include_all_modes():
    assert get_search_source_supported_sorts("semantic_scholar") == (
        "relevance",
        "date_desc",
        "date_asc",
    )


@pytest.mark.parametrize("source", ["pubmed", "openalex"])
def test_basic_paging_result_window_is_declared(source):
    capabilities = get_search_mode_capabilities(source)

    assert capabilities.max_result_window == 10_000


@pytest.mark.parametrize(
    ("source", "mode", "expected"),
    [
        ("pubmed", None, 10_000),
        ("openalex", None, 10_000),
        ("crossref", None, 10_000),
        ("doaj", None, 1_000),
        ("semantic_scholar", "relevance", 1_000),
    ],
)
def test_get_required_result_window(source, mode, expected):
    from app.connector_capabilities import get_required_result_window

    assert get_required_result_window(source, mode) == expected


@pytest.mark.parametrize(
    ("source", "mode"),
    [
        ("all", None),
        ("europe_pmc", None),
        ("semantic_scholar", "bulk"),
    ],
)
def test_get_required_result_window_raises_when_missing(source, mode):
    from app.connector_capabilities import get_required_result_window

    with pytest.raises(ValueError, match="No result window declared"):
        get_required_result_window(source, mode)

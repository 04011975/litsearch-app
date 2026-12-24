
import pytest

from app.connectors.openalex import (
    _extract_authors,
    _extract_pmcid,
    _normalize_doi,
)


def test_openalex_normalize_doi_existing_behavior():
    assert _normalize_doi("10.1000/EXAMPLE") == "10.1000/example"
    assert (
        _normalize_doi("https://doi.org/10.1000/EXAMPLE")
        == "10.1000/example"
    )
    assert _normalize_doi("doi:10.1000/EXAMPLE") == "10.1000/example"
    assert _normalize_doi("") is None

    # Bestaand gedrag: geen strikte DOI-validatie.
    assert _normalize_doi("invalid-doi") == "invalid-doi"



def test_openalex_search_maps_metadata(monkeypatch):
    from app.connectors.openalex import openalex_search
    import app.connectors.openalex as openalex

    work = {
        "id": "https://openalex.org/W123456789",
        "doi": "https://doi.org/10.1000/example",
        "ids": {
            "pmcid": "https://www.ncbi.nlm.nih.gov/pmc/articles/2675494",
        },
        "title": "Example Article",
        "publication_year": 2024,
        "authorships": [
            {"author": {"display_name": "Jane Doe"}}
        ],
        "primary_location": {
            "landing_page_url": "https://example.org/article",
            "source": {"display_name": "Example Journal"},
        },
        "abstract_inverted_index": {
            "Example": [0],
            "abstract": [1],
        },
        "concepts": [
            {"display_name": "Machine Learning"}
        ],
    }

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {
                "results": [work],
                "meta": {"count": 1},
            }

    monkeypatch.setattr(
        openalex.requests,
        "get",
        lambda *args, **kwargs: FakeResponse(),
    )

    papers, total = openalex_search("example")

    assert total == 1
    assert len(papers) == 1

    paper = papers[0]

    assert paper.id == "W123456789"
    assert paper.source == "openalex"
    assert paper.title == "Example Article"
    assert paper.authors == ["Jane Doe"]
    assert paper.journal == "Example Journal"
    assert paper.year == 2024
    assert paper.doi == "10.1000/example"
    assert paper.url == "https://example.org/article"
    assert paper.abstract == "Example abstract"
    assert paper.concepts == ["Machine Learning"]
    assert paper.pmcid == "PMC2675494"


def test_openalex_fetch_detail_maps_metadata(monkeypatch):
    import app.connectors.openalex as openalex

    work = {
        "id": "https://openalex.org/W123456789",
        "doi": "https://doi.org/10.1000/example",
        "ids": {
            "pmcid": "https://www.ncbi.nlm.nih.gov/pmc/articles/2675494",
        },
        "title": "Example Article",
        "publication_year": 2024,
        "authorships": [
            {"author": {"display_name": "Jane Doe"}}
        ],
        "primary_location": {
            "landing_page_url": "https://example.org/article",
            "source": {"display_name": "Example Journal"},
        },
        "abstract_inverted_index": {
            "Example": [0],
            "abstract": [1],
        },
        "concepts": [
            {"display_name": "Machine Learning"}
        ],
    }

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return work

    def fake_get(url, *, params, timeout, headers):
        assert url == "https://api.openalex.org/works/W123456789"
        return FakeResponse()

    monkeypatch.setattr(openalex.requests, "get", fake_get)

    paper = openalex.openalex_fetch_detail("W123456789")

    assert paper is not None
    assert paper.id == "W123456789"
    assert paper.source == "openalex"
    assert paper.title == "Example Article"
    assert paper.authors == ["Jane Doe"]
    assert paper.journal == "Example Journal"
    assert paper.year == 2024
    assert paper.doi == "10.1000/example"
    assert paper.url == "https://example.org/article"
    assert paper.abstract == "Example abstract"
    assert paper.concepts == ["Machine Learning"]
    assert paper.pmcid == "PMC2675494"


def test_openalex_fetch_detail_uses_requested_id_when_response_id_missing(
    monkeypatch,
):
    import app.connectors.openalex as openalex

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {
                "title": "Article Without Response ID",
                "publication_year": 2024,
            }

    def fake_get(url, *, params, timeout, headers):
        assert url == "https://api.openalex.org/works/W123456789"
        return FakeResponse()

    monkeypatch.setattr(openalex.requests, "get", fake_get)

    paper = openalex.openalex_fetch_detail("W123456789")

    assert paper is not None
    assert paper.id == "W123456789"
    assert paper.title == "Article Without Response ID"
    assert paper.source == "openalex"
    assert paper.pmcid is None


def test_openalex_extract_authors_decodes_html_entities():
    work = {
        "authorships": [
            {"author": {"display_name": "Gr&uuml;ndner Julian"}},
            {"author": {"display_name": "Hans‐Ulrich Prokosch"}},
            {"author": {"display_name": "St&uuml;rzl Michael"}},
            {"author": {"display_name": "Roland S. Croner"}},
            {"author": {"display_name": "Jan Christoph"}},
            {"author": {"display_name": "Dennis Toddenroth"}},
            {"author": {"display_name": ""}},
            {"author": {"display_name": None}},
            {"author": {}},
            {},
        ]
    }

    assert _extract_authors(work) == [
        "Gründner Julian",
        "Hans‐Ulrich Prokosch",
        "Stürzl Michael",
        "Roland S. Croner",
        "Jan Christoph",
        "Dennis Toddenroth",
    ]

    assert _extract_authors({}) == []
    assert _extract_authors({"authorships": []}) == []
    assert _extract_authors({"authorships": None}) == []


@pytest.mark.parametrize(
    "work, expected",
    [
        (
            {"ids": {"pmcid": "https://www.ncbi.nlm.nih.gov/pmc/articles/2675494"}},
            "PMC2675494",
        ),
        (
            {"ids": {"pmcid": "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC2675494/"}},
            "PMC2675494",
        ),
        (
            {"ids": {"pmcid": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8829812/"}},
            "PMC8829812",
        ),
        ({"ids": {"pmcid": "PMC9613681"}}, "PMC9613681"),
        ({"ids": {"pmcid": "pmc9613681"}}, "PMC9613681"),
        ({"ids": {"pmcid": " PMC9613681 "}}, "PMC9613681"),
        ({}, None),
        ({"ids": None}, None),
        ({"ids": {}}, None),
        ({"ids": []}, None),
        ({"ids": {"pmcid": None}}, None),
        ({"ids": {"pmcid": ""}}, None),
        ({"ids": {"pmcid": "   "}}, None),
        ({"ids": {"pmcid": 2675494}}, None),
        ({"ids": {"pmcid": "2675494"}}, None),
        ({"ids": {"pmcid": "invalid-pmcid"}}, None),
        ({"ids": {"pmcid": "PMC0"}}, None),
        ({"ids": {"pmcid": "PMC123ABC"}}, None),
        (
            {"ids": {"pmcid": "https://example.org/articles/PMC2675494"}},
            None,
        ),
        (
            {"ids": {"pmcid": "https://www.ncbi.nlm.nih.gov/pmc/articles/2675494/extra"}},
            None,
        ),
        (
            {"ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/2675494"}},
            None,
        ),
        (
            {
                "locations": [
                    {
                        "landing_page_url":
                            "https://pmc.ncbi.nlm.nih.gov/articles/PMC2675494/"
                    }
                ]
            },
            None,
        ),
    ],
)
def test_openalex_extract_pmcid(work, expected):
    assert _extract_pmcid(work) == expected

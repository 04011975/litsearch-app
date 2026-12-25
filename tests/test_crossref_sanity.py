from unittest.mock import Mock, patch

from app.connectors.crossref import crossref_search

from app.connectors.crossref import _map_item_to_paper

import pytest
import requests

@patch("app.connectors.crossref.requests.get")
def test_crossref_search_adds_has_abstract_filter(mock_get):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "message": {
            "total-results": 0,
            "items": [],
        }
    }
    mock_get.return_value = response

    crossref_search(
        "machine learning cancer",
        page=1,
        n=10,
        year_min=2020,
        has_abstract=True,
    )

    params = mock_get.call_args.kwargs["params"]

    assert params["filter"] == "from-pub-date:2020-01-01,has-abstract:true"


@patch("app.connectors.crossref.requests.get")
def test_crossref_search_does_not_add_abstract_filter_when_disabled(mock_get):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "message": {
            "total-results": 0,
            "items": [],
        }
    }
    mock_get.return_value = response

    crossref_search(
        "machine learning cancer",
        page=1,
        n=10,
        year_min=2020,
        year_max=2025,
        has_abstract=False,
    )

    params = mock_get.call_args.kwargs["params"]

    assert params["filter"] == ("from-pub-date:2020-01-01," "until-pub-date:2025-12-31")


@patch("app.connectors.crossref.requests.get")
def test_crossref_fetch_detail_encodes_special_doi_characters(mock_get):
    from app.connectors.crossref import crossref_fetch_detail

    response = Mock()
    response.status_code = 404
    mock_get.return_value = response

    crossref_fetch_detail("10.1000/example?part=1#section")

    mock_get.assert_called_once()

    url = mock_get.call_args.args[0]

    assert url == (
        "https://api.crossref.org/works/" "10.1000%2Fexample%3Fpart%3D1%23section"
    )


@patch("app.connectors.crossref.requests.get")
def test_crossref_fetch_detail_rejects_empty_identifier(mock_get):
    from app.connectors.crossref import crossref_fetch_detail

    assert crossref_fetch_detail("") is None
    assert crossref_fetch_detail(None) is None

    mock_get.assert_not_called()


@patch("app.connectors.crossref.requests.get")
def test_crossref_fetch_detail_raises_on_rate_limit(mock_get):
    import pytest

    from app.connectors.crossref import crossref_fetch_detail

    response = Mock()
    response.status_code = 429
    response.raise_for_status.side_effect = (
        __import__("requests").exceptions.HTTPError(
            "429 Too Many Requests"
        )
    )
    mock_get.return_value = response

    with pytest.raises(
        __import__("requests").exceptions.HTTPError
    ):
        crossref_fetch_detail("10.1000/example")

    mock_get.assert_called_once()


@patch("app.connectors.crossref.requests.get")
def test_crossref_fetch_detail_raises_on_server_error(mock_get):
    from app.connectors.crossref import crossref_fetch_detail

    response = Mock()
    response.status_code = 503
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "503 Service Unavailable"
    )
    mock_get.return_value = response

    with pytest.raises(requests.exceptions.HTTPError):
        crossref_fetch_detail("10.1000/example")

    mock_get.assert_called_once()


@patch("app.connectors.crossref.requests.get")
def test_crossref_fetch_detail_raises_on_timeout(mock_get):
    from app.connectors.crossref import crossref_fetch_detail

    mock_get.side_effect = requests.exceptions.Timeout(
        "Crossref request timed out"
    )

    with pytest.raises(requests.exceptions.Timeout):
        crossref_fetch_detail("10.1000/example")

    mock_get.assert_called_once()


def test_crossref_mapping_normalizes_doi_url():
    paper = _map_item_to_paper(
        {
            "DOI": "https://dx.doi.org/10.1000/Example",
            "title": ["Example publication"],
            "URL": "https://doi.org/10.1000/Example",
        }
    )

    assert paper.doi == "10.1000/example"
    assert paper.id == "10.1000/example"


def test_crossref_mapping_rejects_invalid_doi():
    paper = _map_item_to_paper(
        {
            "DOI": "not-a-valid-doi",
            "title": ["Example publication"],
            "URL": "https://example.org/publication",
        }
    )

    assert paper.doi is None
    assert paper.id == "https://example.org/publication"


@patch("app.connectors.crossref.requests.get")
def test_crossref_search_title_only_uses_title_query(mock_get):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "message": {
            "total-results": 0,
            "items": [],
        }
    }
    mock_get.return_value = response

    crossref_search(
        "Machine Learning in Cancer",
        page=1,
        n=10,
        title_only=True,
    )

    params = mock_get.call_args.kwargs["params"]

    assert params["query.title"] == "Machine Learning in Cancer"
    assert "query" not in params


@patch("app.connectors.crossref.requests.get")
def test_crossref_search_default_uses_general_query(mock_get):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "message": {
            "total-results": 0,
            "items": [],
        }
    }
    mock_get.return_value = response

    crossref_search(
        "machine learning cancer",
        page=1,
        n=10,
    )

    params = mock_get.call_args.kwargs["params"]

    assert params["query"] == "machine learning cancer"
    assert "query.title" not in params


@pytest.mark.parametrize(
    "sort, expected_sort, expected_order",
    [
        ("relevance", None, None),
        ("date_desc", "published", "desc"),
        ("date_asc", "published", "asc"),
    ],
)
@patch("app.connectors.crossref.requests.get")
def test_crossref_search_sort_mapping(
    mock_get,
    sort,
    expected_sort,
    expected_order,
):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "message": {
            "total-results": 0,
            "items": [],
        }
    }
    mock_get.return_value = response

    crossref_search(
        "cancer",
        page=1,
        n=10,
        sort=sort,
    )

    params = mock_get.call_args.kwargs["params"]

    if expected_sort is None:
        assert "sort" not in params
        assert "order" not in params
    else:
        assert params["sort"] == expected_sort
        assert params["order"] == expected_order


@pytest.mark.parametrize(
    "request_error",
    [
        requests.exceptions.Timeout,
        requests.exceptions.ConnectionError,
    ],
)
@patch("app.connectors.crossref.requests.get")
def test_crossref_search_raises_on_request_failure(
    mock_get,
    request_error,
):
    from app.connectors.crossref import CrossrefSearchError

    mock_get.side_effect = request_error(
        "Crossref request failed"
    )

    with pytest.raises(CrossrefSearchError) as exc_info:
        crossref_search("cancer", page=1, n=10)

    assert isinstance(exc_info.value.__cause__, request_error)
    mock_get.assert_called_once()


@patch("app.connectors.crossref.requests.get")
def test_crossref_search_raises_on_rate_limit(mock_get):
    from app.connectors.crossref import CrossrefSearchError

    response = Mock()
    response.status_code = 429
    mock_get.return_value = response

    with pytest.raises(CrossrefSearchError, match="HTTP 429"):
        crossref_search("cancer", page=1, n=10)

    mock_get.assert_called_once()
    response.json.assert_not_called()


@pytest.mark.parametrize("status_code", [400, 403, 404, 500, 502, 503])
@patch("app.connectors.crossref.requests.get")
def test_crossref_search_raises_on_http_error(
    mock_get,
    status_code,
):
    from app.connectors.crossref import CrossrefSearchError

    response = Mock()
    response.status_code = status_code
    response.raise_for_status.side_effect = (
        requests.exceptions.HTTPError(
            f"HTTP {status_code}"
        )
    )
    mock_get.return_value = response

    with pytest.raises(
        CrossrefSearchError,
        match=f"HTTP {status_code}",
    ) as exc_info:
        crossref_search("cancer", page=1, n=10)

    assert isinstance(
        exc_info.value.__cause__,
        requests.exceptions.HTTPError,
    )

    mock_get.assert_called_once()
    response.json.assert_not_called()


@patch("app.connectors.crossref.requests.get")
def test_crossref_search_raises_on_invalid_json(mock_get):
    from app.connectors.crossref import CrossrefSearchError

    response = Mock()
    response.status_code = 200
    response.json.side_effect = ValueError(
        "Invalid JSON response"
    )
    mock_get.return_value = response

    with pytest.raises(
        CrossrefSearchError,
        match="invalid JSON",
    ) as exc_info:
        crossref_search("cancer", page=1, n=10)

    assert isinstance(exc_info.value.__cause__, ValueError)

    mock_get.assert_called_once()
    response.raise_for_status.assert_called_once()
    response.json.assert_called_once()


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {},
        {"message": None},
        {"message": []},
        {"message": {"total-results": 0}},
        {"message": {"total-results": 0, "items": None}},
        {"message": {"total-results": 0, "items": {}}},
        {"message": {"items": []}},
        {"message": {"total-results": None, "items": []}},
        {"message": {"total-results": "0", "items": []}},
        {"message": {"total-results": -1, "items": []}},
        {"message": {"total-results": True, "items": []}},
    ],
)
@patch("app.connectors.crossref.requests.get")
def test_crossref_search_raises_on_invalid_response_structure(
    mock_get,
    payload,
):
    from app.connectors.crossref import CrossrefSearchError

    response = Mock()
    response.status_code = 200
    response.json.return_value = payload
    mock_get.return_value = response

    with pytest.raises(CrossrefSearchError):
        crossref_search("cancer", page=1, n=10)

    mock_get.assert_called_once()
    response.json.assert_called_once()


@patch("app.connectors.crossref.requests.get")
def test_crossref_search_returns_empty_results_on_success(mock_get):
    response = Mock()
    response.status_code = 200
    response.json.return_value = {
        "message": {
            "total-results": 0,
            "items": [],
        }
    }
    mock_get.return_value = response

    papers, total = crossref_search(
        "cancer",
        page=1,
        n=10,
    )

    assert papers == []
    assert total == 0

    mock_get.assert_called_once()
    response.raise_for_status.assert_called_once()
    response.json.assert_called_once()


def test_crossref_mapping_prefers_published_date():
    paper = _map_item_to_paper(
        {
            "DOI": "10.1000/example",
            "title": ["Example publication"],
            "published": {"date-parts": [[2024, 12, 31]]},
            "published-print": {"date-parts": [[2025, 9]]},
            "published-online": {"date-parts": [[2024, 12, 31]]},
            "issued": {"date-parts": [[2024, 12, 31]]},
        }
    )

    assert paper.year == 2024
    assert paper.publication_date == "2024-12-31"


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("<jats:p/>", None),
        ("<jats:p></jats:p>", None),
        ("<jats:p>&#160;</jats:p>", None),
        ("<jats:p>Research results</jats:p>",
         "<jats:p>Research results</jats:p>"),
        ("Research results", "Research results"),
    ],
)
def test_crossref_mapping_abstract_content(raw, expected):
    paper = _map_item_to_paper(
        {
            "DOI": "10.1000/example",
            "title": ["Example publication"],
            "abstract": raw,
        }
    )

    assert paper.abstract == expected

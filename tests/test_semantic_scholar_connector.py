import pytest

from app.connectors.semantic_scholar import (
    SemanticScholarError,
    search_semantic_scholar,
)


def test_relevance_rejects_offset_outside_result_window(monkeypatch):
    calls = []

    def fake_request(*args, **kwargs):
        calls.append((args, kwargs))
        return {"data": [], "total": 5000}

    monkeypatch.setattr(
        "app.connectors.semantic_scholar._request",
        fake_request,
    )

    with pytest.raises(SemanticScholarError):
        search_semantic_scholar(
            q="glioblastoma",
            page=201,
            n=5,
        )

    assert calls == []


def test_relevance_limits_partial_last_page_to_result_window(monkeypatch):
    calls = []

    def fake_request(url, params):
        calls.append(params.copy())
        return {"data": [], "total": 5000}

    monkeypatch.setattr(
        "app.connectors.semantic_scholar._request",
        fake_request,
    )

    papers, total = search_semantic_scholar(
        q="glioblastoma",
        page=34,
        n=30,
    )

    assert len(calls) == 1
    assert calls[0]["offset"] == 990
    assert calls[0]["limit"] == 10
    assert total == 5000
    assert papers == []


@pytest.mark.parametrize(
    "page,n,expected_offset,expected_limit",
    [
        (1, 5, 0, 5),
        (199, 5, 990, 5),
        (200, 5, 995, 5),
        (10, 100, 900, 100),
        (33, 30, 960, 30),
        (34, 30, 990, 10),
        (1000, 1, 999, 1),
    ],
)
def test_relevance_valid_result_window_boundaries(
    monkeypatch,
    page,
    n,
    expected_offset,
    expected_limit,
):
    calls = []

    def fake_request(url, params):
        calls.append(params.copy())
        return {"data": [], "total": 5000}

    monkeypatch.setattr(
        "app.connectors.semantic_scholar._request",
        fake_request,
    )

    papers, total = search_semantic_scholar(
        q="glioblastoma",
        page=page,
        n=n,
    )

    assert len(calls) == 1
    assert calls[0]["offset"] == expected_offset
    assert calls[0]["limit"] == expected_limit
    assert calls[0]["offset"] + calls[0]["limit"] <= 1000
    assert total == 5000
    assert papers == []


@pytest.mark.parametrize(
    "page,n,expected_offset",
    [
        (201, 5, 1000),
        (202, 5, 1005),
        (500, 5, 2495),
        (11, 100, 1000),
        (35, 30, 1020),
        (1001, 1, 1000),
    ],
)
def test_relevance_invalid_result_window_boundaries(
    monkeypatch,
    page,
    n,
    expected_offset,
):
    calls = []

    def fake_request(*args, **kwargs):
        calls.append((args, kwargs))
        return {"data": [], "total": 5000}

    monkeypatch.setattr(
        "app.connectors.semantic_scholar._request",
        fake_request,
    )

    with pytest.raises(
        SemanticScholarError,
        match=(
            rf"offset {expected_offset} "
            r"is outside the result window of 1000 results"
        ),
    ):
        search_semantic_scholar(
            q="glioblastoma",
            page=page,
            n=n,
        )

    assert calls == []


@pytest.mark.parametrize(
    "has_abstract,expected_ids",
    [
        (False, ["ss-1", "ss-2", "ss-3", "ss-4", "ss-5"]),
        (True, ["ss-1"]),
    ],
)
def test_relevance_applies_local_abstract_filter(
    monkeypatch,
    has_abstract,
    expected_ids,
):
    calls = []

    records = [
        {
            "paperId": "ss-1",
            "title": "Paper with abstract",
            "year": 2023,
            "abstract": "  Study results  ",
        },
        {
            "paperId": "ss-2",
            "title": "Paper with null abstract",
            "year": 2023,
            "abstract": None,
        },
        {
            "paperId": "ss-3",
            "title": "Paper with empty abstract",
            "year": 2023,
            "abstract": "",
        },
        {
            "paperId": "ss-4",
            "title": "Paper with whitespace abstract",
            "year": 2023,
            "abstract": "   ",
        },
        {
            "paperId": "ss-5",
            "title": "Paper without abstract field",
            "year": 2023,
        },
    ]

    def fake_request(url, params):
        calls.append(params.copy())
        return {"data": records, "total": 5000}

    monkeypatch.setattr(
        "app.connectors.semantic_scholar._request",
        fake_request,
    )

    papers, total = search_semantic_scholar(
        q="glioblastoma",
        page=1,
        n=5,
        has_abstract=has_abstract,
    )

    assert len(calls) == 1
    assert set(calls[0]) == {
        "query",
        "offset",
        "limit",
        "fields",
    }
    assert calls[0]["query"] == "glioblastoma"
    assert calls[0]["offset"] == 0
    assert calls[0]["limit"] == 5

    assert [paper.id for paper in papers] == expected_ids
    assert papers[0].abstract == "Study results"
    assert total == 5000

    if not has_abstract:
        assert all(
            paper.abstract is None for paper in papers[1:]
        )


@pytest.mark.parametrize(
    "year_min,year_max,expected_year",
    [
        (None, None, None),
        (2020, None, "2020-"),
        (None, 2025, "-2025"),
        (2020, 2025, "2020-2025"),
    ],
)
def test_bulk_constructs_server_side_year_filter(
    monkeypatch,
    year_min,
    year_max,
    expected_year,
):
    from app.connectors.semantic_scholar import (
        BULK_SEARCH_URL,
        BULK_SEARCH_FIELDS,
        search_semantic_scholar_bulk,
    )

    calls = []

    def fake_request(url, params):
        calls.append((url, params.copy()))
        return {
            "data": [],
            "total": 5000,
            "token": "next-token",
        }

    monkeypatch.setattr(
        "app.connectors.semantic_scholar._request",
        fake_request,
    )

    papers, total, next_token = search_semantic_scholar_bulk(
        q="glioblastoma",
        n=5,
        sort="publicationDate:desc",
        year_min=year_min,
        year_max=year_max,
    )

    expected_params = {
        "query": "glioblastoma",
        "fields": BULK_SEARCH_FIELDS,
        "limit": 5,
        "sort": "publicationDate:desc",
    }

    if expected_year is not None:
        expected_params["year"] = expected_year

    assert len(calls) == 1
    assert calls[0] == (BULK_SEARCH_URL, expected_params)
    assert papers == []
    assert total == 5000
    assert next_token == "next-token"


@pytest.mark.parametrize(
    "has_abstract,expected_ids",
    [
        (False, ["ss-1", "ss-2", "ss-3", "ss-4", "ss-5"]),
        (True, ["ss-1"]),
    ],
)
def test_bulk_applies_local_abstract_filter(
    monkeypatch,
    has_abstract,
    expected_ids,
):
    from app.connectors.semantic_scholar import (
        BULK_SEARCH_URL,
        BULK_SEARCH_FIELDS,
        search_semantic_scholar_bulk,
    )

    calls = []

    records = [
        {
            "paperId": "ss-1",
            "title": "Paper with abstract",
            "year": 2025,
            "abstract": "  Study results  ",
        },
        {
            "paperId": "ss-2",
            "title": "Paper with null abstract",
            "year": 2024,
            "abstract": None,
        },
        {
            "paperId": "ss-3",
            "title": "Paper with empty abstract",
            "year": 2023,
            "abstract": "",
        },
        {
            "paperId": "ss-4",
            "title": "Paper with whitespace abstract",
            "year": 2022,
            "abstract": "   ",
        },
        {
            "paperId": "ss-5",
            "title": "Paper without abstract field",
            "year": 2020,
        },
    ]

    def fake_request(url, params):
        calls.append((url, params.copy()))
        return {
            "data": records,
            "total": 5000,
            "token": "next-token",
        }

    monkeypatch.setattr(
        "app.connectors.semantic_scholar._request",
        fake_request,
    )

    papers, total, next_token = search_semantic_scholar_bulk(
        q="glioblastoma",
        n=5,
        token="current-token",
        sort="publicationDate:desc",
        year_min=2020,
        year_max=2025,
        has_abstract=has_abstract,
    )

    expected_params = {
        "query": "glioblastoma",
        "fields": BULK_SEARCH_FIELDS,
        "limit": 5,
        "sort": "publicationDate:desc",
        "token": "current-token",
        "year": "2020-2025",
    }

    assert len(calls) == 1
    assert calls[0] == (BULK_SEARCH_URL, expected_params)

    assert [paper.id for paper in papers] == expected_ids
    assert papers[0].abstract == "Study results"
    assert total == 5000
    assert next_token == "next-token"

    if not has_abstract:
        assert all(
            paper.abstract is None for paper in papers[1:]
        )

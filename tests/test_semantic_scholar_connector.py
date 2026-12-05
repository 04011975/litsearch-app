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

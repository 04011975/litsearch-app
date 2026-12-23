import pytest

from app.connectors.europe_pmc import _map_result_json_to_paper

def test_map_result_normalizes_escaped_subscript_markup_in_abstract():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
        "abstractText": r"Measured T\<sub>1\</sub> values in the study.",
    }

    paper = _map_result_json_to_paper(item)

    assert paper.abstract == "Measured T1 values in the study."


def test_map_result_normalizes_plain_subscript_markup_in_abstract():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
        "abstractText": "Measured T<sub>1</sub> values in the study.",
    }

    paper = _map_result_json_to_paper(item)

    assert paper.abstract == "Measured T1 values in the study."


def test_map_result_normalizes_superscript_markup_in_abstract():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
        "abstractText": r"CO\<sup>2\</sup> concentration increased.",
    }

    paper = _map_result_json_to_paper(item)

    assert paper.abstract == "CO2 concentration increased."


def test_map_result_preserves_plain_abstract_text():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
        "abstractText": "Plain abstract text without markup.",
    }

    paper = _map_result_json_to_paper(item)

    assert paper.abstract == "Plain abstract text without markup."


def test_build_epmc_query_supports_mesh_and_mode():
    from app.connectors.europe_pmc import _build_epmc_query

    query = _build_epmc_query(
        "cancer",
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    assert query == '(cancer) AND (MESH:"Humans" AND MESH:"Adolescent")'


def test_build_epmc_query_title_only():
    from app.connectors.europe_pmc import _build_epmc_query

    query = _build_epmc_query(
        "Machine Learning in Cancer",
        title_only=True,
    )

    assert query == '(TITLE:"Machine Learning in Cancer")'


def test_build_epmc_query_title_only_with_filters():
    from app.connectors.europe_pmc import _build_epmc_query

    query = _build_epmc_query(
        "Machine Learning in Cancer",
        title_only=True,
        year_min=2020,
        year_max=2025,
        has_abstract=1,
    )

    assert query == (
        '(TITLE:"Machine Learning in Cancer") '
        'AND PUB_YEAR:[2020 TO 2025] '
        'AND HAS_ABSTRACT:Y'
    )


def test_europe_pmc_search_accepts_mesh_mode():
    import inspect

    from app.connectors.europe_pmc import europe_pmc_search

    signature = inspect.signature(europe_pmc_search)

    assert "mesh_mode" in signature.parameters
    assert signature.parameters["mesh_mode"].default == "or"


def test_epmc_cursor_job_query_supports_mesh_and_mode():
    from app.jobs.epmc_tasks import _build_epmc_query

    query = _build_epmc_query(
        "cancer",
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    assert query == '(cancer) AND (MESH:"Humans" AND MESH:"Adolescent")'


def test_epmc_cursor_call_accepts_mesh_mode():
    import inspect

    from app.jobs.epmc_tasks import _call_epmc

    signature = inspect.signature(_call_epmc)

    assert "mesh_mode" in signature.parameters
    assert signature.parameters["mesh_mode"].default == "or"


def test_build_epmc_cursors_accepts_mesh_mode():
    import inspect

    from app.jobs.epmc_tasks import build_epmc_cursors

    signature = inspect.signature(build_epmc_cursors)

    assert "mesh_mode" in signature.parameters
    assert signature.parameters["mesh_mode"].default == "or"


def test_epmc_lock_key_distinguishes_mesh_mode():
    from app.jobs.epmc_tasks import _epmc_lock_key

    or_key = _epmc_lock_key(
        "cancer",
        n=10,
        sort="relevance",
        mesh="Humans|Adolescent",
        mesh_mode="or",
    )
    and_key = _epmc_lock_key(
        "cancer",
        n=10,
        sort="relevance",
        mesh="Humans|Adolescent",
        mesh_mode="and",
    )

    assert or_key != and_key


def test_build_epmc_cursors_forwards_mesh_mode_to_keys(monkeypatch):
    import asyncio

    import app.jobs.epmc_tasks as epmc_tasks

    captured = {}

    def fake_build_key(q, **kwargs):
        captured["build"] = kwargs
        return "epmc:build:test"

    def fake_cache_key(q, **kwargs):
        captured["cache"] = kwargs
        return "epmc:cursor:test"

    def fake_lock_key(q, **kwargs):
        captured["lock"] = kwargs
        return "epmc:lock:test"

    class FakeRedis:
        async def set(self, *args, **kwargs):
            return False

        async def hset(self, *args, **kwargs):
            return None

        async def expire(self, *args, **kwargs):
            return None

    monkeypatch.setattr(epmc_tasks, "epmc_build_key", fake_build_key)
    monkeypatch.setattr(epmc_tasks, "epmc_cache_key", fake_cache_key)
    monkeypatch.setattr(epmc_tasks, "_epmc_lock_key", fake_lock_key)

    asyncio.run(
        epmc_tasks.build_epmc_cursors(
            {"redis": FakeRedis()},
            q="cancer",
            n=10,
            sort="relevance",
            target_chunk=2,
            mesh="Humans|Adolescent",
            mesh_mode="and",
        )
    )

    assert captured["build"]["mesh_mode"] == "and"
    assert captured["cache"]["mesh_mode"] == "and"
    assert captured["lock"]["mesh_mode"] == "and"


def test_epmc_cursor_call_returns_search_result(monkeypatch):
    import asyncio

    from app.jobs.epmc_tasks import _call_epmc

    expected = (["paper"], 1, "next-cursor")
    captured = {}

    def fake_europe_pmc_search(query, **kwargs):
        captured["query"] = query
        captured.update(kwargs)
        return expected

    monkeypatch.setattr(
        "app.jobs.epmc_tasks.europe_pmc_search",
        fake_europe_pmc_search,
    )

    result = asyncio.run(
        _call_epmc(
            "cancer",
            n=10,
            cursor="*",
            sort="relevance",
            mesh="Humans|Adolescent",
            mesh_mode="and",
        )
    )

    assert result == expected
    assert captured["query"] == (
        '(cancer) AND (MESH:"Humans" AND MESH:"Adolescent")'
    )
    assert captured["n"] == 10
    assert captured["cursor"] == "*"
    assert captured["sort"] == "relevance"


def test_build_epmc_query_combines_literature_search_filters():
    from app.connectors.europe_pmc import _build_epmc_query

    query = _build_epmc_query(
        "cancer",
        year_min=2020,
        year_max=2025,
        has_abstract=1,
        mesh="Humans|Adolescent",
        mesh_mode="or",
    )

    assert query == (
        '(cancer) AND '
        'PUB_YEAR:[2020 TO 2025] AND '
        'HAS_ABSTRACT:Y AND '
        '(MESH:"Humans" OR MESH:"Adolescent")'
    )


def test_europe_pmc_fetch_detail_retries_after_read_timeout(monkeypatch):
    from unittest.mock import Mock

    import requests

    import app.connectors.europe_pmc as europe_pmc

    response = Mock()
    response.content = b"response"
    response.json.return_value = {
        "resultList": {
            "result": [
                {
                    "id": "12345678",
                    "source": "MED",
                    "pmid": "12345678",
                    "title": "Europe PMC retry test",
                    "pubYear": "2025",
                }
            ]
        }
    }

    mock_get = Mock(
        side_effect=[
            requests.exceptions.ReadTimeout(
                "Temporary Europe PMC timeout"
            ),
            response,
        ]
    )
    mock_sleep = Mock()

    monkeypatch.setattr(
        europe_pmc.requests,
        "get",
        mock_get,
    )
    monkeypatch.setattr(
        europe_pmc.time,
        "sleep",
        mock_sleep,
    )

    paper = europe_pmc.europe_pmc_fetch_detail("12345678")

    assert paper is not None
    assert paper.id == "12345678"
    assert paper.title == "Europe PMC retry test"
    assert mock_get.call_count == 2
    mock_sleep.assert_called_once_with(0.5)


def test_europe_pmc_fetch_detail_retries_temporary_http_errors(
    monkeypatch,
):
    from unittest.mock import Mock

    import requests

    import app.connectors.europe_pmc as europe_pmc

    for status_code in (429, 500, 502, 503, 504):
        error_response = Mock()
        error_response.status_code = status_code
        error_response.raise_for_status.side_effect = (
            requests.exceptions.HTTPError(
                f"Temporary HTTP error {status_code}",
                response=error_response,
            )
        )

        success_response = Mock()
        success_response.content = b"response"
        success_response.json.return_value = {
            "resultList": {
                "result": [
                    {
                        "id": "12345678",
                        "source": "MED",
                        "pmid": "12345678",
                        "title": "Europe PMC HTTP retry test",
                        "pubYear": "2025",
                    }
                ]
            }
        }

        mock_get = Mock(
            side_effect=[
                error_response,
                success_response,
            ]
        )
        mock_sleep = Mock()

        monkeypatch.setattr(
            europe_pmc.requests,
            "get",
            mock_get,
        )
        monkeypatch.setattr(
            europe_pmc.time,
            "sleep",
            mock_sleep,
        )

        paper = europe_pmc.europe_pmc_fetch_detail(
            "12345678"
        )

        assert paper is not None, status_code
        assert paper.id == "12345678"
        assert paper.title == "Europe PMC HTTP retry test"
        assert mock_get.call_count == 2
        mock_sleep.assert_called_once_with(0.75)


def test_europe_pmc_fetch_detail_stops_after_retry(monkeypatch):
    from unittest.mock import Mock

    import pytest
    import requests

    import app.connectors.europe_pmc as europe_pmc

    for raise_on_error in (False, True):
        first_error = requests.exceptions.ReadTimeout(
            "First Europe PMC timeout"
        )
        final_error = requests.exceptions.ReadTimeout(
            "Final Europe PMC timeout"
        )

        mock_get = Mock(
            side_effect=[first_error, final_error]
        )
        mock_sleep = Mock()

        monkeypatch.setattr(
            europe_pmc.requests,
            "get",
            mock_get,
        )
        monkeypatch.setattr(
            europe_pmc.time,
            "sleep",
            mock_sleep,
        )

        if raise_on_error:
            with pytest.raises(
                requests.exceptions.ReadTimeout,
                match="Final Europe PMC timeout",
            ) as exc_info:
                europe_pmc.europe_pmc_fetch_detail(
                    "12345678",
                    raise_on_error=True,
                )

            assert exc_info.value is final_error
        else:
            result = europe_pmc.europe_pmc_fetch_detail(
                "12345678"
            )

            assert result is None

        assert mock_get.call_count == 2
        mock_sleep.assert_called_once_with(0.5)


def test_europe_pmc_fetch_detail_does_not_retry_permanent_http_errors(
    monkeypatch,
):
    from unittest.mock import Mock

    import pytest
    import requests

    import app.connectors.europe_pmc as europe_pmc

    for status_code in (400, 401, 403, 404):
        for raise_on_error in (False, True):
            error_response = Mock()
            error_response.status_code = status_code

            error = requests.exceptions.HTTPError(
                f"HTTP error {status_code}",
                response=error_response,
            )

            error_response.raise_for_status.side_effect = error

            mock_get = Mock(return_value=error_response)
            mock_sleep = Mock()

            monkeypatch.setattr(
                europe_pmc.requests,
                "get",
                mock_get,
            )
            monkeypatch.setattr(
                europe_pmc.time,
                "sleep",
                mock_sleep,
            )

            if raise_on_error:
                with pytest.raises(
                    requests.exceptions.HTTPError
                ) as exc_info:
                    europe_pmc.europe_pmc_fetch_detail(
                        "12345678",
                        raise_on_error=True,
                    )

                assert exc_info.value is error
            else:
                result = europe_pmc.europe_pmc_fetch_detail(
                    "12345678"
                )

                assert result is None

            assert mock_get.call_count == 1
            mock_sleep.assert_not_called()


def test_europe_pmc_fetch_detail_does_not_retry_missing_publication(
    monkeypatch,
):
    from unittest.mock import Mock

    import app.connectors.europe_pmc as europe_pmc

    for raise_on_error in (False, True):
        response = Mock()
        response.status_code = 200
        response.content = b"response"
        response.json.return_value = {
            "hitCount": 0,
            "resultList": {
                "result": []
            },
        }

        mock_get = Mock(return_value=response)
        mock_sleep = Mock()

        monkeypatch.setattr(
            europe_pmc.requests,
            "get",
            mock_get,
        )
        monkeypatch.setattr(
            europe_pmc.time,
            "sleep",
            mock_sleep,
        )

        result = europe_pmc.europe_pmc_fetch_detail(
            "12345678",
            raise_on_error=raise_on_error,
        )

        assert result is None
        assert mock_get.call_count == 1
        mock_sleep.assert_not_called()

def test_map_result_extracts_nested_journal_title():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
        "journalInfo": {
            "journal": {
                "title": "Journal of Thoracic Oncology",
            }
        },
    }

    paper = _map_result_json_to_paper(item)

    assert paper.journal == "Journal of Thoracic Oncology"


def test_map_result_preserves_top_level_journal_title():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
        "journalTitle": "Test Journal",
    }

    paper = _map_result_json_to_paper(item)

    assert paper.journal == "Test Journal"


def test_map_result_prioritizes_nested_journal_title():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
        "journalTitle": "Abbreviated Journal",
        "journalInfo": {
            "journal": {
                "title": "Full Journal Title",
            }
        },
    }

    paper = _map_result_json_to_paper(item)

    assert paper.journal == "Full Journal Title"


def test_map_result_handles_missing_journal_metadata():
    item = {
        "pmid": "12345678",
        "title": "Test paper",
    }

    paper = _map_result_json_to_paper(item)

    assert paper.journal == ""


def test_map_result_handles_null_journal_metadata():
    for journal_info in (
        None,
        {"journal": None},
        {"journal": {"title": None}},
    ):
        item = {
            "pmid": "12345678",
            "title": "Test paper",
            "journalTitle": None,
            "journalInfo": journal_info,
        }

        paper = _map_result_json_to_paper(item)

        assert paper.journal == ""

        item["journalTitle"] = "Fallback Journal"

        paper = _map_result_json_to_paper(item)

        assert paper.journal == "Fallback Journal"


@pytest.mark.parametrize(
    "requested_size, expected_size",
    [
        (0, 1),
        (10, 10),
        (100, 100),
        (150, 150),
        (200, 200),
        (500, 200),
        (1000, 200),
    ],
)
def test_europe_pmc_search_respects_batch_size(
    monkeypatch,
    requested_size,
    expected_size,
):
    from unittest.mock import Mock

    import app.connectors.europe_pmc as europe_pmc

    response = Mock()
    response.status_code = 200
    response.content = b"response"
    response.json.return_value = {
        "hitCount": 0,
        "resultList": {
            "result": [],
        },
    }

    mock_get = Mock(return_value=response)

    monkeypatch.setattr(
        europe_pmc._session,
        "get",
        mock_get,
    )

    europe_pmc.europe_pmc_search(
        "cancer",
        n=requested_size,
        cursor="*",
        sort="relevance",
    )

    mock_get.assert_called_once()

    params = mock_get.call_args.kwargs["params"]

    assert int(params["pageSize"]) == expected_size
    assert params["resultType"] == "core"
    assert params["cursorMark"] == "*"

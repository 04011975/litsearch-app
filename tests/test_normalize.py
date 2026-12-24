import pytest

from app.core.normalize import normalize_paper, normalize_year
from app.models.paper import Paper


def test_normalize_paper_preserves_original_abstract():
    paper = Paper(
        id="test-1",
        source="openalex",
        title="Diabetes and Cancer",
        authors=["Test Author"],
        year=2010,
        abstract="Diabetes treatments.This consensus statement",
        doi="10.2337/dc10-0666",
    )

    result = normalize_paper(paper)

    assert result.abstract == "Diabetes treatments.This consensus statement"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1403, 1403),
        (1678, 1678),
        (1776, 1776),
        (1802, 1802),
        (1874, 1874),
        (1900, 1900),
        (2010, 2010),
        (2026, 2026),
        (2027, 2027),
        ("1678", 1678),
        ("1776-01-01", 1776),
        ("1403-12-30", 1403),
        ("2026-12-24", 2026),
        (None, None),
        ("", None),
        ("   ", None),
        ("unknown", None),
        (0, None),
    ],
)
def test_normalize_year(value, expected):
    assert normalize_year(value) == expected


@pytest.mark.parametrize(
    "year",
    [1403, 1678, 1776],
)
def test_normalize_paper_preserves_historical_year(year):
    paper = Paper(
        id=f"historical-{year}",
        source="openalex",
        title="Historical publication",
        authors=["Test Author"],
        year=year,
    )

    result = normalize_paper(paper)

    assert result.year == year


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1, 1),
        (999, 999),
        (1000, 1000),
        (1799, 1799),
        (1800, 1800),
        (2199, 2199),
        (2200, 2200),
        (9999, 9999),
        (10000, None),
        (-1, None),
        (True, None),
        (False, None),
        ("0000", None),
        ("0001", 1),
        ("0999", 999),
        ("9999", 9999),
        ("10000", None),
        (" 1678 ", 1678),
        ("Published in 1776", 1776),
        ("No publication date", None),
    ],
)
def test_normalize_year_boundaries(value, expected):
    assert normalize_year(value) == expected

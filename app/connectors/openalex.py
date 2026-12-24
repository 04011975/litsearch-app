from __future__ import annotations

import html
import re

import logging
import os
from typing import Tuple, List, Optional

import requests

import time

from app.models.paper import Paper

logger = logging.getLogger("litsearch.connector.openalex")

BASE_URL = "https://api.openalex.org"
SEARCH_ENDPOINT = "/works"
PER_PAGE_MAX = 200

TOOL_NAME = os.getenv("TOOL_NAME", "LitSearch")
CONTACT_EMAIL = (os.getenv("CONTACT_EMAIL") or "").strip()

class OpenAlexTemporaryError(Exception):
    """Temporary OpenAlex API failure, such as rate limiting or timeout."""

    pass


def _user_agent() -> str:
    if CONTACT_EMAIL:
        return f"{TOOL_NAME}/0.1 (mailto:{CONTACT_EMAIL})"
    return f"{TOOL_NAME}/0.1"


def _openalex_short_id(raw_id: str) -> str:
    s = (raw_id or "").strip()
    if not s:
        return ""
    # accepteert zowel volledige URL als W-id
    # https://openalex.org/W123 -> W123
    return s.split("/")[-1]


def _map_sort(sort: str) -> Optional[str]:
    s = (sort or "").strip().lower()

    if s in {"", "default", "relevance", "relevance_score"}:
        return "relevance_score:desc"

    if s in {
        "date_desc",
        "year",
        "newest",
        "latest",
        "recent",
        "date",
        "publication_date",
        "publication_year",
    }:
        return "publication_date:desc"

    if s in {"date_asc", "oldest", "oldest first"}:
        return "publication_date:asc"

    if s in {"cited_by_count", "citations", "most_cited"}:
        return "cited_by_count:desc"

    return sort


def _normalize_doi(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = raw.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if s.startswith(prefix):
            s = s[len(prefix) :].strip()
    return s or None


def _extract_authors(work: dict) -> List[str]:
    authorships = work.get("authorships") or []
    out: List[str] = []
    for a in authorships:
        author = (a or {}).get("author") or {}
        name = author.get("display_name")
        if name:
            out.append(html.unescape(name))
    return out


def _extract_pmcid(work: dict) -> Optional[str]:
    ids = work.get("ids")

    if not isinstance(ids, dict):
        return None

    value = ids.get("pmcid")

    if not isinstance(value, str):
        return None

    value = value.strip()

    match = re.fullmatch(
        r"PMC([1-9][0-9]*)",
        value,
        flags=re.IGNORECASE,
    )

    if match:
        return f"PMC{match.group(1)}"

    match = re.fullmatch(
        r"https://(?:www\.)?ncbi\.nlm\.nih\.gov/"
        r"pmc/articles/(?:PMC)?([1-9][0-9]*)/?",
        value,
        flags=re.IGNORECASE,
    )

    if match:
        return f"PMC{match.group(1)}"

    match = re.fullmatch(
        r"https://pmc\.ncbi\.nlm\.nih\.gov/"
        r"articles/PMC([1-9][0-9]*)/?",
        value,
        flags=re.IGNORECASE,
    )

    if match:
        return f"PMC{match.group(1)}"

    return None


def _landing_url(work: dict) -> Optional[str]:
    primary_location = work.get("primary_location") or {}
    url = primary_location.get("landing_page_url")
    if url:
        return url
    return work.get("id")


def _openalex_abstract_from_inverted_index(inv: dict) -> str:
    if not isinstance(inv, dict):
        return ""
    pos_to_word: dict[int, str] = {}
    for word, positions in inv.items():
        if not isinstance(word, str):
            continue
        if not isinstance(positions, list):
            continue
        for p in positions:
            if isinstance(p, int):
                pos_to_word[p] = word
    if not pos_to_word:
        return ""
    return " ".join(word for _, word in sorted(pos_to_word.items()))


def _journal_name(work: dict) -> str:
    # Primary location source name (preferred)
    j = ((work.get("primary_location") or {}).get("source") or {}).get(
        "display_name"
    ) or ""
    if j:
        return j
    # Fallback for older payload variants
    return ((work.get("host_venue") or {}).get("display_name") or "").strip()


def _build_filter(
    year_min: Optional[int],
    year_max: Optional[int],
    has_abstract: bool = False,
) -> Optional[str]:
    parts: list[str] = []
    if year_min is not None:
        parts.append(f"from_publication_date:{int(year_min)}-01-01")
    if year_max is not None:
        parts.append(f"to_publication_date:{int(year_max)}-12-31")
    if has_abstract:
        parts.append("has_abstract:true")
    return ",".join(parts) if parts else None


def _openalex_work_to_paper(work: dict) -> Paper:
    """Convert an OpenAlex work response to the LitSearch Paper model."""
    openalex_id = _openalex_short_id(work.get("id") or "")

    year_raw = work.get("publication_year")
    try:
        year = int(year_raw) if year_raw is not None else None
    except (TypeError, ValueError):
        year = None

    abstract = (work.get("abstract") or "").strip()
    if not abstract:
        abstract = _openalex_abstract_from_inverted_index(
            work.get("abstract_inverted_index") or {}
        )

    concepts = [
        str(concept.get("display_name")).strip()
        for concept in (work.get("concepts") or [])
        if concept.get("display_name")
    ]

    return Paper(
        id=openalex_id,
        source="openalex",
        title=(work.get("title") or work.get("display_name") or "").strip(),
        authors=_extract_authors(work),
        journal=_journal_name(work),
        year=year,
        abstract=abstract or None,
        doi=_normalize_doi(work.get("doi")),
        url=_landing_url(work),
        mesh_terms=[],
        concepts=concepts,
        pmcid=_extract_pmcid(work),
        has_full_text=False,
    )


def openalex_search(
    q: str,
    page: int = 1,
    n: int = 10,
    *,
    sort: str = "relevance",
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
    has_abstract: bool = False,
    title_only: bool = False,
) -> Tuple[List[Paper], int]:
    q = (q or "").strip()
    page = max(1, int(page))
    n = min(max(1, int(n)), PER_PAGE_MAX)

    if not q:
        return [], 0

    params = {
        "search": q,
        "page": page,
        "per-page": n,
    }

    sort_param = _map_sort(sort)
    if sort_param:
        params["sort"] = sort_param

    filt = _build_filter(
        year_min,
        year_max,
        has_abstract=has_abstract,
    )

    if title_only:
        title_filter = f"title.search:{q}"
        filt = f"{filt},{title_filter}" if filt else title_filter
        params.pop("search", None)

    if filt:
        params["filter"] = filt

    if CONTACT_EMAIL:
        params["mailto"] = CONTACT_EMAIL

    logger.info(
        "openalex_search q=%r page=%s n=%s sort=%r filter=%r",
        q,
        page,
        n,
        params.get("sort"),
        params.get("filter"),
    )

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            r = requests.get(
                f"{BASE_URL}{SEARCH_ENDPOINT}",
                params=params,
                timeout=(10, 90),
                headers={"User-Agent": _user_agent()},
            )
        except requests.RequestException as e:
            logger.exception("openalex_search request failed: %s", e)
            return [], 0

        if r.status_code != 429:
            break

        logger.warning(
            "openalex_search rate limited (429) attempt=%s/%s url=%s",
            attempt,
            max_attempts,
            getattr(r, "url", ""),
        )

        if attempt == max_attempts:
            raise OpenAlexTemporaryError(
                "OpenAlex rate limit exceeded (HTTP 429) after retries"
            )

        retry_after = (getattr(r, "headers", {}) or {}).get("Retry-After")
        try:
            delay = float(retry_after) if retry_after else float(attempt)
        except (TypeError, ValueError):
            delay = float(attempt)

        time.sleep(delay)

    try:
        r.raise_for_status()
        data = r.json() or {}
    except Exception as e:
        logger.exception("openalex_search invalid response: %s", e)
        return [], 0

    works = data.get("results") or []
    meta = data.get("meta") or {}
    total = int(meta.get("count") or 0)

    papers: List[Paper] = []

    for w in works:
        papers.append(_openalex_work_to_paper(w))

    return papers, total

def openalex_fetch_detail(work_id: str) -> Paper | None:
    wid = (work_id or "").strip()
    if not wid:
        return None

    wid_short = _openalex_short_id(wid)
    if not wid_short:
        return None

    params = {"mailto": CONTACT_EMAIL} if CONTACT_EMAIL else None

    try:
        r = requests.get(
            f"{BASE_URL}{SEARCH_ENDPOINT}/{wid_short}",
            params=params,
            timeout=(10, 90),
            headers={"User-Agent": _user_agent()},
        )
        if r.status_code == 404:
            return None
        if r.status_code == 429:
            logger.warning(
                "openalex_fetch_detail rate limited (429) wid=%s url=%s",
                wid_short,
                getattr(r, "url", ""),
            )
            return None
        r.raise_for_status()
        w = r.json() or {}
    except Exception:
        logger.exception("openalex_fetch_detail failed work_id=%r", work_id)
        return None


    return _openalex_work_to_paper({**w, "id": w.get("id") or wid})

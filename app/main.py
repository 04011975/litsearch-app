# app/main.py
from __future__ import annotations

import csv
import hashlib
import io

from app.identifiers import doi_matches, normalize_doi
from app.doi_lookup import lookup_doi, lookup_pmid, lookup_pmcid
from app.title_search import search_titles

import math
import os
import re
import secrets
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterable, List, Optional, Tuple
from urllib.parse import urlencode, quote

from openpyxl import Workbook

import anyio
import redis as redis_sync  # sync redis-py client for Europe PMC cursor hash cache
from arq.connections import ArqRedis, RedisSettings, create_pool
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.templating import Jinja2Templates

from app.connectors.europe_pmc import (
    europe_pmc_fetch_detail,
    europe_pmc_search,
    EuropePmcTemporaryError,
)

from app.connectors.openalex import (
    OpenAlexTemporaryError,
    openalex_fetch_detail,
    openalex_search,
)

from app.connectors.crossref import (
    CrossrefSearchError,
    crossref_fetch_detail,
    crossref_search,
)

from app.connectors.doaj import doaj_fetch_detail, doaj_search
from app.connectors.pubmed import (
    build_pubmed_term,
    pubmed_fetch_details,
    pubmed_search_page,
)

from app.connectors.semantic_scholar import (
    SemanticScholarError,
    fetch_semantic_scholar_detail,
    search_semantic_scholar,
    search_semantic_scholar_bulk,
)

from app.jobs.epmc_tasks import epmc_build_key, epmc_cache_key
from app.models.paper import Paper
from app.redis_client import make_redis
from app.services.redis_policy import (
    cache_get_json,
    cache_set_json,
    make_cache_key,
    rate_limit_sliding_window,
)
from app.specializations import get_source_info

from app.core.deduplication import deduplicate_papers

from app.routes.paper_routes import router as paper_router

from app.services.paper_service import build_paper_detail_dict

from app.services.export_service import (
    build_export_request_params,
    validate_export_request_params,
)

from app.services.pubmed_snapshot import (
    pubmed_snapshot_signature,
    store_pubmed_snapshot,
    load_pubmed_snapshot,
)

from app.services.semantic_scholar_retrieval import (
    collect_semantic_scholar_relevance,
)

from datetime import datetime

from app.all_sources import (
    all_year_value,
    all_title_value,
    interleave_by_source,
    build_all_source_results,
    normalize_all_sources_sort,
    all_sources_pubmed_sort,
    all_sources_openalex_sort,
    all_sources_semantic_scholar_sort_mode,
)

from app.connector_capabilities import (
    get_search_mode_capabilities,
    get_search_source_supported_sorts,
    get_required_result_window,
)

from contextlib import asynccontextmanager

from copy import copy

from app.enrichment import enrich_paper
from app.enrichment.providers.pubmed_mesh import PubMedMeshProvider
from app.enrichment.providers.opencitations import OpenCitationsProvider

from app.services.semantic_scholar_pagination import (
    SemanticScholarPaginationError,
    get_chronological_page,
)

# =========================================================
# Small helpers
# =========================================================


def _as_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray, memoryview)):
        return bytes(v).decode("utf-8", errors="ignore").strip()
    return str(v).strip()


def _build_url(path: str, params: dict[str, Any] | None = None) -> str:
    if not params:
        return path
    clean: dict[str, Any] = {}
    for k, v in params.items():
        if v is None:
            continue
        if isinstance(v, str) and v == "":
            continue
        clean[str(k)] = v
    qs = urlencode(clean, doseq=True, quote_via=quote)
    return f"{path}?{qs}" if qs else path


def _tenant_id(request: Request) -> str:
    return (
        request.headers.get("X-Tenant-Id")
        or (request.client.host if request.client else "anon")
        or "anon"
    )


async def _run_sync(fn: Callable, *args, **kwargs):
    return await anyio.to_thread.run_sync(lambda: fn(*args, **kwargs))


def _extract_concept_suggestions(
    papers: Iterable[dict[str, Any]], limit: int = 10
) -> list[dict[str, Any]]:
    counter: Counter[str] = Counter()
    for p in papers:
        concepts = p.get("concepts") or []
        if isinstance(concepts, str):
            concepts = [concepts]
        for c in concepts:
            c2 = str(c).strip()
            if c2:
                counter[c2] += 1
    return [
        {"term": term, "count": count} for term, count in counter.most_common(limit)
    ]


# =========================================================
# Configuration
# =========================================================

load_dotenv()

APP_VERSION = "0.6.0"

DEBUG_ENDPOINTS = os.getenv("DEBUG_ENDPOINTS", "0") == "1"

NCBI_API_KEY = (os.getenv("NCBI_API_KEY") or "").strip() or None
TOOL_NAME = (os.getenv("TOOL_NAME") or "LitSearch").strip()
CONTACT_EMAIL = (os.getenv("CONTACT_EMAIL") or "").strip() or None

PUBMED_MESH_PROVIDER = PubMedMeshProvider()
OPENCITATIONS_PROVIDER = OpenCitationsProvider()

REDIS_URL = (os.getenv("REDIS_URL") or "").strip() or None

EUROPE_PMC_MAX_PAGES = int(os.getenv("EUROPE_PMC_MAX_PAGES", "200"))
EUROPE_PMC_CURSOR_TTL_SECONDS = int(os.getenv("EUROPE_PMC_CURSOR_TTL_SECONDS", "86400"))

# Export config
EXPORT_DIR = os.getenv("EXPORT_DIR", "/app/exports")
EXPORT_HARD_CAP = int(os.getenv("EXPORT_HARD_CAP", "2000"))

# Bulk default + UI/endpoint cap
BULK_EXPORT_DEFAULT = int(os.getenv("BULK_EXPORT_DEFAULT", "500"))
BULK_EXPORT_LIMIT = int(os.getenv("BULK_EXPORT_LIMIT", str(BULK_EXPORT_DEFAULT)))
BULK_EXPORT_LIMIT = max(1, min(BULK_EXPORT_LIMIT, EXPORT_HARD_CAP))

PUBMED_MAX_PAGEABLE_RESULTS = get_required_result_window("pubmed")
OPENALEX_BASIC_PAGING_LIMIT = get_required_result_window("openalex")
OPENALEX_CACHE_TTL_S = 600
CROSSREF_CACHE_TTL_S = 600
OPENALEX_TENANT_RPM = 60
OPENALEX_GLOBAL_RPM = 600
SEMANTIC_SCHOLAR_CACHE_TTL_S = 600

ALLOWED_SOURCES = {
    "pubmed",
    "europe_pmc",
    "openalex",
    "semantic_scholar",
    "crossref",
    "doaj",
    "all",
}
SOURCE_PATTERN = "^(" + "|".join(ALLOWED_SOURCES) + ")$"

if not CONTACT_EMAIL:
    print(
        "⚠️ WARNING: CONTACT_EMAIL is not set. "
        "NCBI strongly recommends providing a contact email for PubMed API usage."
    )


BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# =========================================================
# Logging + App
# =========================================================

import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    stream=sys.stdout,
    format="%(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger("litsearch.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ARQ_REDIS, _redis

    app.state.redis = make_redis()
    _redis = _redis_client()

    if REDIS_URL:
        try:
            ARQ_REDIS = await create_pool(RedisSettings.from_dsn(REDIS_URL))
        except Exception:
            logger.exception("Failed creating ARQ redis pool")
            ARQ_REDIS = None

    try:
        os.makedirs(EXPORT_DIR, exist_ok=True)
    except Exception:
        logger.exception("Failed to create export dir: %s", EXPORT_DIR)

    try:
        yield
    finally:
        try:
            r = getattr(app.state, "redis", None)
            if r is not None:
                await r.aclose()
                try:
                    await r.connection_pool.disconnect(inuse_connections=True)
                except TypeError:
                    await r.connection_pool.disconnect()
        except Exception:
            logger.exception("Failed closing app.state.redis")

        try:
            if ARQ_REDIS is not None:
                await ARQ_REDIS.aclose()
        except Exception:
            logger.exception("Failed closing ARQ_REDIS")
        ARQ_REDIS = None

        try:
            if _redis is not None:
                _redis.close()
        except Exception:
            logger.exception("Failed closing sync redis")
        _redis = None


app = FastAPI(title="LitSearch", version=APP_VERSION, lifespan=lifespan)

# =========================================================
# Source configuration
# =========================================================
SOURCE_SPECIALIZATIONS = {
    "pubmed": {
        "label": "PubMed",
        "role": "Primary biomedical literature database",
        "specialization": "Curated biomedical and life sciences literature with MeSH indexing.",
        "search_mode": "MeSH-supported search with controlled biomedical indexing.",
        "strengths": [
            "MeSH controlled vocabulary",
            "high-quality biomedical indexing",
            "strong clinical coverage",
        ],
        "limitations": [
            "10,000 result pagination cap",
            "limited full-text metadata",
        ],
    },
    "europe_pmc": {
        "label": "Europe PMC",
        "role": "Full-text biomedical literature repository",
        "specialization": "Biomedical literature with strong integration of full-text and preprints.",
        "search_mode": "Keyword-based search with cursor-based pagination and strong full-text coverage.",
        "strengths": [
            "open-access full text",
            "preprint coverage",
            "grant links",
        ],
        "limitations": [
            "cursor-based pagination",
            "metadata variability",
        ],
    },
    "openalex": {
        "label": "OpenAlex",
        "role": "Global scholarly knowledge graph",
        "specialization": "Cross-disciplinary research graph with citation networks.",
        "search_mode": "Keyword-based search with concept-based refinement across disciplines.",
        "strengths": [
            "citation graph",
            "interdisciplinary coverage",
            "concept extraction",
        ],
        "limitations": [
            "abstract coverage varies",
            "basic pagination limits",
        ],
    },
    "crossref": {
        "label": "Crossref",
        "role": "Scholarly metadata and DOI registry",
        "specialization": "Cross-disciplinary scholarly metadata with strong DOI coverage.",
        "search_mode": "Keyword-based metadata search; MeSH filtering is not available for this source.",
        "strengths": [
            "strong DOI coverage",
            "broad publisher metadata",
            "cross-disciplinary coverage",
        ],
        "limitations": [
            "abstract coverage varies",
            "metadata quality depends on publisher deposits",
        ],
    },
    "doaj": {
        "label": "DOAJ",
        "role": "Open-access journal and article index",
        "specialization": (
            "Peer-reviewed open-access journals and article metadata "
            "across disciplines."
        ),
        "search_mode": (
            "Keyword-based article search across DOAJ metadata. "
            "MeSH filtering is not available for this source."
        ),
        "strengths": [
            "open-access focus",
            "CC0 article metadata",
            "broad disciplinary coverage",
        ],
        "limitations": [
            "coverage limited to journals indexed by DOAJ",
            "metadata completeness varies by journal",
        ],
    },
    "semantic_scholar": {
        "label": "Semantic Scholar",
        "role": "AI-enhanced research discovery engine",
        "specialization": "Large scholarly corpus with ML-derived metadata and citation networks.",
        "search_mode": "Keyword-based search only; MeSH filtering is not available for this source.",
        "strengths": [
            "AI-enhanced metadata",
            "strong computer science coverage",
            "citation graph",
        ],
        "limitations": [
            "no MeSH indexing",
            "metadata heterogeneity",
        ],
    },
    "all": {
        "label": "All sources",
        "role": "Multi-source literature retrieval",
        "specialization": (
            "Combined literature search across PubMed, Europe PMC, "
            "OpenAlex, Crossref, DOAJ, and Semantic Scholar."
        ),
        "search_mode": (
            "Federated literature search with combined browser results "
            "and export functionality."
        ),
        "strengths": [
            "broader coverage across six scholarly databases",
            "cross-source deduplication of retrieved records",
            "combined browser results and export workflow",
        ],
        "limitations": [
            "source-specific search capabilities and filters vary",
            "coverage depends on source availability and API limits",
        ],
    },
}


# =========================================================
# Redis (sync cache) + ARQ (async jobs)
# =========================================================

ARQ_REDIS: ArqRedis | None = None
_redis: redis_sync.Redis | None = None  # sync redis for Europe PMC cursor cache


def _redis_client() -> redis_sync.Redis | None:
    if not REDIS_URL:
        return None
    try:
        r = redis_sync.from_url(REDIS_URL, decode_responses=True)
        r.ping()
        return r
    except Exception:
        logger.exception("Sync Redis not available (continuing without cursor cache)")
        return None


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    start = time.time()
    qp = dict(request.query_params)

    try:
        response = await call_next(request)
        ms = int((time.time() - start) * 1000)
        logger.info(
            "HTTP %s %s status=%s ms=%s source=%s q=%r page=%s n=%s sort=%s cursor=%r",
            request.method,
            request.url.path,
            response.status_code,
            ms,
            qp.get("source", ""),
            qp.get("q", ""),
            qp.get("page", ""),
            qp.get("n", ""),
            qp.get("sort", ""),
            qp.get("cursor", ""),
        )
        return response
    except HTTPException:
        raise
    except Exception:
        ms = int((time.time() - start) * 1000)
        logger.exception(
            "HTTP %s %s FAILED ms=%s qp=%r", request.method, request.url.path, ms, qp
        )
        return PlainTextResponse("Internal Server Error (see logs)", status_code=500)


# =========================================================
# Helpers (Europe PMC cursor cache) - CHUNK BASED (FILTER-AWARE)
# =========================================================

EPMC_CHUNK_SIZE = int(
    os.getenv("EUROPE_PMC_BUILD_PAGE_SIZE", "500")
)  # must match epmc_tasks.py
EPMC_PAGE_CAP = int(
    os.getenv("EUROPE_PMC_CONNECTOR_PAGE_CAP", "100")
)  # connector cap (keep in sync)


def _epmc_ui_offset(page: int, n: int) -> int:
    return (max(1, int(page)) - 1) * max(1, int(n))


def _epmc_target_chunk(page: int, n: int) -> int:
    off = _epmc_ui_offset(page, n)
    return (off // EPMC_CHUNK_SIZE) + 1


def _epmc_in_chunk_offset(page: int, n: int) -> int:
    off = _epmc_ui_offset(page, n)
    return off % EPMC_CHUNK_SIZE


# =========================================================
# Generic helpers (no imports here!)
# =========================================================


def _safe_int(s: str | None, default: int | None = None) -> int | None:
    try:
        if s is None:
            return default
        s2 = str(s).strip()
        if s2 == "":
            return default
        return int(s2)
    except Exception:
        return default


def _normalize_mesh(mesh: str) -> str:
    raw = (mesh or "").strip()
    if not raw:
        return ""
    parts = [p.strip() for p in re.split(r"[|,]+", raw) if p.strip()]
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return "|".join(out)


def _mesh_list(mesh: str) -> list[str]:
    m = (mesh or "").strip()
    if not m:
        return []
    return [p.strip() for p in m.split("|") if p.strip()]


def _max_page_for_result_window(
    per_page: int,
    max_result_window: int | None,
) -> int | None:
    if max_result_window is None:
        return None

    return max(1, math.ceil(max_result_window / per_page))


def _pageable_count(
    total_count: int,
    max_result_window: int | None,
) -> int:
    count = max(0, int(total_count or 0))

    if max_result_window is not None:
        count = min(count, max_result_window)

    return count


def _doi_url(doi: str | None) -> str:
    d = (doi or "").strip()
    if not d:
        return ""
    d = d.replace("https://doi.org/", "").replace("http://doi.org/", "")
    return f"https://doi.org/{d}"


def _pubmed_external_url(pmid: str) -> str:
    return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"


def _europe_pmc_external_url(p: Any) -> str:
    if isinstance(p, dict):
        pid = (p.get("id") or p.get("pmid") or "").strip()
        pmcid = (p.get("pmcid") or "").strip()
    else:
        pid = (getattr(p, "id", "") or getattr(p, "pmid", "") or "").strip()
        pmcid = (getattr(p, "pmcid", "") or "").strip()

    if pmcid:
        pmcid2 = pmcid.upper()
        pmcid2 = pmcid2[3:] if pmcid2.startswith("PMC") else pmcid2
        return f"https://europepmc.org/article/PMC/{pmcid2}"

    if pid.isdigit():
        return f"https://europepmc.org/article/MED/{pid}"

    if pid:
        return f"https://europepmc.org/search?query={pid}"

    return "https://europepmc.org/"


# -------------------------
# Sorting (UI -> canonical; per-source mapping)
# -------------------------


def _paper_year_value(p: dict[str, Any] | Paper) -> int:
    if isinstance(p, dict):
        value = p.get("year") or p.get("publication_date")
    else:
        value = getattr(p, "year", None) or getattr(p, "publication_date", None)

    text = str(value or "")

    match = re.search(r"\b(19|20)\d{2}\b", text)
    if not match:
        return 0

    year = int(match.group(0))
    current_year = datetime.utcnow().year + 1

    if year < 1900 or year > current_year:
        return 0

    return year


def _paper_date_sort_key_ui(p: dict[str, Any]) -> tuple[int, str]:
    year = _paper_year_value(p)
    title = str(p.get("title") or "").lower().strip()
    return (year, title)


def _ui_relevance_score(p: dict[str, Any], q: str) -> tuple[int, int, str]:
    title = str(p.get("title") or "").lower()
    journal = str(p.get("journal") or "").lower()

    score = 0
    for term in q.lower().split():
        if term in title:
            score += 10
        if term in journal:
            score += 2

    year = _paper_year_value(p)
    return (score, year, title)


def _sort_papers_for_ui(
    papers: list[dict[str, Any]],
    sort: str,
    q: str = "",
) -> list[dict[str, Any]]:
    ui_sort = normalize_all_sources_sort(sort)

    if ui_sort == "relevance":
        return papers

    if ui_sort == "date_desc":
        return sorted(papers, key=_paper_date_sort_key_ui, reverse=True)

    if ui_sort == "date_asc":
        return sorted(papers, key=_paper_date_sort_key_ui)

    return papers


def _cap_page(page: int, total_pages: int) -> int:
    return max(1, min(int(page), max(1, int(total_pages))))


def _pagination_limits_pubmed(total_count: int, n: int) -> tuple[int, int, bool]:
    n = max(1, int(n))
    total_pages_uncapped = max(1, math.ceil(total_count / n))
    max_pageable_pages = max(1, math.ceil(PUBMED_MAX_PAGEABLE_RESULTS / n))
    total_pages_capped = min(total_pages_uncapped, max_pageable_pages)
    return (
        total_pages_uncapped,
        total_pages_capped,
        (total_pages_uncapped != total_pages_capped),
    )


def _pubmed_cap_warning(total_count: int) -> str:
    return (
        f"Your search returned {total_count:,} records. "
        "Due to PubMed ESearch limitations, only the first 10,000 results can be paginated via the API. "
        "Please refine your query (e.g., add terms, restrict years, apply MeSH, or enable “Abstract only”)."
    )


def _paper_to_dict(p: Paper, *, source: str) -> dict[str, Any]:
    pid = (getattr(p, "id", "") or "").strip() or (getattr(p, "pmid", "") or "").strip()

    doi = getattr(p, "doi", None)
    pmcid = (getattr(p, "pmcid", "") or "").strip()
    url = (getattr(p, "url", "") or "").strip()

    authors = getattr(p, "authors", []) or []
    if isinstance(authors, str):
        authors_list = [a.strip() for a in authors.split(",") if a.strip()]
    else:
        authors_list = [str(a).strip() for a in authors if str(a).strip()]
    authors_str = ", ".join(authors_list)

    year_val = getattr(p, "year", None)
    year_str = str(year_val) if year_val is not None else ""

    if source == "pubmed" and pid.isdigit():
        external_url = _pubmed_external_url(pid)
    elif source == "europe_pmc":
        external_url = _europe_pmc_external_url(p)
    else:
        external_url = url

    d: dict[str, Any] = {
        "source": source,
        "id": pid,
        "pmid": pid,
        "title": getattr(p, "title", "") or "",
        "authors": authors_str,
        "journal": getattr(p, "journal", "") or "",
        "year": year_str,
        "publication_date": getattr(p, "publication_date", None) or "",
        "abstract": getattr(p, "abstract", "") or "",
        "doi": doi or "",
        "citation_count": getattr(p, "citation_count", None),
        "reference_count": getattr(p, "reference_count", None),
        "mesh_terms": getattr(p, "mesh_terms", []) or [],
        "concepts": getattr(p, "concepts", []) or [],
        "pmcid": pmcid,
        "url": url,
        "publisher_url": _doi_url(doi),
        "detail_url": f"/paper/{source}/{pid}",
        "external_url": external_url,
    }

    if pmcid and pmcid.upper().startswith("PMC"):
        d["has_full_text"] = True
        d["full_text_label"] = "Full text (PMCID)"
        d["full_text_url"] = _europe_pmc_external_url(p)

    return d


def _papers_to_csv(papers: List[Paper]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["ID", "Title", "Authors", "Journal", "Year", "DOI", "PMCID", "URL"]
    )
    for p in papers:
        authors = getattr(p, "authors", []) or []
        if isinstance(authors, list):
            authors_str = "; ".join([str(a).strip() for a in authors if str(a).strip()])
        else:
            authors_str = str(authors)
        writer.writerow(
            [
                getattr(p, "id", "") or "",
                getattr(p, "title", "") or "",
                authors_str,
                getattr(p, "journal", "") or "",
                str(getattr(p, "year", "") or ""),
                getattr(p, "doi", "") or "",
                getattr(p, "pmcid", "") or "",
                getattr(p, "url", "") or "",
            ]
        )
    return buf.getvalue()


def _papers_to_xlsx_bytes(papers: List[Paper]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Results"

    headers = ["ID", "Title", "Authors", "Journal", "Year", "DOI", "PMCID", "URL"]
    ws.append(headers)

    for p in papers:
        authors = getattr(p, "authors", []) or []
        if isinstance(authors, list):
            authors_str = "; ".join(str(a).strip() for a in authors if str(a).strip())
        else:
            authors_str = str(authors)

        ws.append(
            [
                getattr(p, "id", "") or "",
                getattr(p, "title", "") or "",
                authors_str,
                getattr(p, "journal", "") or "",
                getattr(p, "year", "") or "",
                getattr(p, "doi", "") or "",
                getattr(p, "pmcid", "") or "",
                getattr(p, "url", "") or "",
            ]
        )

    # eenvoudige breedtes
    widths = {
        "A": 18,
        "B": 60,
        "C": 40,
        "D": 28,
        "E": 10,
        "F": 24,
        "G": 18,
        "H": 50,
    }
    for col, width in widths.items():
        ws.column_dimensions[col].width = width

    # header vet
    for cell in ws[1]:
        font = copy(cell.font)
        font.bold = True
        cell.font = font

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _extract_mesh_suggestions(
    papers: Iterable[dict[str, Any]], limit: int = 10
) -> list[dict[str, Any]]:
    counter: Counter[str] = Counter()
    for p in papers:
        terms = p.get("mesh_terms") or []
        if isinstance(terms, str):
            terms = [terms]
        for t in terms:
            t2 = str(t).strip()
            if t2:
                counter[t2] += 1
    return [
        {"term": term, "count": count} for term, count in counter.most_common(limit)
    ]


async def _europe_pmc_search_compat_async(
    q: str,
    *,
    n: int,
    cursor: Optional[str],
    sort: str,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
    mesh: str = "",
    mesh_mode: str = "or",
) -> Tuple[List[Paper], int, Optional[str]]:
    return await _run_sync(
        europe_pmc_search,
        q=q,
        n=n,
        cursor=cursor,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        mesh=mesh,
        mesh_mode=mesh_mode,
    )


# =========================================================
# Europe PMC FILTER-AWARE cache keys
# =========================================================


def _epmc_key_filters(
    *,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
    mesh: str = "",
) -> dict[str, str]:
    ymn = "" if year_min is None else str(int(year_min))
    ymx = "" if year_max is None else str(int(year_max))
    ha = "1" if int(has_abstract or 0) else "0"
    m = _normalize_mesh(mesh or "")
    return {"year_min": ymn, "year_max": ymx, "has_abstract": ha, "mesh": m}


def _epmc_cache_key_filtered(
    q: str,
    *,
    n: int,
    sort: str,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
    mesh: str = "",
    mesh_mode: str = "or",
) -> str:
    return epmc_cache_key(
        q,
        n=n,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        mesh=mesh,
        mesh_mode=mesh_mode,
    )


def _epmc_build_key_filtered(
    q: str,
    *,
    n: int,
    sort: str,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
    mesh: str = "",
    mesh_mode: str = "or",
) -> str:
    return epmc_build_key(
        q,
        n=n,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        mesh=mesh,
        mesh_mode=mesh_mode,
    )


def _epmc_get_cursor_for_chunk(
    q: str,
    *,
    n: int,
    sort: str,
    chunk: int,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
    mesh: str = "",
    mesh_mode: str = "or",
) -> Optional[str]:
    if not _redis:
        return None
    try:
        key = _epmc_cache_key_filtered(
            q,
            n=n,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
            mesh_mode=mesh_mode,
        )
        return _redis.hget(key, str(int(chunk)))
    except Exception:
        return None


def _epmc_set_cursor_for_chunk(
    q: str,
    *,
    n: int,
    sort: str,
    chunk: int,
    cursor: str,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
    mesh: str = "",
    mesh_mode: str = "or",
) -> None:
    if not _redis:
        return
    try:
        key = _epmc_cache_key_filtered(
            q,
            n=n,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
            mesh_mode=mesh_mode,
        )
        pipe = _redis.pipeline()
        pipe.hset(key, str(int(chunk)), cursor)
        pipe.hsetnx(key, "chunk_size", str(int(EPMC_CHUNK_SIZE)))
        pipe.expire(key, EUROPE_PMC_CURSOR_TTL_SECONDS)
        pipe.execute()
    except Exception:
        return


# =========================================================
# Semantic Scholar bulk token cache
# =========================================================


def _ss_cache_key(
    q: str,
    *,
    n: int,
    sort: str,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
) -> str:
    payload = "\x1f".join(
        [
            (q or "").strip(),
            str(int(n)),
            (sort or "").strip(),
            "" if year_min is None else str(int(year_min)),
            "" if year_max is None else str(int(year_max)),
            "1" if int(has_abstract or 0) else "0",
        ]
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"semantic_scholar:tokens:{digest}"


def _ss_get_token_for_page(
    q: str,
    *,
    n: int,
    sort: str,
    page: int,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
) -> Optional[str]:
    if not _redis:
        return None

    try:
        key = _ss_cache_key(
            q,
            n=n,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
        )
        return _redis.hget(key, str(int(page)))
    except Exception:
        return None


def _ss_set_token_for_page(
    q: str,
    *,
    n: int,
    sort: str,
    page: int,
    token: str,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
) -> None:
    if not _redis or not token:
        return

    try:
        key = _ss_cache_key(
            q,
            n=n,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
        )
        pipe = _redis.pipeline()
        pipe.hset(key, str(int(page)), token)
        pipe.expire(key, SEMANTIC_SCHOLAR_CACHE_TTL_S)
        pipe.execute()
    except Exception:
        return


async def _epmc_enqueue_build(
    q: str,
    *,
    n: int,
    sort: str,
    target_page: int,
    year_min: int | None = None,
    year_max: int | None = None,
    has_abstract: int = 0,
    mesh: str = "",
    mesh_mode: str = "or",
) -> None:
    if not ARQ_REDIS:
        return

    q = (q or "").strip()
    if not q:
        return

    target_page = max(1, min(int(target_page), EUROPE_PMC_MAX_PAGES))
    target_chunk = _epmc_target_chunk(target_page, n)

    bk = _epmc_build_key_filtered(
        q,
        n=n,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        mesh=mesh,
        mesh_mode=mesh_mode,
    )
    now = int(time.time())

    meta_raw = await ARQ_REDIS.hgetall(bk)
    meta = {_as_str(k): _as_str(v) for k, v in (meta_raw or {}).items()}
    built_up_to = int(meta.get("built_up_to_chunk") or "0")
    current_target = int(meta.get("target_chunk") or "0")

    if built_up_to >= target_chunk:
        return

    new_target = max(target_chunk, current_target)

    await ARQ_REDIS.hset(
        bk,
        mapping={
            "status": "queued",
            "target_chunk": str(new_target),
            "requested_page": str(target_page),
            "updated_at": str(now),
        },
    )
    await ARQ_REDIS.expire(bk, EUROPE_PMC_CURSOR_TTL_SECONDS)

    job_hash = _epmc_cache_key_filtered(
        q,
        n=n,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        mesh=mesh,
        mesh_mode=mesh_mode,
    ).split(":")[-1]

    await ARQ_REDIS.enqueue_job(
        "build_epmc_cursors",
        q=q,
        n=int(n),
        sort=sort,
        target_chunk=int(new_target),
        year_min=year_min,
        year_max=year_max,
        has_abstract=int(has_abstract or 0),
        mesh=_normalize_mesh(mesh or ""),
        mesh_mode=mesh_mode,
        _job_id=f"epmc-build:{job_hash}:chunk{new_target}",
    )


# =========================================================
# Template base context
# =========================================================


def _template_base_context(
    request: Request,
    *,
    q: str,
    source: str,
    n: int,
    page: int,
    sort: str,
    year_min: str,
    year_max: str,
    has_abstract: int,
    mesh: str,
    mesh_mode: str = "or",
    mode: str | None = None,
) -> dict[str, Any]:
    capabilities = get_search_mode_capabilities(source, mode)

    return {
        "request": request,
        "q": q,
        "source": source,
        "n": n,
        "page": page,
        "sort": sort,  # UI sort token (relevance/date_desc/date_asc)
        "ss_mode": (mode or "relevance") if source == "semantic_scholar" else "relevance",
        "supported_sorts": get_search_source_supported_sorts(source),
        "supports_year_filter": capabilities.supports_year_filter,
        "supports_abstract_filter": capabilities.supports_abstract_filter,
        "supports_mesh_filter": capabilities.supports_mesh_filter,
        "supports_page_jump": capabilities.supports_page_jump,
        "supports_last": capabilities.supports_last,
        "supports_previous": capabilities.supports_previous,
        "year_min": year_min,
        "year_max": year_max,
        "has_abstract": has_abstract,
        "mesh": mesh,
        "mesh_mode": mesh_mode,
        "mesh_list": _mesh_list(mesh),
        "concept_suggestions": [],
        "bulk_limit": BULK_EXPORT_LIMIT,
        "source_info": get_source_info(source),
        "source_specializations": SOURCE_SPECIALIZATIONS,
        "allow_deep_paging": (source != "europe_pmc") or (_redis is not None),
        "epmc_next_cursor": None,
        "epmc_building": False,
        "epmc_build_status": None,
        "epmc_built_up_to": 0,
        "epmc_target_page": 0,
        "auto_refresh_seconds": None,
    }


# =========================================================
# Detail fetch by source
# =========================================================


async def _fetch_detail_by_source(source: str, pid: str) -> Paper | None:
    source = (source or "").strip()
    pid = (pid or "").strip()

    if source == "pubmed":
        if not pid.isdigit():
            return None
        papers = await pubmed_fetch_details(
            [pid], api_key=NCBI_API_KEY, tool=TOOL_NAME, email=CONTACT_EMAIL
        )
        return papers[0] if papers else None

    if source == "openalex":
        # voorkom 500 als connector nog een bug heeft -> geef 404
        try:
            return await _run_sync(openalex_fetch_detail, pid)
        except Exception:
            logger.exception("OpenAlex detail failed pid=%s", pid)
            return None

    if source == "europe_pmc":
        candidates = [pid]
        pid_u = pid.upper()
        if pid_u.startswith("PMC"):
            candidates.extend([pid_u[3:], pid_u])
        elif pid.isdigit():
            candidates.append("PMC" + pid)

        for c in candidates:
            try:
                p = await _run_sync(europe_pmc_fetch_detail, c)
            except Exception:
                p = None
            if p:
                return p
        return None

    if source == "crossref":
        try:
            return await _run_sync(crossref_fetch_detail, pid)
        except Exception as exc:
            logger.exception("Crossref detail failed pid=%s", pid)
            raise HTTPException(
                status_code=503,
                detail="Crossref is temporarily unavailable. Please try again later.",
            ) from exc

    if source == "doaj":
        try:
            return await _run_sync(doaj_fetch_detail, pid)
        except Exception:
            logger.exception("DOAJ detail failed pid=%s", pid)
            return None

    elif source == "semantic_scholar":
        return await _run_sync(fetch_semantic_scholar_detail, pid)
    return None


async def _enrich_paper_detail(paper: Paper) -> Paper:
    return await enrich_paper(
        paper,
        providers=[
            PUBMED_MESH_PROVIDER,
            OPENCITATIONS_PROVIDER,
        ],
    )


app.state.allowed_sources = ALLOWED_SOURCES
app.state.fetch_detail_by_source = _fetch_detail_by_source
app.state.enrich_paper_detail = _enrich_paper_detail
app.state.paper_to_dict = _paper_to_dict
app.state.pubmed_external_url = _pubmed_external_url
app.state.europe_pmc_external_url = _europe_pmc_external_url
app.state.templates = templates

app.include_router(paper_router)

# =========================================================
# Routes
# =========================================================

if DEBUG_ENDPOINTS:

    @app.get("/debug/epmc", include_in_schema=False)
    async def debug_epmc(q: str, sort: str = "relevance"):
        papers, total, next_cursor = await _run_sync(
            europe_pmc_search,
            q=q,
            n=5,
            cursor=None,
            sort=sort,
        )
        return {
            "query": q,
            "sort": sort,
            "total": total,
            "returned": len(papers),
            "next_cursor": next_cursor,
            "titles": [getattr(p, "title", "") for p in papers[:3]],
        }


@app.get("/health", include_in_schema=False)
def health():
    return {"ok": True}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/search")


@app.get("/title-search", response_class=HTMLResponse)
async def title_search(
    request: Request,
    q: str = Query("", description="Publication title"),
):
    q = q.strip()

    if not q:
        return templates.TemplateResponse(
            request,
            "title_results.html",
            {
                "q": "",
                "source": "all",
                "matches": [],
                "total_matches": 0,
                "source_counts": {},
                "failed_sources": [],
                "duplicates_removed": 0,
            },
        )

    result = await search_titles(q)

    return templates.TemplateResponse(
        request,
        "title_results.html",
        {
            "q": result.query,
            "source": "all",
            "matches": result.matches,
            "total_matches": len(result.matches),
            "source_counts": result.source_counts,
            "failed_sources": result.failed_sources,
            "duplicates_removed": result.duplicates_removed,
        },
    )

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/search", response_class=HTMLResponse)
async def search(
    request: Request,
    q: str = Query("", description="Query"),
    lookup: str = Query(
        "",
        pattern="^(|doi|pmid|pmcid)$",
        description="Exact identifier lookup mode",
    ),
    source: str = Query("pubmed", pattern=SOURCE_PATTERN),
    n: int = Query(10, ge=1, le=50),
    page: int = Query(1, ge=1),
    sort: str = Query("relevance"),
    year_min: str = Query(""),
    year_max: str = Query(""),
    has_abstract: int = Query(0, ge=0, le=1),
    mesh: str = Query(""),
    mesh_mode: str = Query("or"),
    snapshot_id: str = Query(""),
):

    logger.info(
        "SEARCH request source=%s q=%r page=%s n=%s sort=%s",
        source,
        q,
        page,
        n,
        sort,
    )

    # --------------------------
    # Normalize inputs
    # --------------------------
    q = (q or "").strip()

    if lookup == "doi" and source != "all":
        raise HTTPException(
            status_code=422,
            detail="Exact DOI lookup is currently supported only for All Sources.",
        )

    if lookup == "pmid" and source != "all":
        raise HTTPException(
            status_code=422,
            detail="Exact PMID lookup is currently supported only for All Sources.",
        )

    if lookup == "pmcid" and source != "all":
        raise HTTPException(
            status_code=422,
            detail="Exact PMCID lookup is currently supported only for All Sources.",
        )

    mesh = _normalize_mesh(mesh)
    ui_sort = normalize_all_sources_sort(sort)

    warning: str | None = None

    year_min_i = _safe_int(year_min, None)
    year_max_i = _safe_int(year_max, None)

    if source in {"europe_pmc", "pubmed", "crossref", "doaj"}:
        capabilities = get_search_mode_capabilities(source)

        if ui_sort not in capabilities.supported_sorts:
            if source == "europe_pmc":
                warning = "Europe PMC currently supports relevance sorting only."
            elif source == "pubmed":
                warning = (
                    "PubMed API currently supports newest-first publication date sorting, "
                    "but not oldest-first sorting in this integration."
                )
            elif source == "doaj":
                warning = "DOAJ currently supports relevance sorting only."

            ui_sort = "relevance"

    pubmed_sort = all_sources_pubmed_sort(ui_sort)
    openalex_sort = all_sources_openalex_sort(ui_sort)
    ss_mode, ss_api_sort = all_sources_semantic_scholar_sort_mode(ui_sort)
    epmc_sort = ui_sort


    # --------------------------
    # All Sources
    # --------------------------

    if source == "all" and lookup == "pmcid":
        pmcid = q.strip().upper()

        if (
            not pmcid.startswith("PMC")
            or not pmcid[3:].isascii()
            or not pmcid[3:].isdigit()
        ):
            result = None
            lookup_error = "Invalid PMCID identifier."
        else:
            result = await lookup_pmcid(pmcid)
            lookup_error = None

        paper = result.paper if result is not None else None

        papers = (
            [_paper_to_dict(paper, source=paper.source)]
            if paper is not None
            else []
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="all",
            n=n,
            page=1,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get("all")

        ctx.update(
            {
                "papers": papers,
                "mesh_suggestions": [],
                "concept_suggestions": [],
                "total_count": len(papers),
                "total_pages": 1,
                "error": lookup_error,
                "warning": (
                    "Exact PMCID lookup could not check these sources: "
                    + ", ".join(result.failed_sources)
                    if result is not None and result.failed_sources
                    else None
                ),
                "previous_url": None,
                "next_url": None,
                "last_url": None,
                "lookup": "pmcid",
                "found_in": result.found_in if result else [],
                "failed_sources": result.failed_sources if result else [],
            }
        )

        return templates.TemplateResponse(
            request,
            "results.html",
            ctx,
        )

    if source == "all" and lookup == "doi":
        doi = normalize_doi(q)

        if doi is None:
            result = None
            lookup_error = "Invalid DOI identifier."
        else:
            result = await lookup_doi(doi)
            lookup_error = None

        paper = result.paper if result is not None else None

        papers = (
            [_paper_to_dict(paper, source=paper.source)]
            if paper is not None
            else []
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="all",
            n=n,
            page=1,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get("all")

        ctx.update(
            {
                "papers": papers,
                "mesh_suggestions": [],
                "concept_suggestions": [],
                "total_count": len(papers),
                "total_pages": 1,
                "error": lookup_error,

                "warning": (
                    "Exact DOI lookup could not check these sources: "
                    + ", ".join(result.failed_sources)
                    if result is not None and result.failed_sources
                    else None
                ),

                "previous_url": None,
                "next_url": None,
                "last_url": None,
                "lookup": "doi",
                "found_in": result.found_in if result else [],
                "failed_sources": result.failed_sources if result else [],
            }
        )

        return templates.TemplateResponse(
            request,
            "results.html",
            ctx,
        )

    if source == "all" and lookup == "pmid":
        pmid = q.strip()

        if not pmid or not pmid.isascii() or not pmid.isdigit():
            result = None
            lookup_error = "Invalid PMID identifier."
        else:
            result = await lookup_pmid(pmid)
            lookup_error = None

        paper = result.paper if result is not None else None

        papers = (
            [_paper_to_dict(paper, source=paper.source)]
            if paper is not None
            else []
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="all",
            n=n,
            page=1,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get("all")

        ctx.update(
            {
                "papers": papers,
                "mesh_suggestions": [],
                "concept_suggestions": [],
                "total_count": len(papers),
                "total_pages": 1,
                "error": lookup_error,
                "warning": (
                    "Exact PMID lookup could not check these sources: "
                    + ", ".join(result.failed_sources)
                    if result is not None and result.failed_sources
                    else None
                ),
                "previous_url": None,
                "next_url": None,
                "last_url": None,
                "lookup": "pmid",
                "found_in": result.found_in if result else [],
                "failed_sources": result.failed_sources if result else [],
            }
        )

        return templates.TemplateResponse(
            request,
            "results.html",
            ctx,
        )

    if source == "all":
        result = await build_all_source_results(
            q=q,
            sort=ui_sort,
            limit=None,
            page=page,
            n=n,
            year_min=year_min_i,
            year_max=year_max_i,
            has_abstract=has_abstract,
            mesh=mesh,
            mesh_mode=mesh_mode,
            redis=getattr(request.app.state, "redis", None),
            snapshot_id=(snapshot_id or "").strip() or None,
        )

        total_count = result["total_count"]
        duplicates_removed = result["duplicates_removed"]

        failed_sources = result.get("failed_sources", [])

        warning = (
            f"Multi-source results with DOI/title deduplication "
            f"({duplicates_removed} duplicates removed). "
            "All Sources retrieves a limited set of records from each database "
            "and does not retrieve all available matching publications."
        )

        if failed_sources:
            warning += (
                ". Let op: de zoekresultaten zijn mogelijk onvolledig. "
                "De volgende bronnen konden niet worden geraadpleegd: "
                + ", ".join(failed_sources)
                + ". Probeer de zoekopdracht later opnieuw."
            )

        snapshot_id = result.get("snapshot_id")

        combined_papers = [
            _paper_to_dict(
                p,
                source=getattr(p, "source", "") or "unknown",
            )
            for p in result["all_papers"]
        ]

        paged_papers = [
            _paper_to_dict(
                p,
                source=getattr(p, "source", "") or "unknown",
            )
            for p in result["papers"]
        ]

        page_i = max(1, int(page))
        total_pages = max(1, math.ceil(total_count / int(n)))

        if page_i > total_pages:
            page_i = total_pages

        base_params = {
            "q": q,
            "source": "all",
            "n": n,
            "sort": ui_sort,
            "year_min": year_min,
            "year_max": year_max,
            "has_abstract": has_abstract,
            "mesh": mesh,
            "snapshot_id": snapshot_id,
            "mesh_mode": mesh_mode,
        }

        previous_url = (
            _build_url("/search", {**base_params, "page": page_i - 1})
            if page_i > 1
            else None
        )

        next_url = (
            _build_url("/search", {**base_params, "page": page_i + 1})
            if page_i < total_pages
            else None
        )

        last_url = (
            _build_url("/search", {**base_params, "page": total_pages})
            if total_pages > 1
            else None
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="all",
            n=n,
            page=page_i,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx.update(
            {
                "papers": paged_papers,
                "mesh_suggestions": [],
                "concept_suggestions": [],
                "total_count": total_count,
                "total_pages": total_pages,
                "error": None,
                "warning": warning,
                "previous_url": previous_url,
                "next_url": next_url,
                "last_url": last_url,
                "snapshot_id": snapshot_id,
            }
        )

        return templates.TemplateResponse(request, "results.html", ctx)

    # --------------------------
    # EUROPE PMC (cursor paging + deep paging via Redis/ARQ)
    # --------------------------
    if source == "europe_pmc":
        if not q:
            ctx = _template_base_context(
                request,
                q=q,
                source=source,
                n=n,
                page=1,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
                mesh_mode=mesh_mode,
            )

            ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
            ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "total_count": 0,
                    "total_pages": 1,
                    "error": None,
                    "warning": None,
                    "epmc_next_url": None,
                    "epmc_last_url": None,
                    "epmc_export_url_csv": None,
                    "epmc_export_url_ris": None,
                    "epmc_building": False,
                }
            )
            return templates.TemplateResponse(request, "results.html", ctx)
        year_min_i = _safe_int(year_min, None)
        year_max_i = _safe_int(year_max, None)
        has_abs_i = int(has_abstract or 0)

        page_i = max(1, min(int(page), EUROPE_PMC_MAX_PAGES))
        target_chunk = _epmc_target_chunk(page_i, n)
        in_chunk_offset = _epmc_in_chunk_offset(page_i, n)

        logger.info(
            "EUROPE PMC SEARCH request q=%r page=%s n=%s year_min=%r year_max=%r has_abstract=%r",
            q,
            page_i,
            n,
            year_min_i,
            year_max_i,
            has_abs_i,
        )

        cursor_req = (request.query_params.get("cursor") or "").strip() or None
        cursor_used = cursor_req

        deep_paging_possible = (_redis is not None) and (ARQ_REDIS is not None)

        if not cursor_used and page_i > 1:
            cursor_ready = _epmc_get_cursor_for_chunk(
                q,
                n=n,
                sort=ui_sort,
                chunk=target_chunk,
                year_min=year_min_i,
                year_max=year_max_i,
                has_abstract=has_abs_i,
                mesh=mesh,
                mesh_mode=mesh_mode,
            )

            if cursor_ready:
                return RedirectResponse(
                    url=_build_url(
                        "/search",
                        {
                            "q": q,
                            "source": "europe_pmc",
                            "n": n,
                            "sort": ui_sort,
                            "page": page_i,
                            "cursor": cursor_ready,
                            "year_min": year_min,
                            "year_max": year_max,
                            "has_abstract": has_abstract,
                            "mesh": mesh,
                            "mesh_mode": mesh_mode,
                        },
                    )
                )

            if not deep_paging_possible:
                ctx = _template_base_context(
                    request,
                    q=q,
                    source=source,
                    n=n,
                    page=page_i,
                    sort=ui_sort,
                    year_min=year_min,
                    year_max=year_max,
                    has_abstract=has_abstract,
                    mesh=mesh,
                    mesh_mode=mesh_mode,
                )

                ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
                ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

                ctx.update(
                    {
                        "papers": [],
                        "mesh_suggestions": [],
                        "total_count": 0,
                        "total_pages": EUROPE_PMC_MAX_PAGES,
                        "error": "Europe PMC deep paging requires Redis (cursor cache) and an ARQ worker.",
                        "warning": None,
                        "allow_deep_paging": False,
                        "epmc_building": False,
                    }
                )
                return templates.TemplateResponse(request, "results.html", ctx)

            await _epmc_enqueue_build(
                q,
                n=n,
                sort=ui_sort,
                target_page=page_i,
                year_min=year_min_i,
                year_max=year_max_i,
                has_abstract=has_abs_i,
                mesh=mesh,
                mesh_mode=mesh_mode,
            )

            cursor_ready = _epmc_get_cursor_for_chunk(
                q,
                n=n,
                sort=ui_sort,
                chunk=target_chunk,
                year_min=year_min_i,
                year_max=year_max_i,
                has_abstract=has_abs_i,
                mesh=mesh,
                mesh_mode=mesh_mode,
            )

            if cursor_ready:
                return RedirectResponse(
                    url=_build_url(
                        "/search",
                        {
                            "q": q,
                            "source": "europe_pmc",
                            "n": n,
                            "sort": ui_sort,
                            "page": page_i,
                            "cursor": cursor_ready,
                            "year_min": year_min,
                            "year_max": year_max,
                            "has_abstract": has_abstract,
                            "mesh": mesh,
                            "mesh_mode": mesh_mode,
                        },
                    )
                )

            bk = _epmc_build_key_filtered(
                q,
                n=n,
                sort=ui_sort,
                year_min=year_min_i,
                year_max=year_max_i,
                has_abstract=has_abs_i,
                mesh=mesh,
                mesh_mode=mesh_mode,
            )
            meta_raw = await ARQ_REDIS.hgetall(bk)
            meta = {_as_str(k): _as_str(v) for k, v in (meta_raw or {}).items()}
            build_status = meta.get("status") or "queued"
            built_up_to_chunk = int(meta.get("built_up_to_chunk") or "0")

            ctx = _template_base_context(
                request,
                q=q,
                source=source,
                n=n,
                page=page_i,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
                mesh_mode=mesh_mode,
            )

            ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
            ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "total_count": 0,
                    "total_pages": EUROPE_PMC_MAX_PAGES,
                    "error": None,
                    "warning": None,
                    "allow_deep_paging": True,
                    "epmc_building": True,
                    "epmc_build_status": build_status,
                    "epmc_built_up_to": built_up_to_chunk,
                    "epmc_target_page": page_i,
                    "auto_refresh_seconds": 2,
                }
            )
            return templates.TemplateResponse(request, "results.html", ctx)

        want_end = in_chunk_offset + int(n)
        to_collect = min(EPMC_CHUNK_SIZE, max(want_end, EPMC_PAGE_CAP))

        collected: list[Paper] = []
        start_cursor = cursor_used or "*"
        cur = start_cursor
        total_count = 0
        next_cursor = None

        epmc_temp_warning = None

        while len(collected) < to_collect and cur:
            step = min(EPMC_PAGE_CAP, to_collect - len(collected))

            try:
                batch, total_count, nxt = await _europe_pmc_search_compat_async(
                    q,
                    n=step,
                    cursor=cur,
                    sort=ui_sort,
                    year_min=year_min_i,
                    year_max=year_max_i,
                    has_abstract=has_abs_i,
                    mesh=mesh,
                    mesh_mode=mesh_mode,
                )
            except EuropePmcTemporaryError as exc:
                logger.warning(
                    "EUROPE PMC SEARCH temporary failure q=%r page=%s cursor=%r error=%s",
                    q,
                    page_i,
                    cur[:40] if cur else None,
                    str(exc),
                )
                epmc_temp_warning = (
                    "Europe PMC is tijdelijk traag of onbeschikbaar. "
                    "Probeer deze pagina opnieuw."
                )
                break

            if not batch:
                break

            collected.extend(batch)
            next_cursor = nxt
            if not next_cursor:
                break
            cur = next_cursor

        _epmc_set_cursor_for_chunk(
            q,
            n=n,
            sort=ui_sort,
            chunk=target_chunk,
            cursor=start_cursor,
            year_min=year_min_i,
            year_max=year_max_i,
            has_abstract=has_abs_i,
            mesh=mesh,
            mesh_mode=mesh_mode,
        )
        if next_cursor:
            _epmc_set_cursor_for_chunk(
                q,
                n=n,
                sort=ui_sort,
                chunk=target_chunk + 1,
                cursor=next_cursor,
                year_min=year_min_i,
                year_max=year_max_i,
                has_abstract=has_abs_i,
                mesh=mesh,
                mesh_mode=mesh_mode,
            )

        ep_papers = (collected or [])[in_chunk_offset : in_chunk_offset + int(n)]
        papers = [_paper_to_dict(p, source="europe_pmc") for p in ep_papers]

        logger.info(
            "EUROPE PMC SEARCH success q=%r page=%s results=%s total=%s",
            q,
            page_i,
            len(papers),
            total_count,
        )

        if epmc_temp_warning:
            warning = epmc_temp_warning
        elif page_i == 1 and int(total_count or 0) == 0:
            warning = "Europe PMC returned 0 results for this query."
        elif page_i > 1 and not ep_papers:
            warning = f"Europe PMC returned an empty page for page {page_i}. Cursor chain may be stale or incomplete."
        else:
            warning = None

        total_pages_raw = max(
            1, math.ceil(max(0, int(total_count or 0)) / max(1, int(n)))
        )
        total_pages = min(total_pages_raw, EUROPE_PMC_MAX_PAGES)

        epmc_previous_url = None
        if page_i > 1:
            previous_page = page_i - 1
            previous_chunk = _epmc_target_chunk(previous_page, n)

            if previous_chunk == target_chunk:
                previous_cursor = start_cursor
            else:
                previous_cursor = _epmc_get_cursor_for_chunk(
                    q,
                    n=n,
                    sort=ui_sort,
                    chunk=previous_chunk,
                    year_min=year_min_i,
                    year_max=year_max_i,
                    has_abstract=has_abs_i,
                    mesh=mesh,
                    mesh_mode=mesh_mode,
                )

            if previous_cursor:
                epmc_previous_url = _build_url(
                    "/search",
                    {
                        "q": q,
                        "source": "europe_pmc",
                        "n": n,
                        "sort": ui_sort,
                        "page": previous_page,
                        "cursor": previous_cursor,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                        "mesh": mesh,
                        "mesh_mode": mesh_mode,
                    },
                )

        epmc_next_url = None
        if page_i < total_pages:
            next_page = page_i + 1
            next_chunk = _epmc_target_chunk(next_page, n)
            if next_chunk == target_chunk:
                epmc_next_url = _build_url(
                    "/search",
                    {
                        "q": q,
                        "source": "europe_pmc",
                        "n": n,
                        "sort": ui_sort,
                        "page": next_page,
                        "cursor": start_cursor,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                        "mesh": mesh,
                        "mesh_mode": mesh_mode,
                    },
                )
            elif next_cursor:
                epmc_next_url = _build_url(
                    "/search",
                    {
                        "q": q,
                        "source": "europe_pmc",
                        "n": n,
                        "sort": ui_sort,
                        "page": next_page,
                        "cursor": next_cursor,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                        "mesh": mesh,
                        "mesh_mode": mesh_mode,
                    },
                )

        epmc_last_url = (
            _build_url(
                "/search",
                {
                    "q": q,
                    "source": "europe_pmc",
                    "n": n,
                    "sort": ui_sort,
                    "page": total_pages,
                    "year_min": year_min,
                    "year_max": year_max,
                    "has_abstract": has_abstract,
                    "mesh": mesh,
                    "mesh_mode": mesh_mode,
                },
            )
            if total_pages > 1
            else None
        )

        epmc_export_url_csv = _build_url(
            "/export/csv",
            {
                "q": q,
                "source": "europe_pmc",
                "scope": "page",
                "page": page_i,
                "n": n,
                "sort": ui_sort,
                "cursor": start_cursor,
                "year_min": year_min,
                "year_max": year_max,
                "has_abstract": has_abstract,
                "mesh": mesh,
                "mesh_mode": mesh_mode,
            },
        )
        epmc_export_url_ris = _build_url(
            "/export/ris",
            {
                "q": q,
                "source": "europe_pmc",
                "scope": "page",
                "page": page_i,
                "n": n,
                "sort": ui_sort,
                "cursor": start_cursor,
                "year_min": year_min,
                "year_max": year_max,
                "has_abstract": has_abstract,
                "mesh": mesh,
                "mesh_mode": mesh_mode,
            },
        )

        ctx = _template_base_context(
            request,
            q=q,
            source=source,
            n=n,
            page=page_i,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
            mesh_mode=mesh_mode,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

        ctx.update(
            {
                "papers": papers,
                "mesh_suggestions": [],
                "total_count": int(total_count or 0),
                "total_pages": total_pages,
                "error": None,
                "warning": warning,
                "allow_deep_paging": deep_paging_possible,
                "epmc_building": False,
                "epmc_previous_url": epmc_previous_url,
                "epmc_next_url": epmc_next_url,
                "epmc_last_url": epmc_last_url,
                "epmc_export_url_csv": epmc_export_url_csv,
                "epmc_export_url_ris": epmc_export_url_ris,
            }
        )
        return templates.TemplateResponse(request, "results.html", ctx)

    # --------------------------
    # OPENALEX
    # --------------------------
    if source == "openalex":
        logger.info(
            "OPENALEX SEARCH request q=%r page=%s n=%s sort=%s year_min=%r year_max=%r",
            q,
            page,
            n,
            ui_sort,
            year_min,
            year_max,
        )

        if not q:
            ctx = _template_base_context(
                request,
                q=q,
                source="openalex",
                n=n,
                page=1,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
            )

            ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
            ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "total_count": 0,
                    "total_pages": 1,
                    "error": None,
                    "warning": None,
                    "next_url": None,
                    "last_url": None,
                }
            )
            return templates.TemplateResponse(request, "results.html", ctx)

        redis = getattr(request.app.state, "redis", None)
        tenant_id = _tenant_id(request)
        ok_tenant = True
        ok_global = True

        if redis is not None:
            ok_tenant = await rate_limit_sliding_window(
                redis,
                f"rl:openalex:tenant:{tenant_id}",
                OPENALEX_TENANT_RPM,
                60,
            )
            ok_global = await rate_limit_sliding_window(
                redis,
                "rl:openalex:global",
                OPENALEX_GLOBAL_RPM,
                60,
            )

        if not (ok_tenant and ok_global):
            ctx = _template_base_context(
                request,
                q=q,
                source="openalex",
                n=n,
                page=1,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
            )

            ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
            ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "total_count": 0,
                    "total_pages": 1,
                    "error": None,
                    "warning": "OpenAlex rate limit reached. Please retry shortly.",
                    "next_url": None,
                    "last_url": None,
                }
            )
            return templates.TemplateResponse(request, "results.html", ctx)

        per_page = max(1, int(n))
        fetch_n = per_page

        year_min_i = _safe_int(year_min, None)
        year_max_i = _safe_int(year_max, None)

        ck_meta = make_cache_key(
            "cache:openalex:meta",
            {
                "q": q,
                "n": per_page,
                "sort": ui_sort,
                "year_min": year_min_i,
                "year_max": year_max_i,
                "has_abstract": bool(has_abstract),
            },
        )

        first_page_papers = None
        cached_meta = await cache_get_json(redis, ck_meta)
        if cached_meta and "total_count" in cached_meta:
            total_count = int(cached_meta.get("total_count") or 0)

        else:
            try:
                first_page_papers, total_count = await _run_sync(
                    openalex_search,
                    q,
                    page=1,
                    n=fetch_n,
                    sort=openalex_sort,  # mapped for API
                    year_min=year_min_i,
                    year_max=year_max_i,
                    has_abstract=bool(has_abstract),
                )

            except OpenAlexTemporaryError as exc:
                logger.warning(
                    "OPENALEX SEARCH temporary failure q=%r error=%s",
                    q,
                    exc,
                )

                ctx = _template_base_context(
                    request,
                    q=q,
                    source="openalex",
                    n=n,
                    page=1,
                    sort=ui_sort,
                    year_min=year_min,
                    year_max=year_max,
                    has_abstract=has_abstract,
                    mesh=mesh,
                )

                ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
                ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

                ctx.update(
                    {
                        "papers": [],
                        "mesh_suggestions": [],
                        "concept_suggestions": [],
                        "total_count": 0,
                        "total_pages": 1,
                        "error": None,
                        "warning": (
                            "OpenAlex is tijdelijk niet beschikbaar. "
                            "De zoekresultaten konden niet worden opgehaald. "
                            "Probeer het later opnieuw."
                        ),
                        "next_url": None,
                        "last_url": None,
                        "previous_url": None,
                    }
                )

                return templates.TemplateResponse(
                    request, "results.html", ctx
                )

            await cache_set_json(
                redis, ck_meta, {"total_count": int(total_count)}, OPENALEX_CACHE_TTL_S
            )

        total_pages_raw = max(1, math.ceil(max(0, total_count) / per_page))
        max_basic_pages = max(1, math.ceil(OPENALEX_BASIC_PAGING_LIMIT / per_page))
        total_pages = min(total_pages_raw, max_basic_pages)

        if total_count > OPENALEX_BASIC_PAGING_LIMIT:
            warning = (
                f"OpenAlex basic paging is limited to the first {OPENALEX_BASIC_PAGING_LIMIT:,} results. "
                "Refine your query/filters or implement cursor paging for deeper results."
            )

        page_i = _cap_page(int(page), total_pages)
        if page_i != int(page):
            return RedirectResponse(
                url=_build_url(
                    "/search",
                    {
                        "q": q,
                        "source": "openalex",
                        "n": n,
                        "page": page_i,
                        "sort": ui_sort,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                        "mesh": mesh,
                    },
                )
            )

        ck_page = make_cache_key(
            "cache:openalex:page",
            {
                "q": q,
                "page": page_i,
                "n": per_page,
                "sort": ui_sort,
                "year_min": year_min_i,
                "year_max": year_max_i,
                "has_abstract": bool(has_abstract),
            },
        )
        cached_page = await cache_get_json(redis, ck_page)

        logger.info(
            "OPENALEX cache page_hit=%s meta_hit=%s",
            bool(cached_page),
            bool(cached_meta),
        )

        if cached_page and isinstance(cached_page.get("papers"), list):
            oa_papers = [
                Paper.from_dict(d) for d in cached_page["papers"] if isinstance(d, dict)
            ]
        elif page_i == 1 and first_page_papers is not None:
            oa_papers = first_page_papers
            await cache_set_json(
                redis,
                ck_page,
                {"papers": [p.to_dict() for p in (oa_papers or [])]},
                OPENALEX_CACHE_TTL_S,
            )

        else:
            try:
                oa_papers, _ = await _run_sync(
                    openalex_search,
                    q,
                    page=page_i,
                    n=fetch_n,
                    sort=openalex_sort,  # mapped for API
                    year_min=year_min_i,
                    year_max=year_max_i,
                    has_abstract=bool(has_abstract),
                )
            except OpenAlexTemporaryError as exc:
                logger.warning(
                    "OPENALEX SEARCH temporary page failure q=%r page=%s error=%s",
                    q,
                    page_i,
                    exc,
                )

                ctx = _template_base_context(
                    request,
                    q=q,
                    source="openalex",
                    n=n,
                    page=page_i,
                    sort=ui_sort,
                    year_min=year_min,
                    year_max=year_max,
                    has_abstract=has_abstract,
                    mesh=mesh,
                )

                ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
                ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

                ctx.update(
                    {
                        "papers": [],
                        "mesh_suggestions": [],
                        "concept_suggestions": [],
                        "total_count": total_count,
                        "total_pages": total_pages,
                        "error": None,
                        "warning": (
                            "OpenAlex is tijdelijk niet beschikbaar. "
                            "De gevraagde resultatenpagina kon niet worden opgehaald. "
                            "Probeer het later opnieuw."
                        ),
                        "next_url": None,
                        "last_url": None,
                        "previous_url": None,
                    }
                )

                return templates.TemplateResponse(
                    request, "results.html", ctx
                )

            await cache_set_json(
                redis,
                ck_page,
                {"papers": [p.to_dict() for p in (oa_papers or [])]},
                OPENALEX_CACHE_TTL_S,
            )

        papers = [_paper_to_dict(p, source="openalex") for p in (oa_papers or [])]
        papers = papers[:per_page]

        logger.info(
            "OPENALEX SEARCH success q=%r page=%s results=%s total=%s",
            q,
            page_i,
            len(papers),
            total_count,
        )

        concept_suggestions = _extract_concept_suggestions(papers, limit=10)

        base_params = {
            "q": q,
            "source": "openalex",
            "n": n,
            "sort": ui_sort,
            "year_min": year_min,
            "year_max": year_max,
            "has_abstract": has_abstract,
            "mesh": mesh,
        }

        previous_url = (
            _build_url("/search", {**base_params, "page": page_i - 1})
            if page_i > 1
            else None
        )

        next_url = (
            _build_url("/search", {**base_params, "page": page_i + 1})
            if page_i < total_pages
            else None
        )
        last_url = (
            _build_url("/search", {**base_params, "page": total_pages})
            if total_pages > 1
            else None
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="openalex",
            n=n,
            page=page_i,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

        ctx.update(
            {
                "papers": papers,
                "mesh_suggestions": [],
                "concept_suggestions": concept_suggestions,
                "total_count": total_count,
                "total_pages": total_pages,
                "error": None,
                "warning": warning,
                "next_url": next_url,
                "last_url": last_url,
                "previous_url": previous_url,
            }
        )
        return templates.TemplateResponse(request, "results.html", ctx)

    # --------------------------
    # CROSSREF
    # --------------------------
    if source == "crossref":

        logger.info(
            "CROSSREF SEARCH request q=%r page=%s n=%s sort=%s year_min=%r year_max=%r",
            q,
            page,
            n,
            ui_sort,
            year_min,
            year_max,
        )

        if not q:
            ctx = _template_base_context(
                request,
                q=q,
                source="crossref",
                n=n,
                page=1,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
            )
            ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
            ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)
            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "concept_suggestions": [],
                    "total_count": 0,
                    "total_pages": 1,
                    "error": None,
                    "warning": None,
                    "next_url": None,
                    "last_url": None,
                }
            )
            return templates.TemplateResponse(request, "results.html", ctx)

        per_page = max(1, int(n))
        page_i = max(1, int(page))

        max_page = _max_page_for_result_window(
            per_page,
            capabilities.max_result_window,
        )
        if max_page is not None:
            page_i = min(page_i, max_page)

        year_min_i = _safe_int(year_min, None)
        year_max_i = _safe_int(year_max, None)

        redis = getattr(request.app.state, "redis", None)

        ck_page = make_cache_key(
            "cache:crossref:page",
            {
                "q": q,
                "page": page_i,
                "n": per_page,
                "sort": ui_sort,
                "year_min": year_min_i,
                "year_max": year_max_i,
                "has_abstract": bool(has_abstract),
            },
        )

        cached_page = (
            await cache_get_json(redis, ck_page)
            if redis
            else None
        )

        try:
            if (
                isinstance(cached_page, dict)
                and isinstance(cached_page.get("papers"), list)
                and isinstance(cached_page.get("total_count"), int)
            ):
                crossref_papers = [
                    Paper.from_dict(d)
                    for d in cached_page["papers"]
                    if isinstance(d, dict)
                ]
                total_count = cached_page["total_count"]

                logger.info(
                    "CROSSREF SEARCH cache hit q=%r page=%s records=%s",
                    q,
                    page_i,
                    len(crossref_papers),
                )

            else:
                crossref_papers, total_count = await _run_sync(
                    crossref_search,
                    q,
                    page=page_i,
                    n=per_page,
                    sort=ui_sort,
                    year_min=year_min_i,
                    year_max=year_max_i,
                    has_abstract=bool(has_abstract),
                )

                if redis:
                    await cache_set_json(
                        redis,
                        ck_page,
                        {
                            "papers": [
                                p.to_dict()
                                for p in (crossref_papers or [])
                            ],
                            "total_count": int(total_count),
                        },
                        CROSSREF_CACHE_TTL_S,
                    )

        except CrossrefSearchError as exc:
            logger.warning(
                "CROSSREF SEARCH failure q=%r page=%s error=%s",
                q,
                page_i,
                exc,
            )

            ctx = _template_base_context(
                request,
                q=q,
                source="crossref",
                n=n,
                page=page_i,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
            )

            ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
            ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "concept_suggestions": [],
                    "total_count": 0,
                    "total_pages": 1,
                    "error": None,
                    "warning": (
                        "De zoekopdracht bij Crossref kon niet worden "
                        "uitgevoerd. Probeer het later opnieuw."
                    ),
                    "next_url": None,
                    "last_url": None,
                    "previous_url": None,
                }
            )

            return templates.TemplateResponse(
                request, "results.html", ctx
            )

        crossref_papers = crossref_papers or []

        if has_abstract:
            crossref_papers = [
                p for p in crossref_papers if p.abstract
            ]

            abstract_warning = (
                "Crossref result counts are based on the database's "
                "native abstract filter. Records without abstract text "
                "are excluded locally, so pages may contain fewer records."
            )

            warning = (
                f"{warning} {abstract_warning}"
                if warning
                else abstract_warning
            )

        papers = [
            _paper_to_dict(p, source="crossref")
            for p in crossref_papers
        ]
        papers = papers[:per_page]

        pageable_count = _pageable_count(
            total_count,
            capabilities.max_result_window,
        )

        total_pages = max(
            1,
            math.ceil(pageable_count / per_page),
        )

        base_params = {
            "q": q,
            "source": "crossref",
            "n": n,
            "sort": ui_sort,
            "year_min": year_min,
            "year_max": year_max,
            "has_abstract": has_abstract,
            "mesh": mesh,
        }

        previous_url = (
            _build_url("/search", {**base_params, "page": page_i - 1})
            if page_i > 1
            else None
        )

        next_url = (
            _build_url("/search", {**base_params, "page": page_i + 1})
            if page_i < total_pages
            else None
        )
        last_url = (
            _build_url("/search", {**base_params, "page": total_pages})
            if total_pages > 1
            else None
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="crossref",
            n=n,
            page=page_i,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

        ctx.update(
            {
                "papers": papers,
                "mesh_suggestions": [],
                "concept_suggestions": [],
                "total_count": total_count,
                "total_pages": total_pages,
                "error": None,
                "warning": warning,
                "next_url": next_url,
                "last_url": last_url,
                "previous_url": previous_url,
            }
        )
        return templates.TemplateResponse(request, "results.html", ctx)

    # --------------------------
    # DOAJ
    # --------------------------
    if source == "doaj":
        logger.info(
            "DOAJ SEARCH request q=%r page=%s n=%s sort=%s year_min=%r year_max=%r",
            q,
            page,
            n,
            ui_sort,
            year_min,
            year_max,
        )

        if not q:
            ctx = _template_base_context(
                request,
                q=q,
                source="doaj",
                n=n,
                page=1,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
            )
            ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
            ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)
            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "concept_suggestions": [],
                    "total_count": 0,
                    "total_pages": 1,
                    "error": None,
                    "warning": None,
                    "next_url": None,
                    "last_url": None,
                }
            )
            return templates.TemplateResponse(request, "results.html", ctx)

        per_page = max(1, int(n))
        page_i = max(1, int(page))

        max_page = _max_page_for_result_window(
            per_page,
            capabilities.max_result_window,
        )
        if max_page is not None:
            page_i = min(page_i, max_page)

        year_min_i = _safe_int(year_min, None)
        year_max_i = _safe_int(year_max, None)

        has_abstract_flag = str(has_abstract).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

        doaj_papers, total_count = await _run_sync(
            doaj_search,
            q,
            page=page_i,
            n=per_page,
            year_min=year_min_i,
            year_max=year_max_i,
            has_abstract=has_abstract_flag,
        )

        if has_abstract_flag:
            doaj_papers = [
                p for p in (doaj_papers or [])
                if p.abstract and p.abstract.strip()
            ]

            warning = (
                "DOAJ result counts are based on the database's native "
                "abstract filter. Records without abstract text are excluded "
                "locally, so pages may contain fewer records."
            )

        papers = [_paper_to_dict(p, source="doaj") for p in (doaj_papers or [])]
        papers = papers[:per_page]

        pageable_count = _pageable_count(
            total_count,
            capabilities.max_result_window,
        )

        total_pages = max(
            1,
            math.ceil(pageable_count / per_page),
        )

        base_params = {
            "q": q,
            "source": "doaj",
            "n": n,
            "sort": ui_sort,
            "year_min": year_min,
            "year_max": year_max,
            "has_abstract": has_abstract,
            "mesh": mesh,
        }

        previous_url = (
            _build_url("/search", {**base_params, "page": page_i - 1})
            if page_i > 1
            else None
        )

        next_url = (
            _build_url("/search", {**base_params, "page": page_i + 1})
            if page_i < total_pages
            else None
        )

        last_url = (
            _build_url("/search", {**base_params, "page": total_pages})
            if total_pages > 1
            else None
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="doaj",
            n=n,
            page=page_i,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

        ctx.update(
            {
                "papers": papers,
                "mesh_suggestions": [],
                "concept_suggestions": [],
                "total_count": total_count,
                "total_pages": total_pages,
                "error": None,
                "warning": warning,
                "next_url": next_url,
                "last_url": last_url,
                "previous_url": previous_url,
            }
        )

        return templates.TemplateResponse(request, "results.html", ctx)

    # --------------------------
    # SEMANTIC SCHOLAR
    # --------------------------
    if source == "semantic_scholar":
        page_i = max(1, int(page))

        capabilities = get_search_mode_capabilities(
            "semantic_scholar",
            ss_mode,
        )

        max_page = _max_page_for_result_window(
            int(n),
            capabilities.max_result_window,
        )

        if max_page is not None:
            page_i = min(page_i, max_page)

        has_abstract_flag = str(has_abstract).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

        ss_year_min_i = (
            _safe_int(year_min, None)
            if capabilities.supports_year_filter
            else None
        )
        ss_year_max_i = (
            _safe_int(year_max, None)
            if capabilities.supports_year_filter
            else None
        )

        try:
            if ss_mode == "bulk":
                redis = getattr(request.app.state, "redis", None)

                if redis is None:
                    raise SemanticScholarPaginationError(
                        "Pagination service is unavailable. "
                        "Please try again later."
                    )

                state_id = (
                    request.query_params.get("ss_state") or ""
                ).strip() or None

                page_result = await get_chronological_page(
                    redis,
                    q=q,
                    sort=ss_api_sort,
                    year_min=ss_year_min_i,
                    year_max=ss_year_max_i,
                    has_abstract=has_abstract_flag,
                    page=page_i,
                    page_size=int(n),
                    ttl=SEMANTIC_SCHOLAR_CACHE_TTL_S,
                    state_id=state_id,
                )

                ss_papers = page_result.papers
                total_count = page_result.total_count

            else:
                ss_papers, total_count = await _run_sync(
                    search_semantic_scholar,
                    q,
                    page=page_i,
                    n=n,
                    year_min=ss_year_min_i,
                    year_max=ss_year_max_i,
                    has_abstract=has_abstract_flag,
                )

        except Exception as exc:
            logger.exception("Semantic Scholar search failed")

            ctx = _template_base_context(
                request,
                q=q,
                source="semantic_scholar",
                n=n,
                page=page_i,
                sort=ui_sort,
                year_min=year_min,
                year_max=year_max,
                has_abstract=has_abstract,
                mesh=mesh,
                mode=ss_mode,
            )

            ctx.update(
                {
                    "papers": [],
                    "mesh_suggestions": [],
                    "concept_suggestions": [],
                    "total_count": 0,
                    "total_pages": 1,
                    "error": str(exc),
                    "request_failed": True,
                    "warning": None,
                    "next_url": None,
                    "last_url": None,
                }
            )

            return templates.TemplateResponse(request, "results.html", ctx)

        papers = [
            _paper_to_dict(p, source="semantic_scholar") for p in (ss_papers or [])
        ]

        pageable_count = _pageable_count(
            total_count,
            capabilities.max_result_window,
        )

        total_pages = max(
            1,
            math.ceil(pageable_count / int(n)),
        )

        previous_url = None
        if ss_mode == "relevance" and page_i > 1:
            previous_url = _build_url(
                "/search",
                {
                    "q": q,
                    "source": "semantic_scholar",
                    "n": n,
                    "page": page_i - 1,
                    "sort": ui_sort,
                    "year_min": year_min,
                    "year_max": year_max,
                    "has_abstract": has_abstract,
                },
            )

        elif ss_mode == "bulk" and page_i > 1:
            if page_result.previous_state_id:
                previous_url = _build_url(
                    "/search",
                    {
                        "q": q,
                        "source": "semantic_scholar",
                        "n": n,
                        "page": page_i - 1,
                        "sort": ui_sort,
                        "ss_state": page_result.previous_state_id,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                    },
                )

        if ss_mode == "bulk":
            next_url = (
                _build_url(
                    "/search",
                    {
                        "q": q,
                        "source": "semantic_scholar",
                        "n": n,
                        "page": page_i + 1,
                        "sort": ui_sort,
                        "ss_state": page_result.next_state_id,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                    },
                )
                if page_result.next_state_id
                else None
            )

        else:
            next_url = (
                _build_url(
                    "/search",
                    {
                        "q": q,
                        "source": "semantic_scholar",
                        "n": n,
                        "page": page_i + 1,
                        "sort": ui_sort,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                    },
                )
                if page_i < total_pages
                else None
            )

        last_url = (
            _build_url(
                "/search",
                {
                    "q": q,
                    "source": "semantic_scholar",
                    "n": n,
                    "page": total_pages,
                    "sort": ui_sort,
                    "year_min": year_min,
                    "year_max": year_max,
                    "has_abstract": has_abstract,
                },
            )
            if capabilities.supports_last and total_pages > 1
            else None
        )

        ctx = _template_base_context(
            request,
            q=q,
            source="semantic_scholar",
            n=n,
            page=page_i,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
            mode=ss_mode,
        )

        ctx.update(
            {
                "papers": papers,
                "ss_state": page_result.state_id if ss_mode == "bulk" else None,
                "mesh_suggestions": [],
                "concept_suggestions": [],
                "total_count": total_count,
                "total_pages": total_pages,
                "error": None,
                "warning": (
                    "Semantic Scholar relevance mode is active."
                    if ss_mode == "relevance"
                    else None
                ),
                "previous_url": previous_url,
                "next_url": next_url,
                "last_url": last_url,
            }
        )

        return templates.TemplateResponse(request, "results.html", ctx)

    # --------------------------
    # PUBMED (default)
    # --------------------------
    year_min_i = _safe_int(year_min, None)
    year_max_i = _safe_int(year_max, None)
    mesh_mode = (mesh_mode or "or").strip().lower()
    if mesh_mode not in {"and", "or"}:
        mesh_mode = "or"

    logger.info(
        "PUBMED SEARCH request q=%r page=%s n=%s sort=%s year_min=%r year_max=%r has_abstract=%r mesh=%r mesh_mode=%r",
        q,
        page,
        n,
        ui_sort,
        year_min,
        year_max,
        has_abstract,
        mesh,
        mesh_mode,
    )

    term = build_pubmed_term(
        q,
        year_min=year_min_i,
        year_max=year_max_i,
        has_abstract=has_abstract,
        mesh=mesh,
        mesh_mode=mesh_mode,
    )

    if not term:
        ctx = _template_base_context(
            request,
            q=q,
            source="pubmed",
            n=n,
            page=1,
            sort=ui_sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            mesh=mesh,
        )

        ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
        ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

        ctx["mesh_mode"] = mesh_mode
        ctx.update(
            {
                "papers": [],
                "mesh_suggestions": [],
                "total_count": 0,
                "total_pages": 1,
                "error": None,
                "warning": None,
                "next_url": None,
                "last_url": None,
            }
        )
        return templates.TemplateResponse(request, "results.html", ctx)

    requested_page = max(1, int(page))
    retstart_req = (requested_page - 1) * int(n)

    logger.debug(
        "PUBMED SEARCH term=%r ui_sort=%r pubmed_sort=%r mesh=%r mesh_mode=%r page=%s retstart=%s n=%s",
        term,
        ui_sort,
        pubmed_sort,
        mesh,
        mesh_mode,
        requested_page,
        retstart_req,
        n,
    )

    res = await pubmed_search_page(
        term,
        max_results=n,
        retstart=retstart_req,
        sort=pubmed_sort,
        api_key=NCBI_API_KEY,
        tool=TOOL_NAME,
        email=CONTACT_EMAIL,
    )

    total_count = int(res.count or 0)
    _, total_pages_capped, is_capped = _pagination_limits_pubmed(total_count, n)
    capped_page = _cap_page(requested_page, total_pages_capped)

    if capped_page != requested_page:
        return RedirectResponse(
            url=_build_url(
                "/search",
                {
                    "q": q,
                    "source": "pubmed",
                    "n": n,
                    "page": capped_page,
                    "sort": ui_sort,
                    "year_min": year_min,
                    "year_max": year_max,
                    "has_abstract": has_abstract,
                    "mesh": mesh if (mesh or "").strip() else None,
                    "mesh_mode": mesh_mode if (mesh or "").strip() else None,
                },
            )
        )

    if is_capped:
        warning = _pubmed_cap_warning(total_count)

    retstart = (capped_page - 1) * int(n)

    if retstart >= PUBMED_MAX_PAGEABLE_RESULTS:
        papers_dicts: list[dict[str, Any]] = []
        mesh_suggestions: list[dict[str, Any]] = []
    else:
        fetched = await pubmed_fetch_details(
            res.pmids,
            api_key=NCBI_API_KEY,
            tool=TOOL_NAME,
            email=CONTACT_EMAIL,
        )

        papers_dicts = [_paper_to_dict(p, source="pubmed") for p in (fetched or [])]

        mesh_suggestions = _extract_mesh_suggestions(papers_dicts, limit=10)

        snapshot_signature = pubmed_snapshot_signature(
            q=q,
            sort=ui_sort,
            page=capped_page,
            n=n,
            year_min=year_min_i,
            year_max=year_max_i,
            has_abstract=bool(has_abstract),
            mesh=mesh,
            mesh_mode=mesh_mode,
        )

        pubmed_snapshot_id = await store_pubmed_snapshot(
            getattr(request.app.state, "redis", None),
            request_signature=snapshot_signature,
            papers=[p.to_dict() for p in (fetched or [])],
        )

    logger.info(
        "PUBMED SEARCH success q=%r page=%s results=%s total=%s capped=%s",
        q,
        capped_page,
        len(papers_dicts),
        total_count,
        is_capped,
    )

    base_params = {
        "q": q,
        "source": "pubmed",
        "n": n,
        "sort": ui_sort,
        "year_min": year_min,
        "year_max": year_max,
        "has_abstract": has_abstract,
        "mesh": mesh if (mesh or "").strip() else None,
        "mesh_mode": mesh_mode if (mesh or "").strip() else None,
    }

    previous_url = (
        _build_url("/search", {**base_params, "page": capped_page - 1})
        if capped_page > 1
        else None
    )

    next_url = (
        _build_url("/search", {**base_params, "page": capped_page + 1})
        if capped_page < total_pages_capped
        else None
    )
    last_url = (
        _build_url("/search", {**base_params, "page": total_pages_capped})
        if total_pages_capped > 1
        else None
    )

    ctx = _template_base_context(
        request,
        q=q,
        source="pubmed",
        n=n,
        page=capped_page,
        sort=ui_sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        mesh=mesh,
    )

    ctx["source_specializations"] = SOURCE_SPECIALIZATIONS
    ctx["source_info"] = SOURCE_SPECIALIZATIONS.get(source)

    ctx["mesh_mode"] = mesh_mode
    ctx.update(
        {
            "papers": papers_dicts,
            "snapshot_id": pubmed_snapshot_id,
            "mesh_suggestions": mesh_suggestions,
            "total_count": total_count,
            "total_pages": total_pages_capped,
            "error": None,
            "warning": warning,
            "next_url": next_url,
            "last_url": last_url,
            "previous_url": previous_url,
        }
    )

    return templates.TemplateResponse(request, "results.html", ctx)


# =========================================================
# Async export (ARQ job + download) - unchanged interface
# =========================================================


@app.post("/export/job")
async def create_export_job(
    request: Request,
    q: str = Query(..., min_length=1),
    lookup: str = Query("", pattern="^(|doi|pmid|pmcid)$"),
    source: str = Query("pubmed", pattern=SOURCE_PATTERN),
    n: int = Query(10, ge=1, le=50),
    sort: str = Query("relevance"),
    fmt: str = Query(..., pattern="^(csv|ris|xlsx)$"),
    limit: int = Query(100, ge=1, le=2000),
    year_min: str = Query(""),
    year_max: str = Query(""),
    has_abstract: int = Query(0, ge=0, le=1),
    mesh: str = Query(""),
    mesh_mode: str = Query("or"),
):
    if not ARQ_REDIS:
        raise HTTPException(503, "Redis/ARQ not available")

    mesh_mode = (mesh_mode or "or").strip().lower()
    if mesh_mode not in {"and", "or"}:
        mesh_mode = "or"

    q = (q or "").strip()
    if not q:
        raise HTTPException(400, "Query is empty")
    if source not in ALLOWED_SOURCES:
        raise HTTPException(422, f"Unknown source: {source}")

    if lookup and source != "all":
        raise HTTPException(
            status_code=422,
            detail="Identifier Lookup export requires source=all",
        )

    limit = min(int(limit), EXPORT_HARD_CAP)
    if lookup:
        limit = 1
    n = max(1, min(int(n), 50))

    ui_sort = normalize_all_sources_sort(sort)

    if source in {"pubmed", "europe_pmc", "crossref", "doaj"}:
        capabilities = get_search_mode_capabilities(source)

        if ui_sort not in capabilities.supported_sorts:
            ui_sort = "relevance"

    if source == "doaj":
        doaj_limit = get_required_result_window("doaj")

        if limit > doaj_limit:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"DOAJ export is limited to the first "
                    f"{doaj_limit} results."
                ),
            )

    if source == "semantic_scholar":

        ss_mode, _ = all_sources_semantic_scholar_sort_mode(ui_sort)

        if ss_mode == "relevance":
            relevance_limit = get_required_result_window(
                "semantic_scholar",
                "relevance",
            )

            if limit > relevance_limit:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Semantic Scholar relevance export is limited to the first "
                        f"{relevance_limit} results. "
                        "Use Most recent first or Oldest first for larger exports."
                    ),
                )

    mesh_norm = _normalize_mesh(mesh or "")

    year_min_i = _safe_int(year_min, None)
    year_max_i = _safe_int(year_max, None)
    has_abs_i = int(has_abstract or 0)
    job_token = (request.query_params.get("token") or "").strip()

    job_ss_state = ""

    if source == "semantic_scholar" and ss_mode == "bulk":
        job_ss_state = (
            request.query_params.get("ss_state") or ""
        ).strip()

    if year_min_i is not None and year_max_i is not None and year_min_i > year_max_i:
        raise HTTPException(422, "year_min must be <= year_max")

    job_id = uuid.uuid4().hex
    token = secrets.token_urlsafe(24)
    key = f"export:job:{job_id}"
    now = int(time.time())

    tenant_id = _tenant_id(request)

    await ARQ_REDIS.hset(
        key,
        mapping={
            "status": "queued",
            "fmt": fmt,
            "source": source,
            "q": q,
            "lookup": lookup,
            "sort": ui_sort,
            "n": str(int(n)),
            "limit": str(int(limit)),
            "collected": "0",
            "phase": "starting",
            "message": "Queued for export",
            "last_error": "",
            "download_token": token,
            "tenant_id": tenant_id,
            "year_min": "" if year_min_i is None else str(int(year_min_i)),
            "year_max": "" if year_max_i is None else str(int(year_max_i)),
            "has_abstract": str(has_abs_i),
            "mesh": mesh_norm,
            "created_at": str(now),
            "updated_at": str(now),
            "mesh_mode": mesh_mode,
            "token": job_token,
            "ss_state": job_ss_state,
        },
    )
    await ARQ_REDIS.expire(key, 24 * 3600)

    await ARQ_REDIS.enqueue_job(
        "run_export_job", job_id=job_id, _job_id=f"export:{job_id}"
    )

    return {
        "job_id": job_id,
        "status": "queued",
        "status_url": f"/export/job/{job_id}",
        "download_url": f"/export/download/{job_id}?token={token}",
        "download_token": token,
    }


@app.get("/export/job/{job_id}")
async def get_export_job(job_id: str):
    if not ARQ_REDIS:
        raise HTTPException(503, "Redis/ARQ not available")

    key = f"export:job:{job_id}"
    meta_raw = await ARQ_REDIS.hgetall(key)
    if not meta_raw:
        raise HTTPException(404, "Not found")

    meta = {_as_str(k): _as_str(v) for k, v in meta_raw.items()}
    download_token = meta.get("download_token") or ""

    return {
        "job_id": job_id,
        "status": meta.get("status") or "unknown",
        "source": meta.get("source") or "",
        "fmt": meta.get("fmt") or "",
        "collected": int(meta.get("collected") or 0),
        "limit": int(meta.get("limit") or 0),
        "progress_pct": int(meta.get("progress_pct") or 0),
        "phase": meta.get("phase") or "",
        "message": meta.get("message") or "",
        "file_path": meta.get("file_path") or "",
        "download_token": download_token,
        "download_url": (
            f"/export/download/{job_id}?token={download_token}"
            if download_token
            else ""
        ),
        "last_error": meta.get("last_error") or "",
        "updated_at": meta.get("updated_at") or "",
        "created_at": meta.get("created_at") or "",
    }


@app.get("/export/download/{job_id}")
async def download_export(job_id: str, token: str):
    if not ARQ_REDIS:
        raise HTTPException(503, "Redis/ARQ not available")

    key = f"export:job:{job_id}"
    meta_raw = await ARQ_REDIS.hgetall(key)
    if not meta_raw:
        raise HTTPException(404, "Not found")

    meta = {_as_str(k): _as_str(v) for k, v in meta_raw.items()}

    stored_token = _as_str(meta.get("download_token"))
    if not stored_token or stored_token != _as_str(token):
        raise HTTPException(403, "Forbidden")

    status = _as_str(meta.get("status"))
    if status != "done":
        raise HTTPException(409, f"Job not ready (status={status})")

    path = _as_str(meta.get("file_path"))
    if not path or not os.path.exists(path):
        raise HTTPException(410, "File missing")

    fmt = _as_str(meta.get("fmt") or "csv")
    filename = f"litsearch_export_{job_id}.{fmt}"
    return FileResponse(path, filename=filename)


# =========================================================
# Sync export (page/bulk) - CSV/RIS/XLSX
# =========================================================


@app.get("/export/{fmt}")
async def export(
    fmt: str,
    request: Request,
    scope: str = Query("page", pattern="^(page|bulk)$"),
    bulk_limit: int = Query(BULK_EXPORT_DEFAULT, ge=1, le=EXPORT_HARD_CAP),
):

    params = dict(request.query_params)

    export_params = build_export_request_params(
        query_params=params,
        fmt=fmt,
        scope=scope,
        bulk_limit=bulk_limit,
        normalize_sort=normalize_all_sources_sort,
        normalize_mesh=_normalize_mesh,
        safe_int=_safe_int,
    )

    q = export_params.q
    source = export_params.source
    n = export_params.n
    page = export_params.page
    token = export_params.token
    snapshot_id = export_params.snapshot_id
    ui_sort = export_params.sort
    mesh = export_params.mesh
    year_min = export_params.year_min
    year_max = export_params.year_max
    has_abstract = export_params.has_abstract
    mesh_mode = export_params.mesh_mode

    if source in {"europe_pmc", "pubmed"}:
        capabilities = get_search_mode_capabilities(source)

        if ui_sort not in capabilities.supported_sorts:
            ui_sort = "relevance"

    pubmed_sort = all_sources_pubmed_sort(ui_sort)
    openalex_sort = all_sources_openalex_sort(ui_sort)
    epmc_sort = ui_sort
    ss_mode, ss_api_sort = all_sources_semantic_scholar_sort_mode(ui_sort)

    year_min_i = _safe_int(year_min, None)
    year_max_i = _safe_int(year_max, None)

    try:
        bulk_limit = validate_export_request_params(
            export_params,
            allowed_sources=ALLOWED_SOURCES,
            export_hard_cap=EXPORT_HARD_CAP,
            safe_int=_safe_int,
        )

    except ValueError as e:
        message = str(e)
        if message == "Query is empty":
            raise HTTPException(400, message)
        raise HTTPException(422, message)

    redis = getattr(request.app.state, "redis", None)

    papers: list[Paper] = []

    # ALL SOURCES
    if source == "all":
        if scope == "bulk":
            raise HTTPException(
                status_code=400,
                detail="All-sources bulk export is only available via async export job.",
            )

        result = await build_all_source_results(
            q=q,
            sort=ui_sort,
            limit=None,
            page=page,
            n=n,
            year_min=year_min_i,
            year_max=year_max_i,
            has_abstract=has_abstract,
            mesh=mesh,
            mesh_mode=mesh_mode,
            redis=redis,
            snapshot_id=snapshot_id,
        )

        papers = result["papers"]

    # OPENALEX
    elif source == "openalex":
        if scope == "bulk":
            cache_key = make_cache_key(
                "export:openalex:bulk",
                {
                    "q": q,
                    "limit": bulk_limit,
                    "sort": ui_sort,
                    "year_min": year_min,
                    "year_max": year_max,
                    "has_abstract": bool(has_abstract),
                },
            )
            cached = await cache_get_json(redis, cache_key) if redis else None
            if cached:
                papers = [Paper.from_dict(d) for d in cached if isinstance(d, dict)]
            else:
                # bulk helper not included here; keep existing in your project if you have it
                out: list[Paper] = []
                page_size = min(200, bulk_limit)
                page_i = 1
                while len(out) < bulk_limit:
                    need = page_size
                    try:
                        batch, _total = await _run_sync(
                            openalex_search,
                            q,
                            page=page_i,
                            n=need,
                            sort=openalex_sort,
                            year_min=_safe_int(year_min, None),
                            year_max=_safe_int(year_max, None),
                            has_abstract=bool(has_abstract),
                        )
                    except OpenAlexTemporaryError as exc:
                        logger.warning(
                            "OPENALEX EXPORT temporary bulk failure "
                            "q=%r page=%s error=%s",
                            q,
                            page_i,
                            exc,
                        )
                        raise HTTPException(
                            status_code=503,
                            detail=(
                                "OpenAlex export temporarily unavailable. "
                                "Please try again later."
                            ),
                        ) from exc
                    if not batch:
                        break
                    out.extend(batch)
                    page_i += 1
                papers = out[:bulk_limit]
                if redis:
                    await cache_set_json(
                        redis, cache_key, [p.to_dict() for p in papers], 900
                    )
        else:
            search_cache_key = make_cache_key(
                "cache:openalex:page",
                {
                    "q": q,
                    "page": page,
                    "n": max(1, int(n)),
                    "sort": ui_sort,
                    "year_min": _safe_int(year_min, None),
                    "year_max": _safe_int(year_max, None),
                    "has_abstract": bool(has_abstract),
                },
            )

            search_cached = (
                await cache_get_json(redis, search_cache_key)
                if redis
                else None
            )

            cache_key = make_cache_key(
                "export:openalex:page",
                {
                    "q": q,
                    "page": page,
                    "n": n,
                    "sort": ui_sort,
                    "year_min": year_min,
                    "year_max": year_max,
                    "has_abstract": bool(has_abstract),
                },
            )

            if (
                isinstance(search_cached, dict)
                and isinstance(search_cached.get("papers"), list)
            ):
                papers = [
                    Paper.from_dict(d)
                    for d in search_cached["papers"]
                    if isinstance(d, dict)
                ][:max(1, int(n))]

                logger.info(
                    "OPENALEX EXPORT search cache hit "
                    "q=%r page=%s records=%s",
                    q,
                    page,
                    len(papers),
                )

            else:
                cached = (
                    await cache_get_json(redis, cache_key)
                    if redis
                    else None
                )

                if cached:
                    papers = [
                        Paper.from_dict(d)
                        for d in cached
                        if isinstance(d, dict)
                    ]
                else:
                    try:
                        papers, _ = await _run_sync(
                            openalex_search,
                            q,
                            page=page,
                            n=n,
                            sort=openalex_sort,
                            year_min=_safe_int(year_min, None),
                            year_max=_safe_int(year_max, None),
                            has_abstract=bool(has_abstract),
                        )
                    except OpenAlexTemporaryError as exc:
                        logger.warning(
                            "OPENALEX EXPORT temporary page failure "
                            "q=%r page=%s error=%s",
                            q,
                            page,
                            exc,
                        )
                        raise HTTPException(
                            status_code=503,
                            detail=(
                                "OpenAlex export temporarily unavailable. "
                                "Please try again later."
                            ),
                        ) from exc

                    papers = papers or []

                    if redis:
                        await cache_set_json(
                            redis,
                            cache_key,
                            [p.to_dict() for p in papers],
                            600,
                        )

    # PUBMED
    elif source == "pubmed":
        if scope == "bulk":
            cache_key = make_cache_key(
                "export:pubmed:bulk",
                {
                    "q": q,
                    "limit": bulk_limit,
                    "sort": ui_sort,
                    "year_min": year_min,
                    "year_max": year_max,
                    "has_abstract": has_abstract,
                    "mesh": mesh,
                    "mesh_mode": mesh_mode,
                },
            )
            cached = await cache_get_json(redis, cache_key) if redis else None
            if cached:
                papers = [Paper.from_dict(d) for d in cached if isinstance(d, dict)]
            else:
                term = build_pubmed_term(
                    q,
                    year_min=_safe_int(year_min, None),
                    year_max=_safe_int(year_max, None),
                    has_abstract=has_abstract,
                    mesh=mesh,
                    mesh_mode=mesh_mode,
                )
                if not term:
                    papers = []
                else:
                    out: list[Paper] = []
                    retstart = 0
                    while (
                        len(out) < bulk_limit and retstart < PUBMED_MAX_PAGEABLE_RESULTS
                    ):
                        want = min(
                            1000,
                            bulk_limit - len(out),
                            PUBMED_MAX_PAGEABLE_RESULTS - retstart,
                        )
                        res = await pubmed_search_page(
                            term,
                            max_results=want,
                            retstart=retstart,
                            sort=pubmed_sort,
                            api_key=NCBI_API_KEY,
                            tool=TOOL_NAME,
                            email=CONTACT_EMAIL,
                        )
                        if not res.pmids:
                            break
                        fetched = await pubmed_fetch_details(
                            res.pmids,
                            api_key=NCBI_API_KEY,
                            tool=TOOL_NAME,
                            email=CONTACT_EMAIL,
                        )
                        out.extend(fetched or [])
                        retstart += want
                    papers = out[:bulk_limit]
                if redis:
                    await cache_set_json(
                        redis, cache_key, [p.to_dict() for p in papers], 900
                    )
        else:
            if snapshot_id:
                signature = pubmed_snapshot_signature(
                    q=q,
                    sort=ui_sort,
                    page=page,
                    n=n,
                    year_min=year_min_i,
                    year_max=year_max_i,
                    has_abstract=bool(has_abstract),
                    mesh=mesh,
                    mesh_mode=mesh_mode,
                )

                snapshot_papers = await load_pubmed_snapshot(
                    redis,
                    snapshot_id=snapshot_id,
                    request_signature=signature,
                )

                if snapshot_papers is None:
                    raise HTTPException(
                        status_code=410,
                        detail="PubMed snapshot expired or invalid. Run the search again.",
                    )

                papers = [
                    Paper.from_dict(item)
                    for item in snapshot_papers
                ]

            else:
                term = build_pubmed_term(
                    q,
                    year_min=year_min_i,
                    year_max=year_max_i,
                    has_abstract=has_abstract,
                    mesh=mesh,
                    mesh_mode=mesh_mode,
                )
                if not term:
                    raise HTTPException(400, "Query invalid")

                retstart = (page - 1) * n
                if retstart >= PUBMED_MAX_PAGEABLE_RESULTS:
                    papers = []
                else:
                    cache_key = make_cache_key(
                        "export:pubmed:page",
                        {
                            "q": q,
                            "page": page,
                            "n": n,
                            "sort": ui_sort,
                            "year_min": year_min,
                            "year_max": year_max,
                            "has_abstract": has_abstract,
                            "mesh": mesh,
                            "mesh_mode": mesh_mode,
                        },
                    )
                    cached = await cache_get_json(redis, cache_key) if redis else None
                    if cached:
                        papers = [Paper.from_dict(d) for d in cached if isinstance(d, dict)]
                    else:
                        res = await pubmed_search_page(
                            term,
                            max_results=n,
                            retstart=retstart,
                            sort=pubmed_sort,
                            api_key=NCBI_API_KEY,
                            tool=TOOL_NAME,
                            email=CONTACT_EMAIL,
                        )
                        papers = await pubmed_fetch_details(
                            res.pmids,
                            api_key=NCBI_API_KEY,
                            tool=TOOL_NAME,
                            email=CONTACT_EMAIL,
                        )
                        papers = papers or []
                        if redis:
                            await cache_set_json(
                                redis, cache_key, [p.to_dict() for p in papers], 600
                            )


    # EUROPE PMC
    elif source == "europe_pmc":
        try:
            if scope == "bulk":
                cache_key = make_cache_key(
                    "export:epmc:bulk",
                    {
                        "q": q,
                        "limit": bulk_limit,
                        "sort": ui_sort,
                        "year_min": year_min,
                        "year_max": year_max,
                        "has_abstract": has_abstract,
                        "mesh": mesh,
                        "mesh_mode": mesh_mode,
                    },
                )
                cached = await cache_get_json(redis, cache_key) if redis else None
                if cached:
                    papers = [Paper.from_dict(d) for d in cached if isinstance(d, dict)]
                else:
                    out: list[Paper] = []
                    cursor: str | None = "*"
                    seen: set[str] = set()
                    while len(out) < bulk_limit and cursor:
                        step = min(100, bulk_limit - len(out))
                        batch, _total, nxt = await _europe_pmc_search_compat_async(
                            q,
                            n=step,
                            cursor=cursor,
                            sort=ui_sort,
                            year_min=_safe_int(year_min, None),
                            year_max=_safe_int(year_max, None),
                            has_abstract=has_abstract,
                            mesh=mesh,
                            mesh_mode=mesh_mode,
                        )
                        if not batch:
                            break
                        for p in batch:
                            pid = (getattr(p, "id", "") or "").strip()
                            if not pid or pid in seen:
                                continue
                            seen.add(pid)
                            out.append(p)
                            if len(out) >= bulk_limit:
                                break
                        cursor = nxt
                    papers = out[:bulk_limit]
                    if redis:
                        await cache_set_json(
                            redis, cache_key, [p.to_dict() for p in papers], 900
                        )
            else:
                PAGE_CAP = 100
                cursor = (params.get("cursor") or "").strip() or None
                if not cursor:
                    cursor = "*" if page == 1 else None
                if not cursor:
                    raise HTTPException(
                        400, "Europe PMC page export requires cursor for page>1."
                    )

                offset = (page - 1) * n
                cur = cursor
                remaining = offset
                while remaining > 0 and cur:
                    step = min(PAGE_CAP, remaining)
                    _batch, _total, nxt = await _europe_pmc_search_compat_async(
                        q,
                        n=step,
                        cursor=cur,
                        sort=ui_sort,
                        year_min=_safe_int(year_min, None),
                        year_max=_safe_int(year_max, None),
                        has_abstract=has_abstract,
                        mesh=mesh,
                        mesh_mode=mesh_mode,
                    )
                    if not nxt:
                        cur = None
                        break
                    cur = nxt
                    remaining -= step

                if not cur:
                    raise HTTPException(
                        502, "Europe PMC could not advance cursor to requested page."
                    )

                fetch_n = min(n, PAGE_CAP)
                ep_papers, _total, _next_cursor = await _europe_pmc_search_compat_async(
                    q,
                    n=fetch_n,
                    cursor=cur,
                    sort=ui_sort,
                    year_min=_safe_int(year_min, None),
                    year_max=_safe_int(year_max, None),
                    has_abstract=has_abstract,
                    mesh=mesh,
                    mesh_mode=mesh_mode,
                )
                papers = ep_papers or []

        except EuropePmcTemporaryError as exc:
            raise HTTPException(
                status_code=502,
                detail=(
                    "Europe PMC export failed because the search request "
                    "could not be completed. Please try again later."
                ),
            ) from exc

    # CROSSREF
    elif source == "crossref":
        try:
            if scope == "bulk":
                out: list[Paper] = []
                page_i = 1
                step = min(100, bulk_limit)

                while len(out) < bulk_limit:

                    batch, _total = await _run_sync(
                        crossref_search,
                        q,
                        page=page_i,
                        n=step,
                        sort=ui_sort,
                        year_min=year_min_i,
                        year_max=year_max_i,
                        has_abstract=bool(has_abstract),
                    )

                    if not batch:
                        break

                    if has_abstract:
                        out.extend(p for p in batch if p.abstract)
                    else:
                        out.extend(batch)

                    if len(batch) < step:
                        break

                    if page_i * step >= min(
                        _total,
                        get_required_result_window("crossref"),
                    ):
                        break

                    page_i += 1

                papers = out[:bulk_limit]

            else:
                search_cache_key = make_cache_key(
                    "cache:crossref:page",
                    {
                        "q": q,
                        "page": max(1, int(page)),
                        "n": max(1, int(n)),
                        "sort": ui_sort,
                        "year_min": year_min_i,
                        "year_max": year_max_i,
                        "has_abstract": bool(has_abstract),
                    },
                )

                search_cached = (
                    await cache_get_json(redis, search_cache_key)
                    if redis
                    else None
                )

                if (
                    isinstance(search_cached, dict)
                    and isinstance(search_cached.get("papers"), list)
                ):
                    papers = [
                        Paper.from_dict(d)
                        for d in search_cached["papers"]
                        if isinstance(d, dict)
                    ][:max(1, int(n))]

                    logger.info(
                        "CROSSREF EXPORT search cache hit q=%r page=%s records=%s",
                        q,
                        page,
                        len(papers),
                    )

                else:
                    papers, _total = await _run_sync(
                        crossref_search,
                        q,
                        page=page,
                        n=n,
                        sort=ui_sort,
                        year_min=year_min_i,
                        year_max=year_max_i,
                        has_abstract=bool(has_abstract),
                    )

                    papers = papers or []

                if has_abstract:
                    papers = [
                        p for p in papers if p.abstract
                    ]

        except CrossrefSearchError as exc:

            logger.warning(
                "CROSSREF EXPORT failure q=%r scope=%s error=%s",
                q,
                scope,
                exc,
            )

            raise HTTPException(
                status_code=502,
                detail=(
                    "Crossref export failed because the search "
                    "request could not be completed. "
                    "Please try again later."
                ),
            ) from exc

    # DOAJ
    elif source == "doaj":
        has_abstract_flag = str(has_abstract).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

        if scope == "bulk":
            raise HTTPException(
                status_code=400,
                detail="DOAJ bulk export is only available via async export job.",
            )

        papers, _total = await _run_sync(
            doaj_search,
            q,
            page=page,
            n=n,
            year_min=year_min_i,
            year_max=year_max_i,
            has_abstract=has_abstract_flag,
        )
        papers = papers or []

        if has_abstract_flag:
            papers = [
                p for p in papers
                if p.abstract and p.abstract.strip()
            ]

    # SEMANTIC SCHOLAR
    elif source == "semantic_scholar":
        has_abstract_flag = str(has_abstract).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

        relevance_limit = get_required_result_window(
            "semantic_scholar", "relevance"
        )

        if (
            scope == "bulk"
            and ss_mode == "relevance"
            and bulk_limit > relevance_limit
        ):

            raise HTTPException(
                status_code=422,
                detail=(
                    f"Semantic Scholar relevance export is limited to the first "
                    f"{relevance_limit} results. "
                    "Use Most recent first or Oldest first for larger exports."
                ),
            )

        try:
            if ss_mode == "bulk":
                if scope == "bulk":
                    cache_key = make_cache_key(
                        "export:semantic_scholar:bulk:v2",
                        {
                            "q": q,
                            "limit": bulk_limit,
                            "mode": ss_mode,
                            "sort": ss_api_sort,
                            "year_min": year_min_i,
                            "year_max": year_max_i,
                            "has_abstract": has_abstract_flag,
                        },
                    )
                    cached = await cache_get_json(redis, cache_key) if redis else None
                    if cached:
                        papers = [
                            Paper.from_dict(d) for d in cached if isinstance(d, dict)
                        ]
                    else:
                        out: list[Paper] = []
                        token: str | None = None
                        seen_tokens: set[str | None] = set()

                        while len(out) < bulk_limit:
                            if token in seen_tokens:
                                raise RuntimeError(
                                    "Semantic Scholar returned a repeated continuation token"
                                )
                            seen_tokens.add(token)

                            step = 1000
                            batch, _total, next_token = await _run_sync(
                                search_semantic_scholar_bulk,
                                q,
                                n=step,
                                token=token,
                                sort=ss_api_sort,
                                year_min=year_min_i,
                                year_max=year_max_i,
                                has_abstract=has_abstract_flag,
                            )

                            out.extend(batch)

                            if len(out) >= bulk_limit:
                                break

                            if not next_token:
                                break

                            token = next_token

                        papers = out[:bulk_limit]

                        if redis:
                            await cache_set_json(
                                redis,
                                cache_key,
                                [p.to_dict() for p in papers],
                                900,
                            )

                else:
                    state_id = (
                        params.get("ss_state") or ""
                    ).strip() or None

                    if not state_id:
                        raise HTTPException(
                            status_code=400,
                            detail=(
                                "Pagination state is missing. "
                                "Please start a new search."
                            ),
                        )

                    if redis is None:
                        raise HTTPException(
                            status_code=503,
                            detail="Pagination service is unavailable.",
                        )

                    try:
                        page_result = await get_chronological_page(
                            redis,
                            q=q,
                            sort=ss_api_sort,
                            year_min=year_min_i,
                            year_max=year_max_i,
                            has_abstract=has_abstract_flag,
                            page=int(page),
                            page_size=int(n),
                            ttl=SEMANTIC_SCHOLAR_CACHE_TTL_S,
                            state_id=state_id,
                            cache_only=True,
                        )
                    except SemanticScholarPaginationError as exc:
                        raise HTTPException(
                            status_code=409,
                            detail=str(exc),
                        ) from exc

                    papers = page_result.papers

            else:
                ss_year_min_i = None
                ss_year_max_i = None

                if scope == "bulk":
                    cache_key = make_cache_key(
                        "export:semantic_scholar:relevance:bulk:v2",
                        {
                            "q": q,
                            "limit": bulk_limit,
                            "mode": ss_mode,
                            "sort": ss_api_sort,
                            "year_min": ss_year_min_i,
                            "year_max": ss_year_max_i,
                            "has_abstract": has_abstract_flag,
                        },
                    )
                    cached = await cache_get_json(redis, cache_key) if redis else None
                    if cached:
                        papers = [
                            Paper.from_dict(d) for d in cached if isinstance(d, dict)
                        ]
                    else:
                        async def fetch_relevance_page(
                            page_i: int,
                            page_size: int,
                        ) -> tuple[list[Paper], int]:
                            return await _run_sync(
                                search_semantic_scholar,
                                q,
                                page=page_i,
                                n=page_size,
                                year_min=ss_year_min_i,
                                year_max=ss_year_max_i,
                                has_abstract=has_abstract_flag,
                            )

                        papers = await collect_semantic_scholar_relevance(
                            limit=bulk_limit,
                            fetch_page=fetch_relevance_page,
                        )

                        if redis:
                            await cache_set_json(
                                redis,
                                cache_key,
                                [p.to_dict() for p in papers],
                                900,
                            )

                else:
                    cache_key = make_cache_key(
                        "export:semantic_scholar:page",
                        {
                            "q": q,
                            "page": page,
                            "n": n,
                            "mode": ss_mode,
                            "sort": ss_api_sort,
                            "year_min": ss_year_min_i,
                            "year_max": ss_year_max_i,
                            "has_abstract": has_abstract_flag,
                        },
                    )
                    cached = await cache_get_json(redis, cache_key) if redis else None
                    if cached:
                        papers = [
                            Paper.from_dict(d) for d in cached if isinstance(d, dict)
                        ]
                    else:
                        papers, _ = await _run_sync(
                            search_semantic_scholar,
                            q,
                            page=page,
                            n=n,
                            year_min=ss_year_min_i,
                            year_max=ss_year_max_i,
                            has_abstract=has_abstract_flag,
                        )
                        papers = papers or []

                        if redis:
                            await cache_set_json(
                                redis,
                                cache_key,
                                [p.to_dict() for p in papers],
                                600,
                            )

        except SemanticScholarError as e:
            raise HTTPException(
                status_code=503,
                detail=str(e),
            ) from e

    if fmt == "csv":
        content = _papers_to_csv(papers)
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="litsearch.csv"'},
        )

    elif fmt == "ris":
        from app.core.ris_export import papers_to_ris
        content = papers_to_ris(papers)
        return Response(
            content=content,
            media_type="application/x-research-info-systems",
            headers={"Content-Disposition": 'attachment; filename="litsearch.ris"'},
        )

    elif fmt == "xlsx":
        content = _papers_to_xlsx_bytes(papers)
        return StreamingResponse(
            io.BytesIO(content),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="litsearch.xlsx"'},
        )

    else:
        raise HTTPException(400, "Unsupported format")

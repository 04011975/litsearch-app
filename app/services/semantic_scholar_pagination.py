from app.models.paper import Paper

from dataclasses import dataclass

import json
from uuid import uuid4

from redis.asyncio import Redis

from hashlib import sha256

from starlette.concurrency import run_in_threadpool

from app.connectors.semantic_scholar import search_semantic_scholar_bulk

SEMANTIC_SCHOLAR_BATCH_SIZE = 1000

class SemanticScholarPaginationError(RuntimeError):
    """Raised when a chronological pagination session cannot be continued."""

def build_request_signature(
    *,
    q: str,
    sort: str,
    year_min: int | None,
    year_max: int | None,
    has_abstract: bool,
) -> str:
    payload = {
        "q": q.strip(),
        "sort": sort,
        "year_min": year_min,
        "year_max": year_max,
        "has_abstract": has_abstract,
    }

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return sha256(serialized.encode("utf-8")).hexdigest()


@dataclass
class SemanticScholarBatch:
    papers: list[Paper]
    total_count: int | None
    next_token: str | None
    requested_token: str | None = None

    def to_dict(self) -> dict:
        return {
            "papers": [paper.to_dict() for paper in self.papers],
            "total_count": self.total_count,
            "next_token": self.next_token,
            "requested_token": self.requested_token,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SemanticScholarBatch":
        return cls(
            papers=[
                Paper.from_dict(item)
                for item in data["papers"]
            ],
            total_count=data["total_count"],
            next_token=data["next_token"],
            requested_token=data.get("requested_token"),
        )

@dataclass(frozen=True)
class SemanticScholarPageState:
    batch_id: str | None
    offset: int
    page: int
    page_size: int
    previous_state_id: str | None = None
    pending_token: str | None = None
    initial_batch_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "batch_id": self.batch_id,
            "offset": self.offset,
            "page": self.page,
            "page_size": self.page_size,
            "previous_state_id": self.previous_state_id,
            "pending_token": self.pending_token,
            "initial_batch_id": self.initial_batch_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SemanticScholarPageState":
        return cls(
            batch_id=data["batch_id"],
            offset=int(data["offset"]),
            page=int(data["page"]),
            page_size=int(data["page_size"]),
            previous_state_id=data.get("previous_state_id"),
            pending_token=data.get("pending_token"),
            initial_batch_id=data.get("initial_batch_id"),
        )

@dataclass
class SemanticScholarPageResult:
    papers: list[Paper]
    total_count: int | None
    state_id: str
    previous_state_id: str | None
    next_state_id: str | None

def slice_batch(
    papers: list[Paper],
    *,
    offset: int,
    page_size: int,
) -> tuple[list[Paper], int, bool]:
    """Select records from a batch without skipping remaining records."""

    if offset < 0 or offset > len(papers):
        raise ValueError("Invalid batch offset")

    if page_size < 1:
        raise ValueError("Page size must be positive")

    end = min(offset + page_size, len(papers))

    page_papers = papers[offset:end]
    batch_exhausted = end >= len(papers)

    return page_papers, end, batch_exhausted


def batch_cache_key(batch_id: str) -> str:
    return f"semantic_scholar:pagination:v1:batch:{batch_id}"


def build_session_batch_id(
    *,
    initial_batch_id: str,
    token: str,
) -> str:
    payload = json.dumps(
        {
            "initial_batch_id": initial_batch_id,
            "token": token,
        },
        sort_keys=True,
        separators=(",", ":"),
    )

    return sha256(payload.encode("utf-8")).hexdigest()


async def store_batch(
    redis: Redis,
    *,
    batch: SemanticScholarBatch,
    request_signature: str,
    ttl: int,
    batch_id: str | None = None,
) -> str:
    batch_id = batch_id or uuid4().hex

    payload = {
        "request_signature": request_signature,
        "batch": batch.to_dict(),
    }

    stored = await redis.set(
        batch_cache_key(batch_id),
        json.dumps(payload),
        ex=ttl,
        nx=True,
    )

    if not stored:
        existing_batch = await load_batch(
            redis,
            batch_id=batch_id,
            request_signature=request_signature,
        )

        if existing_batch is None:
            raise SemanticScholarPaginationError(
                "Existing pagination batch is invalid or expired."
            )

    return batch_id


async def load_batch(
    redis: Redis,
    *,
    batch_id: str,
    request_signature: str,
) -> SemanticScholarBatch | None:
    raw = await redis.get(batch_cache_key(batch_id))

    if raw is None:
        return None

    try:
        payload = json.loads(raw)

        if payload["request_signature"] != request_signature:
            return None

        return SemanticScholarBatch.from_dict(payload["batch"])

    except (ValueError, TypeError, KeyError):
        return None


def page_state_cache_key(state_id: str) -> str:
    return f"semantic_scholar:pagination:v1:state:{state_id}"


async def store_page_state(
    redis: Redis,
    *,
    state: SemanticScholarPageState,
    request_signature: str,
    ttl: int,
) -> str:
    state_id = uuid4().hex

    payload = {
        "request_signature": request_signature,
        "state": state.to_dict(),
    }

    await redis.set(
        page_state_cache_key(state_id),
        json.dumps(payload),
        ex=ttl,
    )

    return state_id


async def load_page_state(
    redis: Redis,
    *,
    state_id: str,
    request_signature: str,
) -> SemanticScholarPageState | None:
    raw = await redis.get(page_state_cache_key(state_id))

    if raw is None:
        return None

    try:
        payload = json.loads(raw)

        if payload["request_signature"] != request_signature:
            return None

        return SemanticScholarPageState.from_dict(payload["state"])

    except (ValueError, TypeError, KeyError):
        return None


async def load_initial_batch(
    redis: Redis,
    *,
    state_id: str,
    request_signature: str,
) -> tuple[str, SemanticScholarBatch]:
    state = await load_page_state(
        redis,
        state_id=state_id,
        request_signature=request_signature,
    )

    if state is None or not state.initial_batch_id:
        raise SemanticScholarPaginationError(
            "Pagination session has expired or is invalid. "
            "Please start a new search."
        )

    batch_id = state.initial_batch_id

    batch = await load_batch(
        redis,
        batch_id=batch_id,
        request_signature=request_signature,
    )

    if batch is None:
        raise SemanticScholarPaginationError(
            "Initial pagination batch has expired. "
            "Please start a new search."
        )

    if batch.requested_token is not None:
        raise SemanticScholarPaginationError(
            "Invalid initial pagination batch."
        )

    return batch_id, batch


def validate_page_state(
    state: SemanticScholarPageState,
    batch: SemanticScholarBatch,
    *,
    page: int,
    page_size: int,
) -> None:
    if page < 1:
        raise ValueError("Invalid page number")

    if page_size < 1:
        raise ValueError("Invalid page size")

    if state.page != page:
        raise ValueError("Page number does not match pagination state")

    if state.page_size != page_size:
        raise ValueError("Page size does not match pagination state")

    if state.offset < 0 or state.offset > len(batch.papers):
        raise ValueError("Invalid batch offset")

    if state.offset == len(batch.papers) and batch.papers:
        raise ValueError("Pagination state points to an exhausted batch")


async def fetch_batch(
    *,
    q: str,
    sort: str,
    year_min: int | None,
    year_max: int | None,
    has_abstract: bool,
    token: str | None = None,
) -> SemanticScholarBatch:
    papers, total_count, next_token = await run_in_threadpool(
        search_semantic_scholar_bulk,
        q,
        n=SEMANTIC_SCHOLAR_BATCH_SIZE,
        token=token,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
    )

    if token is not None and next_token == token:
        raise SemanticScholarPaginationError(
            "Semantic Scholar returned a repeated pagination token. "
            "Please try again later."
        )

    return SemanticScholarBatch(
        papers=papers or [],
        total_count=total_count,
        next_token=next_token,
        requested_token=token,
    )


async def fetch_and_store_batch(
    redis: Redis,
    *,
    q: str,
    sort: str,
    year_min: int | None,
    year_max: int | None,
    has_abstract: bool,
    request_signature: str,
    ttl: int,
    token: str | None = None,
    initial_batch_id: str | None = None,
) -> tuple[str, SemanticScholarBatch]:
    batch_id: str | None = None

    if initial_batch_id is not None:
        initial_batch = await load_batch(
            redis,
            batch_id=initial_batch_id,
            request_signature=request_signature,
        )

        if initial_batch is None:
            raise SemanticScholarPaginationError(
                "Pagination session has expired or is invalid. "
                "Please start a new search."
            )

        if token is not None:
            batch_id = build_session_batch_id(
                initial_batch_id=initial_batch_id,
                token=token,
            )

            cached_batch = await load_batch(
                redis,
                batch_id=batch_id,
                request_signature=request_signature,
            )

            if cached_batch is not None:
                return batch_id, cached_batch

    batch = await fetch_batch(
        q=q,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        token=token,
    )

    if initial_batch_id is not None:
        initial_batch = await load_batch(
            redis,
            batch_id=initial_batch_id,
            request_signature=request_signature,
        )

        if initial_batch is None:
            raise SemanticScholarPaginationError(
                "Pagination session expired during batch retrieval. "
                "Please start a new search."
            )

    batch_id = await store_batch(
        redis,
        batch=batch,
        request_signature=request_signature,
        ttl=ttl,
        batch_id=batch_id,
    )

    stored_batch = await load_batch(
        redis,
        batch_id=batch_id,
        request_signature=request_signature,
    )

    if stored_batch is None:
        raise SemanticScholarPaginationError(
            "Stored pagination batch is unavailable."
        )

    return batch_id, stored_batch


async def update_page_state(
    redis: Redis,
    *,
    state_id: str,
    state: SemanticScholarPageState,
    request_signature: str,
    ttl: int,
) -> None:
    payload = {
        "request_signature": request_signature,
        "state": state.to_dict(),
    }

    updated = await redis.set(
        page_state_cache_key(state_id),
        json.dumps(payload),
        ex=ttl,
        xx=True,
    )

    if not updated:
        raise SemanticScholarPaginationError(
            "Pagination session has expired. Please start a new search."
        )


async def resolve_page_state(
    redis: Redis,
    *,
    state_id: str,
    request_signature: str,
    q: str,
    sort: str,
    year_min: int | None,
    year_max: int | None,
    has_abstract: bool,
    page: int,
    page_size: int,
    ttl: int,
) -> tuple[SemanticScholarPageState, SemanticScholarBatch]:
    state = await load_page_state(
        redis,
        state_id=state_id,
        request_signature=request_signature,
    )

    if state is None:
        raise SemanticScholarPaginationError(
            "Pagination session has expired or is invalid. "
            "Please start a new search."
        )

    if (
        page < 1
        or page_size < 1
        or state.page != page
        or state.page_size != page_size
        or state.offset < 0
    ):
        raise SemanticScholarPaginationError(
            "Invalid pagination state. Please start a new search."
        )

    if state.batch_id is not None:
        batch = await load_batch(
            redis,
            batch_id=state.batch_id,
            request_signature=request_signature,
        )

        if batch is None:
            raise SemanticScholarPaginationError(
                "Pagination batch has expired. "
                "Please start a new search."
            )

    elif state.pending_token and state.offset == 0:
        batch_id, batch = await fetch_and_store_batch(
            redis,
            q=q,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            request_signature=request_signature,
            ttl=ttl,
            token=state.pending_token,
            initial_batch_id=state.initial_batch_id,
        )

        state = SemanticScholarPageState(
            batch_id=batch_id,
            offset=0,
            page=state.page,
            page_size=state.page_size,
            previous_state_id=state.previous_state_id,
            pending_token=None,
            initial_batch_id=state.initial_batch_id,
        )

        await update_page_state(
            redis,
            state_id=state_id,
            state=state,
            request_signature=request_signature,
            ttl=ttl,
        )

    else:
        raise SemanticScholarPaginationError(
            "Invalid pagination state. Please start a new search."
        )

    try:
        validate_page_state(
            state,
            batch,
            page=page,
            page_size=page_size,
        )
    except ValueError as exc:
        raise SemanticScholarPaginationError(
            "Invalid pagination state. Please start a new search."
        ) from exc

    return state, batch


async def initialize_pagination(
    redis: Redis,
    *,
    q: str,
    sort: str,
    year_min: int | None,
    year_max: int | None,
    has_abstract: bool,
    page_size: int,
    request_signature: str,
    ttl: int,
) -> tuple[str, SemanticScholarPageState, SemanticScholarBatch]:
    if page_size < 1:
        raise SemanticScholarPaginationError(
            "Invalid page size."
        )

    batch_id, batch = await fetch_and_store_batch(
        redis,
        q=q,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
        request_signature=request_signature,
        ttl=ttl,
        token=None,
    )

    state = SemanticScholarPageState(
        batch_id=batch_id,
        offset=0,
        page=1,
        page_size=page_size,
        previous_state_id=None,
        pending_token=None,
        initial_batch_id=batch_id,
    )

    state_id = await store_page_state(
        redis,
        state=state,
        request_signature=request_signature,
        ttl=ttl,
    )

    return state_id, state, batch


async def collect_page_papers(
    redis: Redis,
    *,
    state: SemanticScholarPageState,
    batch: SemanticScholarBatch,
    q: str,
    sort: str,
    year_min: int | None,
    year_max: int | None,
    has_abstract: bool,
    request_signature: str,
    ttl: int,
    initial_batch_id: str | None = None,
) -> tuple[list[Paper], str, SemanticScholarBatch, int]:
    if state.batch_id is None:
        raise SemanticScholarPaginationError(
            "Pagination batch is missing."
        )

    papers: list[Paper] = []
    batch_id = state.batch_id
    offset = state.offset

    seen_tokens: set[str] = set()

    if batch.requested_token:
        seen_tokens.add(batch.requested_token)

    while len(papers) < state.page_size:
        remaining = state.page_size - len(papers)

        selected, offset, exhausted = slice_batch(
            batch.papers,
            offset=offset,
            page_size=remaining,
        )

        papers.extend(selected)

        if len(papers) >= state.page_size:
            break

        if not exhausted or not batch.next_token:
            break

        token = batch.next_token

        if token in seen_tokens:
            raise SemanticScholarPaginationError(
                "Semantic Scholar returned a repeated pagination token."
            )

        seen_tokens.add(token)

        if len(seen_tokens) > 20:
            raise SemanticScholarPaginationError(
                "Too many API batches required to complete the page. "
                "Please refine your search."
            )

        batch_id, batch = await fetch_and_store_batch(
            redis,
            q=q,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            request_signature=request_signature,
            ttl=ttl,
            token=token,
            initial_batch_id=initial_batch_id,
        )

        offset = 0

    return papers, batch_id, batch, offset


def page_result_cache_key(state_id: str) -> str:
    return f"semantic_scholar:pagination:v1:result:{state_id}"


async def store_page_result(
    redis: Redis,
    *,
    result: SemanticScholarPageResult,
    request_signature: str,
    ttl: int,
) -> None:
    payload = {
        "request_signature": request_signature,
        "papers": [paper.to_dict() for paper in result.papers],
        "total_count": result.total_count,
        "state_id": result.state_id,
        "previous_state_id": result.previous_state_id,
        "next_state_id": result.next_state_id,
    }

    await redis.set(
        page_result_cache_key(result.state_id),
        json.dumps(payload),
        ex=ttl,
    )


async def load_page_result(
    redis: Redis,
    *,
    state_id: str,
    request_signature: str,
) -> SemanticScholarPageResult | None:
    raw = await redis.get(page_result_cache_key(state_id))

    if raw is None:
        return None

    try:
        payload = json.loads(raw)

        if payload["request_signature"] != request_signature:
            return None

        if payload["state_id"] != state_id:
            return None

        return SemanticScholarPageResult(
            papers=[
                Paper.from_dict(item)
                for item in payload["papers"]
            ],
            total_count=payload["total_count"],
            state_id=payload["state_id"],
            previous_state_id=payload["previous_state_id"],
            next_state_id=payload["next_state_id"],
        )

    except (ValueError, TypeError, KeyError):
        return None


async def create_next_page_state(
    redis: Redis,
    *,
    current_state_id: str,
    current_state: SemanticScholarPageState,
    batch_id: str,
    batch: SemanticScholarBatch,
    offset: int,
    request_signature: str,
    ttl: int,
) -> str | None:
    if offset < 0 or offset > len(batch.papers):
        raise SemanticScholarPaginationError(
            "Invalid next page offset."
        )

    if offset < len(batch.papers):
        next_state = SemanticScholarPageState(
            batch_id=batch_id,
            offset=offset,
            page=current_state.page + 1,
            page_size=current_state.page_size,
            previous_state_id=current_state_id,
            pending_token=None,
            initial_batch_id=current_state.initial_batch_id,
        )

    elif batch.next_token:
        next_state = SemanticScholarPageState(
            batch_id=None,
            offset=0,
            page=current_state.page + 1,
            page_size=current_state.page_size,
            previous_state_id=current_state_id,
            pending_token=batch.next_token,
            initial_batch_id=current_state.initial_batch_id,
        )

    else:
        return None
    return await store_page_state(
        redis,
        state=next_state,
        request_signature=request_signature,
        ttl=ttl,
    )


async def get_chronological_page(
    redis: Redis,
    *,
    q: str,
    sort: str,
    year_min: int | None,
    year_max: int | None,
    has_abstract: bool,
    page: int,
    page_size: int,
    ttl: int,
    state_id: str | None = None,
    cache_only: bool = False,
) -> SemanticScholarPageResult:
    if page < 1 or page_size < 1 or ttl < 1:
        raise SemanticScholarPaginationError(
            "Invalid pagination parameters."
        )

    request_signature = build_request_signature(
        q=q,
        sort=sort,
        year_min=year_min,
        year_max=year_max,
        has_abstract=has_abstract,
    )

    if cache_only:
        if state_id is None:
            raise SemanticScholarPaginationError(
                "Pagination state is missing. Please start a new search."
            )

        stored_state = await load_page_state(
            redis,
            state_id=state_id,
            request_signature=request_signature,
        )

        if (
            stored_state is None
            or stored_state.page != page
            or stored_state.page_size != page_size
        ):
            raise SemanticScholarPaginationError(
                "Pagination session has expired or is invalid. "
                "Please start a new search."
            )

        cached_result = await load_page_result(
            redis,
            state_id=state_id,
            request_signature=request_signature,
        )

        if cached_result is None:
            raise SemanticScholarPaginationError(
                "The stored page result has expired. "
                "Please start a new search."
            )

        return cached_result

    if state_id is None:
        if page != 1:
            raise SemanticScholarPaginationError(
                "Pagination state is missing. "
                "Please start a new search."
            )

        state_id, state, batch = await initialize_pagination(
            redis,
            q=q,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            page_size=page_size,
            request_signature=request_signature,
            ttl=ttl,
        )

    else:
        stored_state = await load_page_state(
            redis,
            state_id=state_id,
            request_signature=request_signature,
        )

        if (
            stored_state is None
            or stored_state.page != page
            or stored_state.page_size != page_size
        ):
            raise SemanticScholarPaginationError(
                "Pagination session has expired or is invalid. "
                "Please start a new search."
            )

        cached_result = await load_page_result(
            redis,
            state_id=state_id,
            request_signature=request_signature,
        )

        if cached_result is not None:
            return cached_result

        state, batch = await resolve_page_state(
            redis,
            state_id=state_id,
            request_signature=request_signature,
            q=q,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            page=page,
            page_size=page_size,
            ttl=ttl,
        )

    total_count = batch.total_count

    papers, batch_id, final_batch, offset = (
        await collect_page_papers(
            redis,
            state=state,
            batch=batch,
            q=q,
            sort=sort,
            year_min=year_min,
            year_max=year_max,
            has_abstract=has_abstract,
            request_signature=request_signature,
            ttl=ttl,
            initial_batch_id=state.initial_batch_id,
        )
    )

    next_state_id = await create_next_page_state(
        redis,
        current_state_id=state_id,
        current_state=state,
        batch_id=batch_id,
        batch=final_batch,
        offset=offset,
        request_signature=request_signature,
        ttl=ttl,
    )

    result = SemanticScholarPageResult(
        papers=papers,
        total_count=total_count,
        state_id=state_id,
        previous_state_id=state.previous_state_id,
        next_state_id=next_state_id,
    )

    await store_page_result(
        redis,
        result=result,
        request_signature=request_signature,
        ttl=ttl,
    )

    return result

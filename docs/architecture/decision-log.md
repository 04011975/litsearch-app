# Architecture Decision Log

Architecture version: v0.7.0

This document records accepted architectural decisions for LitSearch.

Existing decisions are retained for historical traceability.
Subsequent decisions supplement earlier decisions where applicable.

The decision log describes approved architectural choices and does
not introduce new development requirements.

---

## ADR-001: Centralize All Sources retrieval

Status: Accepted

Reason:
Avoid duplicated retrieval logic between UI and export paths.

Result:
Introduced build_all_source_results().

---

## ADR-002: Parallel All Sources retrieval

Status: Accepted

Reason:
Sequential retrieval caused unnecessary latency.

Result:
All source retrieval runs concurrently.

---

## ADR-003: Keep candidate limit at 2000

Status: Accepted

Reason:
Investigation showed lower limits reduce result volume without improving
warm-run latency.

Result:
ALL_SOURCES_CANDIDATE_LIMIT remains 2000.

Clarification:
The configured candidate target does not represent a strict global
upper limit on the combined candidate set.

Effective retrieval depth remains subject to connector-specific
constraints.

---

## ADR-004: Introduce export service layer

Status: Accepted

Reason:
Reduce route complexity in main.py.

Result:
Export request parsing and validation moved into export_service.py.

---

## ADR-005: Retain six primary scholarly retrieval sources

Status: Accepted

Decision:
Limit the LitSearch retrieval architecture to:

- PubMed.
- Europe PMC.
- OpenAlex.
- Semantic Scholar.
- Crossref.
- DOAJ.

Reason:
Prioritize reliability, retrieval quality, maintainability,
transparency and reproducibility over expansion of the number
of supported databases.

Result:
The existing six-source architecture is retained.

No additional scholarly retrieval source integrations are
included in the current development scope.

---

## ADR-006: Limit the supported search modes

Status: Accepted

Decision:
Support three search modes:

- Literature Search.
- Identifier Lookup (DOI, PMID and PMCID).
- Exact Title Search.

Reason:
These search modes address the primary purpose of LitSearch:
transparent and reproducible scientific literature retrieval.

Dedicated Author Search and Journal Search were evaluated and
are not required for the approved application scope.

Result:
Author Search and Journal Search remain explicitly out of scope.

Identifier Lookup requires exact identifier verification and
must not silently fall back to keyword search.

Exact Title Search retains its defined matching semantics.

---

## ADR-007: Maintain a shared canonical Paper model

Status: Accepted

Decision:
Normalize publication metadata from the six retrieval sources
into the existing shared Paper model.

Reason:
Provide a consistent internal representation of publication
metadata while accommodating differences between upstream APIs.

Result:
Search results, publication details, deduplication, metadata
merging and export workflows continue to use the shared
canonical representation.

Source provenance and available publication metadata are
preserved according to the existing normalization rules.

Missing upstream metadata is not artificially reconstructed.

---

## ADR-008: Centralize cross-source deduplication

Status: Accepted

Decision:
Apply cross-source deduplication through the existing
centralized deduplication architecture.

Reason:
Avoid inconsistent duplicate handling between search and
export workflows.

Result:
Deduplication is applied before centralized All Sources
ordering and pagination.

The existing identifier-based and bibliographic matching
strategies are retained.

Metadata merging and source provenance remain part of the
existing architecture.

Complete duplicate identification is subject to upstream
metadata quality and availability.

---

## ADR-009: Centralize connector capability declarations

Status: Accepted

Decision:
Use the connector capability registry as the authoritative
source for declared connector and search mode capabilities.

Implementation:
app/connector_capabilities.py

Reason:
Different retrieval sources support different search modes,
sorting options, filters, pagination mechanisms and result
windows.

Duplicated capability definitions can introduce inconsistencies
between search and export workflows.

Result:
Applicable search and export workflows reuse the existing
capability declarations.

Unsupported capabilities are handled according to the
established source-specific behavior.

---

## ADR-010: Retain source-specific sorting capabilities

Status: Accepted

Decision:
Preserve the following sorting capabilities:

| Source | Relevance | Most recent first | Oldest first |
| --- | --- | --- | --- |
| PubMed | Yes | Yes | No |
| Europe PMC | Yes | No | No |
| OpenAlex | Yes | Yes | Yes |
| Semantic Scholar | Yes | Yes | Yes |
| Crossref | Yes | Yes | Yes |
| DOAJ | Yes | No | No |
| All Sources | Yes | Yes | Yes |

Reason:
Sorting capabilities differ between upstream APIs.

Introducing unsupported native sorting modes or local
reordering of standalone result pages may introduce
ordering and pagination inconsistencies.

Result:
PubMed retains relevance and native most-recent-first
sorting.

PubMed oldest-first sorting is intentionally unsupported.

Europe PMC and DOAJ retain relevance-only sorting.

OpenAlex, Crossref and Semantic Scholar retain their
existing supported chronological modes.

All Sources retains centralized chronological ordering
within its retrieved candidate set.

---

## ADR-011: Preserve source-balanced All Sources relevance ordering

Status: Accepted

Decision:
Retain deterministic source-balanced interleaving for
All Sources relevance ordering.

Reason:
Upstream relevance scores are not directly comparable
across scholarly databases.

Combining source-specific scores into a single global
relevance score would introduce unsupported assumptions.

Result:
All Sources relevance ordering operates through the
existing interleaving strategy after deduplication.

The resulting order does not represent an independently
calculated global relevance ranking.

---

## ADR-012: Retain bounded All Sources retrieval

Status: Accepted

Decision:
Preserve bounded candidate retrieval rather than exhaustive
retrieval from every participating database.

Reason:
Balance retrieval depth, response time, API usage,
deduplication and operational performance.

Result:
All Sources retrieves a limited candidate set from each
participating source.

Chronological and relevance ordering are applied to the
retrieved and deduplicated candidate set.

The Literature Search interface explicitly communicates
that All Sources does not retrieve every available
matching publication.

The existing candidate target of 2000 is retained.

Related implementation commit:
6e0b92a — Clarify bounded retrieval in All Sources results.

---

## ADR-013: Preserve snapshot-based search consistency

Status: Accepted

Decision:
Retain Redis-backed All Sources snapshots and the existing
PubMed search snapshot mechanism.

Reason:
Independent upstream requests may return different
publication sets or result ordering.

Snapshots provide consistency across applicable
navigation and current-page export workflows.

Result:
All Sources pagination operates on an ordered,
deduplicated snapshot.

Supported current-page All Sources and PubMed exports
can reuse the applicable search snapshot.

Existing snapshot expiration, invalidation and error
handling mechanisms remain applicable.

Independent asynchronous bulk exports are not guaranteed
to reproduce an earlier search snapshot.

---

## ADR-014: Preserve source-specific pagination mechanisms

Status: Accepted

Decision:
Retain the pagination strategy appropriate to each
retrieval source and search mode.

Reason:
Upstream APIs expose different pagination mechanisms
and retrieval limits.

A single generic pagination approach would not accurately
represent all supported sources.

Result:
The existing page-based, cursor-based and continuation
token-based retrieval mechanisms are preserved.

Semantic Scholar relevance and chronological modes
retain their separate pagination behavior.

All Sources retains snapshot-based pagination.

Existing connector-specific result windows remain
applicable.

---

## ADR-015: Separate Semantic Scholar relevance and chronological modes

Status: Accepted

Decision:
Retain separate Semantic Scholar relevance and
chronological retrieval modes.

Reason:
Semantic Scholar retrieval modes have different search,
sorting, filtering, pagination and result window
capabilities.

Result:

Relevance mode:

- Relevance ordering.
- Offset-based pagination.
- Existing 1000-record result window.
- Abstract filtering supported.
- Standalone publication year filtering unsupported.

Chronological mode:

- Most-recent-first and oldest-first sorting.
- Continuation token-based pagination.
- Publication year filtering supported.
- Abstract filtering supported.
- Existing bulk export capabilities retained.

The shared connector interface remains available for
All Sources retrieval.

All Sources may pass publication year filters to the
Semantic Scholar connector according to its established
federated filtering behavior.

Standalone asynchronous relevance exports ignore
unsupported publication year filters.

Related implementation commits:

- 8680ce8 — Align Semantic Scholar year filters with
  search mode capabilities.
- 722248f — Fix Semantic Scholar filter propagation
  in All Sources.
- 15068e6 — Fix Semantic Scholar async relevance export
  year filter handling.

---

## ADR-016: Preserve source-specific filter semantics

Status: Accepted

Decision:
Retain native and local filtering according to the
capabilities and implementation of each retrieval source.

Reason:
Not all scholarly databases support equivalent native
filtering behavior.

Result:
Applicable year, abstract and MeSH filter parameters
are preserved across supported search and export paths.

MeSH is not exposed as a general All Sources user
interface capability.

Where local abstract filtering is required, publications
without usable abstract text are excluded.

Native upstream result counts may differ from the
number of eligible records after local filtering.

New Publication Type, Language and Open Access filters
are deferred beyond v0.7.0.

Related implementation commits:

- b83c3d3 — Fix DOAJ abstract filtering and enforce
  export candidate limits.
- 1a2cb21 — Fix Europe PMC fallback export links to
  preserve filters.

---

## ADR-017: Preserve native standalone publication ordering

Status: Accepted

Decision:
Retain native upstream result ordering for standalone
searches and exports where applicable.

Reason:
Local reordering may produce inconsistencies between
search pages, pagination and exported publication sets.

Displayed publication dates do not necessarily correspond
to the exact upstream chronological sorting date.

Result:
PubMed retains native publication date ordering without
additional local chronological reordering.

OpenAlex and Crossref retain their existing native
retrieval ordering.

Semantic Scholar chronological retrieval retains its
native continuation token ordering.

All Sources remains a separate centralized ordering
mechanism.

---

## ADR-018: Normalize publication years for All Sources sorting

Status: Accepted

Decision:
Reuse the existing shared publication year normalization
policy when determining All Sources chronological order.

Supported normalization range:

1800–2199.

Reason:
Missing, invalid or unsupported publication year values
must not produce inconsistent chronological ordering.

Result:
Records with supported sorting years are ordered according
to the requested chronological direction.

Records without a supported sorting year are placed
after records with supported sorting years in both
chronological directions.

Applicable publication date fallback behavior is preserved.

The original publication metadata is not modified solely
for sorting purposes.

The normalization range is a technical boundary and does
not establish chronological plausibility.

Related implementation commit:
4e1e8cf — Fix All Sources year normalization and
pagination boundaries.

---

## ADR-019: Isolate individual source failures

Status: Accepted

Decision:
Preserve individual source failure isolation in
All Sources retrieval.

Reason:
Temporary failure of one upstream database should not
necessarily prevent retrieval from available sources.

Result:
Where applicable, successful results from the remaining
sources are retained.

Identified source failures are communicated through
the existing warning mechanism.

Unsuccessful upstream requests must not be silently
misrepresented as successful empty result sets.

Partial federated retrieval is not presented as
exhaustive retrieval across all supported sources.

---

## ADR-020: Retain existing export formats and architecture

Status: Accepted

Decision:
Preserve the existing CSV, RIS and XLSX export formats,
export service layer and asynchronous export architecture.

Reason:
The existing export workflows provide the required
publication export functionality.

Completed validation does not justify unnecessary
serializer or retrieval architecture refactoring.

Result:
Existing source-specific export limits and collection
strategies are retained.

The existing Redis caching architecture and asynchronous
ARQ export processing remain in place.

Existing format-specific metadata representations and
fallbacks are preserved.

Current-page and bulk export schema differences remain
documented limitations.

Independent bulk retrieval is not guaranteed to match a
previous search snapshot.

---

## ADR-021: Preserve Crossref PMCID handling

Status: Accepted

Decision:
Retain pmcid=None in the Crossref connector.

Preserve the PMCID column in the existing export schema.

Do not introduce automatic Crossref PMCID enrichment
through additional Europe PMC requests.

Reason:
The existing enrichment evaluation demonstrated limited
additional PMCID coverage in the tested sample.

Additional requests would introduce export latency and
external API dependencies.

Result:
The existing Crossref connector and export schema are
preserved.

Missing PMCID metadata is accepted where it is not
provided by the existing retrieval workflow.

No additional enrichment provider is introduced.

---

## ADR-022: Retain existing export performance strategies

Status: Accepted

Decision:
Preserve the source-specific export retrieval, batching,
deduplication and caching strategies established through
the completed implementation and validation activities.

Reason:
Avoid unnecessary changes to export workflows that
have already demonstrated acceptable behavior within
the documented validation scenarios.

Result:
Existing source-specific batch sizes and retrieval
strategies are maintained.

Fixed-size pagination is retained where required to
avoid skipped or overlapping records.

Native result ordering and existing cache behavior
are preserved.

Additional optimization is not required solely because
different sources exhibit different retrieval speeds.

Observed performance depends on upstream API behavior,
cache availability and query characteristics.

---

## ADR-023: Separate retrieval from AI-assisted interpretation

Status: Accepted

Decision:
Maintain deterministic literature retrieval as a separate
architectural responsibility from future AI-assisted
interpretation.

Reason:
Scientific literature retrieval requires transparent
query construction, reproducibility, source provenance
and documented retrieval limitations.

AI-generated interpretation must not silently modify
the retrieved publication set.

Result:
The existing LitSearch retrieval architecture remains
responsible for literature identification, metadata
normalization, deduplication and export.

AI-assisted interpretation remains a future development
area outside the implemented v0.7.0 retrieval scope.

---

## ADR-024: Require commercial compliance before production deployment

Status: Accepted

Decision:
Do not enable commercial production deployment before
completion of the existing Commercial Production Gate.

Reason:
Scholarly database providers may have different API terms,
commercial usage permissions, metadata reuse restrictions,
storage requirements and attribution obligations.

Technical functionality does not independently establish
commercial usage permission.

Result:
Commercial readiness remains subject to the existing
compliance requirements for all six sources.

Both intended commercial models remain subject to review:

- SaaS subscription access.
- Paid literature search service workflows.

Security, privacy and production readiness requirements
remain applicable.

This decision does not establish that commercial
production approval has been obtained.

---

## Architectural Validation Status

The architectural decisions documented above are consistent
with the existing approved v0.7.0 development scope.

The relevant functional validation phases have been
completed within their documented validation scopes:

- Step 209 / SI-03 — Search Interface and Connector
  Capability Validation.
- Step 210 — Search and Export Consistency.

The latest application-wide non-integration regression suite:

| Validation criterion | Result |
| --- | ---: |
| Passed tests | 708 |
| Failed tests | 0 |
| Deselected integration tests | 27 |

Previously documented validation boundaries and known
limitations remain applicable.

Final release candidate validation and commercial production
approval remain outstanding.

## Related Documentation

- [Architecture Overview](README.md)
- [All Sources Behavior](all-sources-behavior.md)
- [Metadata Enrichment](metadata-enrichment.md)
- [v0.7.0 Roadmap](../roadmap/v0.7.0-roadmap.md)
- [v0.7.0 Development History](../roadmap/v0.7.0-development-history.md)
- [Provider Licensing](../provider-licensing.md)
- [API Licensing Matrix](../compliance/api-licensing-matrix.md)

---

Last updated: 28 December 2026

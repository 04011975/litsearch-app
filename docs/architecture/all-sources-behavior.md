# All Sources Behavior

Architecture version: v0.7.0

## Retrieval Model

All Sources provides federated retrieval across six primary literature
sources:

- PubMed
- Europe PMC
- OpenAlex
- Semantic Scholar
- Crossref
- DOAJ

The shared All Sources pipeline retrieves candidates from the configured
sources concurrently and isolates individual source failures so that one
unavailable source does not necessarily fail the complete federated search.

The pipeline operates on a bounded candidate pool rather than exhaustively
retrieving every record available from each upstream source.

No additional retrieval sources are included in the current architecture.

## Processing Pipeline

The central All Sources search workflow is:

1. Retrieve candidates from the participating sources.
2. Merge the source candidate sets.
3. Deduplicate records across sources.
4. Apply the requested All Sources ordering.
5. Store the ordered result set as a Redis-backed snapshot.
6. Apply pagination to the stable snapshot.

The same centralized All Sources retrieval logic is used across applicable
search and export workflows to avoid separate, diverging implementations
of federated retrieval behavior.

Snapshot creation and reuse depend on the specific search or export
workflow.

## Bounded Candidate Retrieval

All Sources is designed for bounded, non-exhaustive federated retrieval.

The default configured candidate target is:

`ALL_SOURCES_CANDIDATE_LIMIT = 2000`

The effective retrieval depth may differ between sources because of:

- Connector-specific retrieval limits.
- Source-specific pagination mechanisms.
- Upstream API result windows.
- Available matching publications.
- Selected search filters.
- Upstream API availability.

The configured candidate target does not represent a strict global upper
limit on the combined candidate set.

The combined candidate count may subsequently be reduced through
deduplication and applicable filtering.

All Sources does not guarantee retrieval of every matching publication
available across the six databases.

The Literature Search interface explicitly communicates this bounded
retrieval behavior.

## Cross-Source Deduplication

All Sources applies centralized cross-source deduplication before
result ordering and pagination.

The existing deduplication architecture uses publication identifiers
and applicable bibliographic metadata to identify duplicate records.

Deduplication may use:

- DOI.
- PMID.
- PMCID.
- Bibliographic matching where applicable.

The existing metadata merging behavior is preserved.

The centralized deduplication process is intended to:

- Reduce duplicate publications across retrieval sources.
- Preserve available publication metadata.
- Preserve source provenance.
- Maintain consistent ordering after deduplication.

Deduplication depends on the availability, quality and consistency
of upstream metadata.

Complete identification of every duplicate publication is not
guaranteed.

## Supported Sorting Modes

All Sources supports the following sorting modes:

| Sorting mode | Supported |
| --- | --- |
| Relevance | Yes |
| Most recent first | Yes |
| Oldest first | Yes |

All Sources sorting is applied centrally to the retrieved and
deduplicated candidate set.

These sorting modes are independent of whether every individual
source supports the corresponding native sorting option.

Source-specific sorting capabilities remain unchanged when searching
an individual database.

## Relevance Ordering

Upstream relevance scores are not directly comparable across literature
sources.

For relevance sorting, LitSearch therefore uses deterministic source-balanced
interleaving after deduplication rather than treating source-specific relevance
scores as a single global score.

This provides stable cross-source ordering within the retrieved candidate
set while avoiding a false assumption that relevance scores from different
APIs have equivalent meaning.

The resulting order does not represent a globally calculated relevance
ranking across all publications available from the six databases.

## Chronological Ordering

All Sources chronological ordering is applied centrally after candidate
retrieval and deduplication.

The supported chronological modes are:

- Most recent first.
- Oldest first.

Publication year normalization uses the existing shared normalization
policy.

The supported publication year normalization range is:

`1800–2199`

Publication date metadata may be used as a fallback when determining
the effective sorting year.

Records without a supported sorting year are placed after records
with supported years in both chronological sorting directions.

The original publication metadata is preserved.

The normalization range is a technical sorting boundary and does
not independently establish the accuracy or plausibility of an
upstream publication year.

## Oldest First Sorting

All Sources retrieval operates on a bounded candidate pool retrieved
from each source.

Pipeline:

1. Retrieve source candidates.
2. Merge candidate sets.
3. Deduplicate records.
4. Apply sorting.
5. Apply pagination.

Implication:

Oldest-first sorting is performed after candidate retrieval and
deduplication.

Therefore:

- All Sources oldest-first does not guarantee the globally oldest
  records available from each upstream source.
- Source-specific searches, such as OpenAlex oldest-first, may return
  older records than All Sources oldest-first.
- This is expected behavior and is not considered a defect.

Rationale:

The All Sources pipeline is optimized for balanced cross-source
retrieval and deduplication rather than exhaustive source-specific
chronological retrieval.

The same bounded retrieval principle applies to most-recent-first
sorting.

## Filter Behavior

All Sources supports the existing shared Literature Search filters
where applicable:

- Minimum publication year.
- Maximum publication year.
- Abstract availability.

Filter parameters are propagated through the centralized All Sources
retrieval pipeline to the applicable connectors.

Individual connectors retain their existing filter implementation
and source-specific semantics.

Filtering may be applied:

- Natively by an upstream API.
- Locally during connector processing.
- Through a combination of native and local filtering.

Semantic Scholar records retrieved through All Sources receive the
applicable year and abstract filter parameters.

This behavior is intentionally distinct from standalone Semantic
Scholar relevance search, where publication year filtering is
disabled according to the declared search mode capabilities.

DOAJ excludes records without usable abstract text when the abstract
filter is enabled.

MeSH filtering is not exposed as a general All Sources user interface
capability because it is not consistently supported across all six
sources.

Native upstream result counts do not necessarily represent the exact
number of records eligible after local filtering.

Independent live verification of every supported filter combination
across the complete federated candidate set has not been established.

## Snapshot Pagination

All Sources uses snapshot-based pagination.

A snapshot stores the ordered deduplicated result set together with
metadata needed to identify the search request.

Subsequent pages can therefore paginate over the same result set
instead of repeating federated retrieval for every page request.

Snapshots also prevent normal upstream result changes between page
requests from immediately changing the composition and ordering
of an active result set.

Snapshot-based navigation supports the applicable existing:

- Previous navigation.
- Next navigation.
- Last-page navigation.
- Direct page navigation.

Pagination requests beyond the final available page are clamped
to the final valid page.

Empty result sets and lower page boundaries are handled within the
existing pagination implementation.

The effective page displayed by the Literature Search interface
is consistent with the returned snapshot records.

## Snapshot Consistency and Invalidation

Snapshot identity depends on the applicable search parameters.

Changes affecting candidate retrieval, filtering or ordering must
not incorrectly reuse an incompatible snapshot.

Regression validation covers snapshot consistency and invalidation
for applicable search parameter changes.

Snapshots are maintained through the existing Redis-backed
architecture.

Snapshot stability is limited to the lifetime and availability of
the corresponding stored snapshot.

After snapshot expiration or reconstruction, upstream changes may
produce different records or ordering.

A snapshot is not a permanent archive of the complete literature
available from the upstream databases.

## Search and Export Consistency

All Sources search and export workflows reuse the existing
centralized retrieval and deduplication architecture.

Current-page exports can reuse the applicable deduplicated
search snapshot to preserve publication identity and ordering
within the exported page.

The supported export formats are:

- CSV.
- RIS.
- XLSX.

Available export formats depend on the applicable export workflow.

Asynchronous bulk exports use the centralized All Sources retrieval
pipeline.

Independent bulk retrieval is not guaranteed to return an identical
candidate set to an earlier search snapshot because upstream API
responses may change between retrieval operations.

Existing export limits, collection strategies, normalization rules
and format-specific metadata fallbacks remain applicable.

Export completeness depends on:

- Available matching publications.
- Candidate retrieval limits.
- Local filter eligibility.
- Duplicate removal.
- Source availability.
- Upstream API behavior.

The requested export limit is not a guarantee that the same number
of unique eligible publications will always be available.

## Source Failure Handling

Individual source failures are isolated within the centralized
All Sources retrieval pipeline.

Where applicable, successful results from the remaining sources
are preserved.

The existing source failure warning mechanism communicates
identified retrieval failures to the user.

A partial federated result set must not be interpreted as a complete
search across all six databases.

Source failure isolation does not guarantee successful retrieval
when upstream APIs are unavailable or reject requests.

## Architecture Validation Status

The All Sources architecture has been reviewed and accepted within
the documented validation scopes of:

- Step 209 / SI-03 — Search Interface and Connector Capability
  Validation.
- Step 210 — Search and Export Consistency.

The completed validation covers:

- Centralized candidate retrieval.
- Source-specific filter propagation.
- Source failure isolation.
- Bounded retrieval transparency.
- Centralized deduplication.
- Publication year normalization.
- Chronological ordering.
- Ordering consistency after deduplication.
- Snapshot pagination.
- Pagination boundary handling.
- Applicable search and export consistency.

The latest application-wide non-integration regression suite,
following the Step 210 implementation corrections, produced:

| Validation criterion | Result |
| --- | ---: |
| Passed tests | 708 |
| Failed tests | 0 |
| Deselected integration tests | 27 |

These counts describe the application-wide regression suite,
not an isolated All Sources test suite.

Acceptance remains limited to the documented validation scenarios.

## Known Limitations

The existing architectural limitations remain applicable:

- All Sources is bounded and non-exhaustive.
- Retrieval depth may differ between sources.
- Upstream relevance scores are not directly comparable.
- Global chronological completeness is not guaranteed.
- Upstream API responses and result ordering may change.
- Source-specific metadata may be incomplete or inconsistent.
- Publication year normalization does not establish chronological
  plausibility or metadata accuracy.
- Local filtering may reduce the number of eligible publications.
- Deduplication may reduce the number of available publications.
- Source failures may produce partial federated results.
- Snapshots are subject to expiration and Redis availability.
- Independent search and bulk export retrieval operations may
  produce different candidate sets.
- Mocked regression scenarios do not independently establish
  all live upstream behavior.
- Functional validation does not establish commercial API usage
  compliance or production deployment readiness.

## Preserved Architectural Decisions

The existing All Sources architecture is retained.

No changes are introduced to:

- Retrieval source configuration.
- Bounded candidate retrieval strategy.
- Centralized deduplication architecture.
- Metadata merging strategy.
- Source-balanced relevance ordering.
- Centralized chronological ordering.
- Snapshot-based pagination.
- Existing export architecture.

This document describes the existing architecture and does not
introduce new development requirements.

## Related Documentation

- [Architecture Overview](README.md)
- [Architecture Decision Log](decision-log.md)
- [Metadata Enrichment](metadata-enrichment.md)
- [v0.7.0 Roadmap](../roadmap/v0.7.0-roadmap.md)
- [v0.7.0 Development History](../roadmap/v0.7.0-development-history.md)

---

Last updated: 28 December 2026

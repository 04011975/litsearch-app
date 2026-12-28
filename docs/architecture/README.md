# LitSearch Architecture

This directory contains architecture documentation for LitSearch v0.7.0.

These documents describe long-lived design decisions, component
responsibilities, architectural boundaries, and system interactions.

Unlike the roadmap, architecture documentation explains how the system
is designed and operates rather than what is planned for development.

## Architecture Overview

LitSearch is designed to support transparent and reproducible
scientific literature retrieval across six scholarly retrieval sources:

- PubMed
- Europe PMC
- OpenAlex
- Semantic Scholar
- Crossref
- DOAJ

The application supports three search modes:

- Literature Search
- Identifier Lookup (DOI, PMID and PMCID)
- Exact Title Search

All Sources provides centralized federated retrieval across the six
supported sources.

## Core Architecture Principles

- Centralized federated retrieval.
- Uniform canonical Paper model.
- Centralized cross-source deduplication and metadata merging.
- Preservation of source provenance.
- Source-specific search, sorting and filtering capabilities.
- Source-specific pagination and result window enforcement.
- Bounded and transparent All Sources retrieval.
- Snapshot-based pagination for All Sources.
- PubMed search snapshot reuse for supported current-page exports.
- Consistent search and export behavior within the validated scope.
- CSV, RIS and XLSX export support.
- Asynchronous export processing.
- Redis-based caching and state management.
- Explicit source failure handling.
- Separation of deterministic retrieval from AI-assisted interpretation.

## Technology Stack

| Component | Technology |
| --- | --- |
| Backend | Python and FastAPI |
| Frontend | Jinja2 templates |
| Caching and state management | Redis |
| Asynchronous job processing | ARQ |
| XLSX export | openpyxl |
| Containerization | Docker and Docker Compose |
| Automated testing | pytest |
| Version control | Git and GitHub |

## Architecture Documents

- [All Sources Behavior](all-sources-behavior.md)
- [Metadata Enrichment](metadata-enrichment.md)
- [Architecture Decision Log](decision-log.md)

These documents describe specific architectural components and
design decisions.

Individual documents may reflect earlier implementation stages
and must be interpreted together with subsequent documented
architecture decisions and validation results.

## Historical and Review Documents

The following documents capture earlier architecture states,
focused technical reviews, and refactoring investigations:

- [LitSearch v0.4.0 Architecture](litsearch-v0.4.0-architecture.md)
- [Export Route Review](export-route-review.md)
- [Main Modularization Review](main-modularization-review.md)
- [Main Modularization Next Review](main-modularization-next-review.md)
- [Sort Logic Review](sort-logic-review.md)

These documents are retained as historical engineering records.

They should not be interpreted as complete descriptions of the
current v0.7.0 architecture or as active implementation commitments.

## Architecture Validation Status

The following development phases have been completed within their
documented validation scopes:

- Step 209 / SI-03 — Search Interface and Connector Capability
  Validation.
- Step 210 — Search and Export Consistency.

The latest application-wide non-integration regression suite
following the Step 210 implementation corrections produced:

| Validation criterion | Result |
| --- | ---: |
| Passed tests | 708 |
| Failed tests | 0 |
| Deselected integration tests | 27 |

Previously documented validation boundaries and source-specific
limitations remain applicable.

Functional validation does not establish final release candidate
readiness or commercial production approval.

## Architectural Boundaries

LitSearch performs scientific literature identification, retrieval,
metadata normalization, deduplication and export.

The existing retrieval architecture remains limited to six sources.

AI-assisted interpretation, user account management, subscription
management and commercial service integration are separate future
development areas.

Commercial production deployment remains subject to the applicable
API licensing, legal compliance, security and production readiness
requirements.

## Related Documentation

- [v0.7.0 Roadmap](../roadmap/v0.7.0-roadmap.md)
- [v0.7.0 Development History](../roadmap/v0.7.0-development-history.md)
- [Provider Licensing](../provider-licensing.md)
- [API Licensing Matrix](../compliance/api-licensing-matrix.md)

## Documentation Maintenance

Architecture documentation should be updated when significant
implementation changes or architectural decisions affect the
described system behavior.

Historical documents are retained for traceability.

New architecture decisions should remain consistent with the
approved project scope and existing design principles.

---

Architecture version: v0.7.0

Last updated: 28 December 2026

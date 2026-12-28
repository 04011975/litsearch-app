# LitSearch — Reproducible Literature Search Tool

**Version:** 0.7.0
**Release status:** Pre-release — final release acceptance pending

**Sources:** PubMed · Europe PMC · OpenAlex · Semantic Scholar · Crossref · DOAJ

**Architecture:** Python · FastAPI · Jinja2 · Redis · ARQ · Docker

---

## 1. Project Overview

LitSearch is a web-based scientific literature search application
designed to support transparent, structured and reproducible academic
literature retrieval through programmatic access to scholarly databases.

The application integrates six primary literature retrieval sources:

- PubMed (NCBI E-utilities)
- Europe PMC
- OpenAlex
- Semantic Scholar
- Crossref
- DOAJ

LitSearch supports three search modes:

- Literature Search
- Identifier Lookup (DOI, PMID and PMCID)
- Exact Title Search

The application also provides an All Sources retrieval mode that
combines candidate records from the six supported databases.

LitSearch enables:

- Structured literature searching.
- Deterministic query construction.
- Exact publication identification.
- Source-specific search and filtering.
- Cross-source aggregation and deduplication.
- Metadata normalization.
- Source provenance preservation.
- Snapshot-based pagination.
- Bibliographic record exports.
- Asynchronous bulk export workflows.

Metadata enrichment is available on publication detail pages through
separate enrichment providers, including PubMed MeSH enrichment and
OpenCitations citation and reference count enrichment.

Enrichment providers augment retrieved records without acting as
additional primary literature retrieval sources.

LitSearch performs literature identification, retrieval, metadata
processing and export.

Interpretation, study screening, critical appraisal, evidence synthesis,
and inclusion decisions remain the responsibility of the researcher.

---

## 2. Research Context & Motivation

Systematic, semi-systematic and exploratory literature searches are
central components of academic research.

Many literature searches are performed manually through graphical
interfaces provided by individual bibliographic databases.

This may introduce difficulties in:

- Precise documentation of search parameters.
- Reproduction of search strategies.
- Comparison across literature databases.
- Management of duplicate publications.
- Consistent export of retrieved bibliographic records.
- Documentation of source-specific retrieval limitations.

LitSearch addresses these challenges by:

- Exposing applicable search parameters explicitly.
- Supporting deterministic query construction.
- Providing a canonical publication data model.
- Supporting retrieval from multiple literature databases.
- Centralizing cross-source aggregation and deduplication.
- Preserving source provenance.
- Providing consistent export workflows within the validated scope.
- Supporting containerized and reproducible execution environments.

LitSearch supports transparent literature identification but does
not automate the methodological assessment or interpretation of
retrieved publications.

Upstream databases may change over time. Repeating an identical
query does not guarantee an identical result set.

---

## 3. System Architecture

LitSearch is implemented as a containerized web application.

### Core Components

| Component | Technology or responsibility |
| --- | --- |
| Backend | Python and FastAPI |
| Frontend | Jinja2 templates |
| Caching and state management | Redis |
| Asynchronous export processing | ARQ |
| Deployment | Docker and Docker Compose |
| XLSX generation | openpyxl |
| Automated testing | pytest |
| Retrieval connectors | Source-specific API integrations |
| Federated retrieval | Centralized All Sources pipeline |
| Deduplication | Centralized deduplication logic |
| Capability management | Connector capability registry |
| Metadata representation | Canonical Paper model |

### Search Flow

```text
User search request
        |
        v
FastAPI application
        |
        v
Search mode and connector capability handling
        |
        v
Source-specific or centralized All Sources retrieval
        |
        v
Canonical Paper model
        |
        v
Applicable filtering and deduplication
        |
        v
Source-specific or centralized result ordering
        |
        v
Applicable pagination and snapshot handling
        |
        v
Jinja2 result rendering
```

### All Sources Processing

The centralized All Sources workflow performs:

1. Concurrent candidate retrieval.
2. Candidate set merging.
3. Cross-source deduplication.
4. Applicable metadata merging.
5. Centralized result ordering.
6. Redis-backed snapshot creation for search results.
7. Snapshot-based pagination.

Applicable search and export workflows reuse the existing
centralized retrieval and deduplication architecture.

### Asynchronous Export Flow

```text
POST /export/job
        |
        v
Redis queue
        |
        v
ARQ export worker
        |
        v
Source-specific or centralized retrieval
        |
        v
Applicable caching, filtering and deduplication
        |
        v
Preservation of applicable result ordering
        |
        v
CSV / RIS / XLSX generation
        |
        v
Export download endpoint
```

### Caching Strategy

Redis is used for applicable:

- Search response caching.
- Publication detail caching.
- Export batch caching.
- Europe PMC cursor state management.
- Semantic Scholar retrieval caching.
- All Sources search snapshots.
- PubMed search snapshots.
- Background job coordination.

Cache availability may substantially influence observed
retrieval and export performance.

### Architecture Documentation

- [Architecture Overview](docs/architecture/README.md)
- [All Sources Behavior](docs/architecture/all-sources-behavior.md)
- [Architecture Decision Log](docs/architecture/decision-log.md)
- [Metadata Enrichment Architecture](docs/architecture/metadata-enrichment.md)

---

## 4. Data Sources

LitSearch remains limited to six primary scholarly retrieval
sources.

### PubMed

PubMed is accessed through NCBI E-utilities, including
ESearch and EFetch.

Supported functionality includes:

- Literature Search.
- Applicable exact identifier retrieval.
- Publication year filtering.
- Abstract availability filtering.
- MeSH-based refinement.
- Relevance sorting.
- Native most-recent-first sorting.
- Page-based navigation within the declared result window.

Limitations:

- Navigable search results are limited to the first 10,000
  records.
- Oldest-first sorting is intentionally unsupported.
- Displayed publication dates may differ from publication
  dates used by native PubMed filtering or sorting.

Native PubMed result ordering is preserved.

### Europe PMC

Europe PMC provides complementary biomedical literature
retrieval and publication metadata.

Supported functionality includes:

- Literature Search.
- Applicable exact identifier retrieval.
- Publication year filtering.
- Abstract availability filtering.
- MeSH-based refinement.
- Relevance sorting.
- Cursor-based navigation.

Deep paging depends on the existing cursor caching and
background worker infrastructure.

Limitations:

- Standalone sorting is relevance-only.
- External API latency and availability may vary.
- Deep paging requires applicable cursor availability.

### OpenAlex

OpenAlex provides multidisciplinary scholarly literature
retrieval and bibliographic metadata.

Supported functionality includes:

- Literature Search.
- Applicable exact identifier retrieval.
- Publication year filtering.
- Abstract availability filtering.
- Relevance sorting.
- Most-recent-first sorting.
- Oldest-first sorting.
- Page-based navigation within applicable result windows.

Limitations:

- MeSH refinement is not supported.
- Metadata coverage varies between publications.
- Retrieval remains subject to source-specific limits.

### Semantic Scholar

Semantic Scholar is integrated through the Graph API.

The application distinguishes between relevance and
chronological retrieval modes.

#### Relevance Mode

- Relevance ordering.
- Offset-based retrieval.
- Navigation within the declared relevance result window.
- Local abstract filtering.
- Export retrieval limited to the first 1,000 API results.

Standalone publication year filtering is disabled.

#### Chronological Mode

- Most-recent-first sorting.
- Oldest-first sorting.
- Publication year filtering.
- Abstract availability filtering.
- Continuation token-based pagination.
- Existing bulk export capabilities.

Direct arbitrary page jumps and last-page navigation are
not supported in chronological mode.

Limitations:

- External rate limits may affect availability and latency.
- Local filtering may reduce the number of records shown
  on a page.
- Upstream result counts may differ from locally eligible
  result counts.
- Independent live API requests may return different
  records or ordering.

All Sources retains its established federated filter
behavior, including applicable local Semantic Scholar
year filtering.

### Crossref

Crossref provides multidisciplinary DOI-based scholarly
publication metadata.

Supported functionality includes:

- Literature Search.
- Exact DOI retrieval.
- Publication year filtering.
- Abstract availability filtering.
- Relevance sorting.
- Most-recent-first sorting.
- Oldest-first sorting.
- Page-based navigation.

Limitations:

- The navigable result window is limited to the first
  10,000 records.
- Abstract availability and metadata completeness vary.
- Local abstract filtering may reduce the number of
  returned records.
- PMCID metadata is not automatically enriched through
  additional Europe PMC requests.

The existing Crossref export schema and native retrieval
ordering are preserved.

### DOAJ

DOAJ provides retrieval of scholarly articles indexed by
the Directory of Open Access Journals.

Supported functionality includes:

- Literature Search.
- Publication year filtering.
- Abstract availability filtering.
- Relevance sorting.
- Page-based navigation.

Limitations:

- The navigable result window is limited to the first
  1,000 records.
- Chronological sorting is intentionally unsupported.
- Local abstract filtering may produce fewer records
  than requested.
- Export collection remains subject to the existing
  candidate limits.

---

## 5. Search Modes, Query Construction & Filtering

### Literature Search

Literature Search supports keyword-based academic literature
retrieval using a selected source or All Sources.

Query construction respects the existing connector-specific
search and filter semantics.

Identical search input does not imply identical query
interpretation across upstream databases.

### Identifier Lookup

Identifier Lookup supports exact publication identification
using:

- DOI.
- PMID.
- PMCID.

The existing identifier lookup pipeline validates and
normalizes identifiers and verifies exact matches.

Identifier Lookup does not silently fall back to keyword
search when an identifier is invalid, unsupported or
not found.

Supported identifier retrieval depends on the applicable
source capabilities.

### Exact Title Search

Exact Title Search supports publication identification
using a supplied publication title.

The existing source-specific title retrieval and matching
semantics are preserved.

Missing matches are not silently replaced by unrelated
keyword results.

Dedicated Author Search and Journal Search are intentionally
excluded from the approved LitSearch scope.

### Query Parameters

Applicable search parameters are exposed through the
application's request interface.

| Parameter | Description |
| --- | --- |
| `source` | Selected literature source or All Sources |
| `q` | Search query or applicable lookup input |
| `lookup` | Exact DOI, PMID or PMCID lookup |
| `year_min` | Minimum publication year |
| `year_max` | Maximum publication year |
| `has_abstract` | Abstract availability filter |
| `mesh` | Applicable MeSH refinement |
| `mesh_mode` | AND / OR combination for MeSH terms |
| `sort` | Requested sorting mode |
| `page` | Results page |
| `n` | Number of records per page |
| `snapshot_id` | Applicable search snapshot reference |
| `cursor` | Applicable cursor-based navigation state |
| `token` | Applicable continuation token |
| `ss_state` | Applicable Semantic Scholar retrieval state |

Not every parameter is supported by every source or
search mode.

Example:

```text
/search?source=pubmed&q=type%202%20diabetes&year_min=2015&has_abstract=1&page=1
```

### Supported Sorting Modes

| Source | Relevance | Most recent first | Oldest first |
| --- | --- | --- | --- |
| PubMed | Yes | Yes | No |
| Europe PMC | Yes | No | No |
| OpenAlex | Yes | Yes | Yes |
| Semantic Scholar | Yes | Yes | Yes |
| Crossref | Yes | Yes | Yes |
| DOAJ | Yes | No | No |
| All Sources | Yes | Yes | Yes |

Semantic Scholar chronological sorting uses its chronological
retrieval mode rather than relevance mode.

All Sources applies ordering centrally to the retrieved
and deduplicated candidate set.

### Supported Literature Search Filters

| Source or mode | Year range | Abstract required | MeSH |
| --- | --- | --- | --- |
| PubMed | Yes | Yes | Yes |
| Europe PMC | Yes | Yes | Yes |
| OpenAlex | Yes | Yes | No |
| Semantic Scholar relevance | No | Yes | No |
| Semantic Scholar chronological | Yes | Yes | No |
| Crossref | Yes | Yes | No |
| DOAJ | Yes | Yes | No |
| All Sources | Yes | Yes | No |

This table describes declared Literature Search capabilities.

Filter implementation may be native, local or a combination
of both.

MeSH is not exposed as a general All Sources user interface
capability.

Dedicated Publication Type, Language and Open Access filters
are deferred beyond v0.7.0.

The connector capability registry remains the authoritative
implementation reference for applicable source and search
mode capabilities.

### Pagination and Navigation Capabilities

The connector capability registry defines the supported pagination
mechanisms, navigation capabilities and result windows.

| Source or mode | Pagination | Previous | Last | Go to page | Declared result window |
| --- | --- | --- | --- | --- | ---: |
| PubMed | Page | Yes | Yes | Yes | 10,000 |
| Europe PMC | Cursor | Yes | Yes* | Yes* | Not declared |
| OpenAlex | Page | Yes | Yes | Yes | 10,000 |
| Crossref | Page | Yes | Yes | Yes | 10,000 |
| DOAJ | Page | Yes | Yes | Yes | 1,000 |
| Semantic Scholar relevance | Page | Yes | No | Yes | 1,000 |
| Semantic Scholar chronological | Token | Yes | No | No | Not declared |
| All Sources | Snapshot | Yes | Yes | Yes | Not declared |

*Europe PMC Last and direct page navigation depend on the
availability of the existing cursor caching and background
worker infrastructure.

Navigation capabilities remain subject to the availability of
applicable records, snapshots, cursors and continuation state.

Semantic Scholar relevance supports direct page navigation
within its declared 1,000-record result window.

Semantic Scholar chronological retrieval uses continuation
tokens and does not support arbitrary page jumps or direct
last-page navigation.

OpenAlex, PubMed and Crossref have a declared navigable
result window of 10,000 records.

DOAJ and Semantic Scholar relevance have a declared result
window of 1,000 records.

An undeclared result window does not imply unlimited retrieval.

All Sources remains subject to bounded candidate retrieval.

Declared search result windows are distinct from export limits
and do not independently guarantee retrieval of the complete
requested result set.

The capability registry describes Literature Search capabilities.
Exact Identifier Lookup and Exact Title Search retain their
separately defined retrieval and matching semantics.

The authoritative implementation reference is:

[Connector Capability Registry](app/connector_capabilities.py).

---

## 6. All Sources Aggregation

All Sources combines candidate records from the six
supported scholarly retrieval sources.

### Retrieval Architecture

The central workflow is:

1. Retrieve bounded candidate sets concurrently.
2. Isolate individual source failures.
3. Merge candidate records.
4. Apply centralized cross-source deduplication.
5. Preserve applicable metadata and provenance.
6. Apply centralized ordering.
7. Store the applicable search snapshot.
8. Paginate the stable result set.

The default configured candidate target is:

```text
ALL_SOURCES_CANDIDATE_LIMIT = 2000
```

Effective retrieval depth differs between connectors.

The configured candidate target is not a strict global
upper limit on the combined candidate set.

All Sources is bounded and non-exhaustive.

### Deduplication

The existing centralized deduplication architecture uses
publication identifiers and applicable bibliographic
metadata.

Matching may include:

- DOI.
- PMID.
- PMCID.
- Applicable bibliographic matching.

Duplicate handling depends on the completeness and quality
of upstream metadata.

Complete identification of every duplicate publication is
not guaranteed.

### Result Ordering

Supported All Sources sorting modes:

- Relevance: deterministic source-balanced interleaving.
- Most recent first: centralized chronological ordering.
- Oldest first: centralized chronological ordering.

Upstream relevance scores are not directly treated as
equivalent global relevance scores.

The supported publication year normalization range is
1800–2199.

Records without supported sorting years are placed after
records with supported years in both chronological
sorting directions.

Original publication metadata is preserved.

### Snapshot Pagination

All Sources uses Redis-backed search snapshots to preserve
the composition and ordering of an active result set.

Subsequent navigation operates on the same applicable
snapshot instead of repeating federated retrieval for
every page.

Snapshot expiration, reconstruction or upstream changes
may result in a different candidate set.

### Search and Export Consistency

Applicable current-page exports can reuse the search
snapshot.

Asynchronous bulk exports reuse the existing centralized
retrieval and deduplication architecture.

An independent bulk export is not guaranteed to reproduce
the exact candidate set of an earlier search snapshot.

The All Sources interface explicitly communicates bounded
retrieval and applicable source failures.

For detailed architectural behavior, see:

[All Sources Behavior](docs/architecture/all-sources-behavior.md).

---

## 7. Canonical Data Model

Retrieved publications are normalized into the shared
`Paper` model.

Principal fields include:

| Field | Description |
| --- | --- |
| `id` | Publication record identifier |
| `source` | Retrieval or canonical source |
| `title` | Publication title |
| `authors` | Author metadata |
| `journal` | Journal or publication venue |
| `year` | Publication year |
| `publication_date` | Available publication date |
| `abstract` | Abstract text |
| `doi` | Digital Object Identifier |
| `pmcid` | PubMed Central identifier |
| `url` | Publication URL |
| `mesh_terms` | Available MeSH metadata |
| `has_full_text` | Available full-text indicator |
| `concepts` | Available concept metadata |
| `citation_count` | Available citation count |
| `reference_count` | Available reference count |
| `enrichment_sources` | Enrichment provenance |

The canonical model enables:

- Consistent publication rendering.
- Source-independent record processing.
- Cross-source deduplication.
- Metadata merging.
- Consistent export generation.
- Preservation of available source provenance.

Missing metadata remains subject to the existing
normalization and format-specific fallback rules.

### Metadata Enrichment

Publication detail pages can augment retrieved metadata
through the existing best-effort enrichment pipeline.

Implemented enrichment providers include:

- PubMed MeSH enrichment.
- OpenCitations citation and reference count enrichment.

Enrichment remains separate from primary literature
retrieval.

Provider failures do not discard the retrieved publication.

Existing identity metadata is preserved.

Enrichment provenance is stored separately from retrieval
identity through `enrichment_sources`.

OpenCitations is not an additional primary literature
retrieval source.

All Sources bulk enrichment is not part of the existing
implemented v0.7.0 scope.

See:

[Metadata Enrichment Architecture](docs/architecture/metadata-enrichment.md).

---

## 8. Export Functionality

LitSearch supports bibliographic exports in:

- CSV.
- RIS.
- XLSX.

Availability depends on the applicable export workflow.

### Current-Page Export

Available current-page export workflows preserve the
applicable search parameters, filters and ordering.

Supported All Sources and PubMed current-page exports
can reuse the corresponding search snapshot.

CSV and RIS current-page export behavior has been
validated within the documented scenarios.

### Asynchronous Bulk Export

Larger export requests use the existing asynchronous
ARQ export infrastructure.

The user submits an export request, monitors job progress
and downloads the completed export file.

Available export selections include:

- First 100.
- First 500.
- First 1000.
- First 2000.

Supported limits depend on the source, search mode and
export workflow.

Semantic Scholar relevance exports and DOAJ exports remain
subject to their existing 1,000-record result windows.

Identifier Lookup exports are subject to their applicable
exact publication lookup scope.

### Export Logging

The existing export logging infrastructure records
applicable retrieval and processing metrics, including:

- Batch activity.
- Cache hits and misses.
- API retrieval activity.
- Records collected.
- Duplicate removal.
- Execution time.
- Export completion or failure.

Detailed metric availability may vary by source and
export implementation.

### Export Consistency

Applicable search and export workflows preserve:

- Supported source-specific capabilities.
- Search filter parameters.
- Existing retrieval ordering.
- Source-specific pagination behavior.
- Centralized All Sources deduplication.
- Existing publication metadata representations.

Cross-format consistency has been validated within the
documented scenarios.

Complete field-level equivalence across every source,
mode and export format is not independently established.

Requested export counts are not guaranteed when matching
publications, eligible records or upstream retrieval
capacity are insufficient.

---

## 9. Performance Characteristics

Export and search performance depend on:

- Upstream API latency.
- Source-specific API rate limits.
- Query characteristics.
- Retrieval depth.
- Record availability.
- Cache availability.
- Background worker availability.
- Network conditions.

### Cold Cache

When publication records are not already cached:

- External API retrieval is required.
- Multiple API requests may be necessary.
- Response times vary by source and requested record count.

### Warm Cache

When applicable cached records are available:

- External API traffic may be reduced.
- Retrieval latency may decrease substantially.
- Repeated exports may complete more quickly.

The existing source-specific batch sizes, caching strategies
and retrieval mechanisms are retained.

Completed export validation demonstrated acceptable
performance within the documented scenarios.

Observed benchmark results are not universal performance
guarantees.

Detailed measurements are retained in the development
history.

---

## 10. Reproducibility

LitSearch supports reproducible literature retrieval through:

- Explicit search parameters.
- Deterministic query construction.
- Source-specific capability handling.
- Canonical metadata normalization.
- Centralized cross-source deduplication.
- Applicable snapshot-based navigation.
- Exportable publication records.
- Containerized execution environments.

### Configuration

Applicable configuration is provided through environment
variables and the existing `.env` configuration.

Example:

```dotenv
NCBI_API_KEY=your_api_key
CONTACT_EMAIL=your_email@example.com
TOOL_NAME=LitSearch
```

Actual API keys and credentials must not be committed to
version control.

### Reproducibility Boundaries

Reproducibility is supported at the level of documented
search parameters and retrieval procedures.

Identical result sets cannot be guaranteed across
independent live searches because:

- Upstream databases are continuously updated.
- Native relevance ranking may change.
- Publication metadata may change.
- External APIs may become unavailable.
- Source-specific result windows may apply.
- Cached snapshots may expire.

Available snapshots provide result stability within their
applicable lifetime.

Researchers should retain exported records and record
the search parameters, selected databases and search date
for subsequent methodological documentation.

---

## 11. Installation

### Requirements

- Docker.
- Docker Compose.
- Applicable API credentials and configuration where required.

### Start the Application

From the project directory:

```bash
docker compose up --build
```

### Application URL

```text
http://localhost:8001
```

### Health Endpoint

```text
http://localhost:8001/health
```

### First Startup

The configured Docker services provide:

- FastAPI application.
- Redis connectivity.
- Background export worker infrastructure.

External scholarly APIs are accessed as required by the
applicable retrieval workflows.

A successful health response does not independently
establish availability of every external provider or
every export workflow.

---

## 12. Development Utilities & Validation

### Development Dependencies

```bash
pip install -r requirements-dev.txt
```

### Sanity Check

```bash
python scripts/sanity_check.py
```

The existing sanity check utility provides a lightweight
running-application validation mechanism.

Its actual validation coverage is determined by the
implemented script.

### Automated Regression Testing

Run the non-integration regression suite:

```bash
python -m pytest -m "not integration"
```

Applicable live integration tests are maintained separately
and depend on external API and local infrastructure
availability.

### Current Validation Status

The following development phases are completed within their
documented validation scopes:

- Step 209 / SI-03 — Search Interface and Connector
  Capability Validation.
- Step 210 — Search and Export Consistency.

The latest application-wide non-integration regression
suite following the Step 210 implementation corrections
produced:

| Validation criterion | Result |
| --- | ---: |
| Passed tests | 708 |
| Failed tests | 0 |
| Deselected integration tests | 27 |
| Execution time | 393.43 seconds |

The excluded integration tests were not part of this
particular regression execution.

Targeted regression results overlap with the application-wide
suite and must not be counted separately.

Final release candidate validation remains outstanding.

See:

[v0.7.0 Development History](docs/roadmap/v0.7.0-development-history.md).

---

## 13. Golden Query Validation

The following reference queries can be used for manual
source connectivity, result rendering and applicable
navigation checks.

| Source | Reference query |
| --- | --- |
| PubMed | `/search?source=pubmed&q=type%202%20diabetes&year_min=2015&has_abstract=1` |
| Europe PMC | `/search?source=europe_pmc&q=type%202%20diabetes` |
| OpenAlex | `/search?source=openalex&q=type%202%20diabetes` |
| Semantic Scholar | `/search?source=semantic_scholar&q=type%202%20diabetes` |
| Crossref | `/search?source=crossref&q=type%202%20diabetes` |
| DOAJ | `/search?source=doaj&q=type%202%20diabetes` |
| All Sources | `/search?source=all&q=type%202%20diabetes` |

These queries are reference scenarios rather than
permanently fixed expected result sets.

Live upstream result counts, metadata and ordering may
change over time.

---

## 14. Limitations

The existing application limitations include:

- External API availability and rate limits remain outside
  direct application control.
- Metadata completeness varies between scholarly sources.
- Source-specific search, sorting and filtering capabilities
  are not uniform.
- PubMed navigation is limited to the first 10,000 results.
- Crossref navigation is limited to the first 10,000 results.
- DOAJ navigation is limited to the first 1,000 results.
- Semantic Scholar relevance retrieval is limited to the
  first 1,000 API results.
- Semantic Scholar standalone relevance search does not
  support publication year filtering.
- PubMed oldest-first sorting is intentionally unsupported.
- Europe PMC and DOAJ retain relevance-only sorting.
- Local abstract filtering may reduce the number of
  returned publications.
- Native upstream counts may differ from locally eligible
  record counts.
- All Sources is bounded and non-exhaustive.
- Global chronological completeness is not guaranteed
  for All Sources.
- Upstream metadata quality may affect deduplication.
- Publication date representations may differ between
  native filtering, sorting and displayed metadata.
- Independent live retrieval operations may return
  different publication sets.
- Snapshots depend on Redis availability and expiration.
- Large asynchronous exports depend on background worker
  availability.
- Complete metadata equivalence across every export
  format and source has not been independently established.
- RIS import compatibility with every external reference
  management application has not been established.
- Existing validation results apply to the documented
  scenarios.

Functional acceptance does not independently establish
commercial API usage compliance or production deployment
readiness.

---

## 15. Development Architecture

The following overview highlights the principal
application modules and directories.

```text
app/
├── main.py
├── all_sources.py
├── connector_capabilities.py
├── redis_client.py
├── connectors/
│   ├── pubmed.py
│   ├── europe_pmc.py
│   ├── openalex.py
│   ├── semantic_scholar.py
│   ├── crossref.py
│   ├── doaj.py
│   └── opencitations.py
├── core/
│   ├── deduplication.py
│   └── retry.py
├── enrichment/
│   ├── base.py
│   ├── cache.py
│   ├── merge.py
│   ├── pipeline.py
│   └── providers/
├── jobs/
│   ├── arq_worker.py
│   ├── epmc_tasks.py
│   └── export_tasks.py
├── models/
│   └── paper.py
├── routes/
├── services/
└── templates/
```

This is a selected architecture overview rather than an
exhaustive repository listing.

### Key Responsibilities

| Module or directory | Responsibility |
| --- | --- |
| `app/main.py` | Application entry point, request handling and search orchestration |
| `app/all_sources.py` | Centralized federated retrieval |
| `app/connector_capabilities.py` | Source and search mode capability definitions |
| `app/connectors/` | Provider-specific API integrations |
| `app/core/` | Shared processing, deduplication and retry utilities |
| `app/enrichment/` | Metadata enrichment pipeline and merge policies |
| `app/jobs/` | Background retrieval and asynchronous exports |
| `app/models/paper.py` | Canonical publication data model |
| `app/routes/` | Modular application routes |
| `app/services/` | Application service logic |
| `app/templates/` | Jinja2 user interface templates |
| `app/redis_client.py` | Redis connection management |

Further architectural details and accepted design
decisions are documented in:

[Architecture Documentation](docs/architecture/README.md).

---

## 16. Development Scope & Future Extensions

### Completed Functional Scope

The required v0.7.0 functional scope includes:

- Literature Search.
- Exact DOI Lookup.
- Exact PMID Lookup.
- Exact PMCID Lookup.
- Exact Title Search.
- Connector capability handling.
- All Sources federated retrieval.
- Search and export consistency.
- Existing asynchronous export functionality.

Step 209 and Step 210 are completed within their
documented validation scopes.

### Remaining Release Activities

The existing remaining release activities include:

- Completion of applicable technical documentation.
- Final release candidate validation.
- Final release notes.
- Final GitHub Release preparation.

### Future Development Areas

Previously identified future development areas include:

- AI-assisted interpretation of retrieved literature.
- Integration with BibQPrompt.com.
- User authentication and account management.
- Subscription and access management.
- Commercial SaaS deployment.
- Paid literature search service workflows.

These areas are separate from the implemented v0.7.0
retrieval scope.

AI interpretation must remain separate from deterministic
literature retrieval.

### Deferred or Excluded Features

The following filters are deferred beyond v0.7.0:

- Publication Type.
- Language.
- Open Access.

Dedicated Author Search and Journal Search remain
explicitly out of scope.

The existing architecture remains limited to the six
supported primary retrieval sources.

No additional literature database integrations are
included in the active roadmap.

See:

[v0.7.0 Roadmap](docs/roadmap/v0.7.0-roadmap.md).

---

## 17. Citation, Reuse & Commercial Readiness

LitSearch is designed to support research, educational
and methodological literature retrieval workflows.

If LitSearch contributes to published research, systematic
reviews, evidence syntheses or academic coursework,
acknowledge or cite the project where appropriate.

Researchers remain responsible for:

- Search design.
- Database selection.
- Documentation of retrieval procedures.
- Assessment of retrieval completeness.
- Study screening.
- Critical appraisal.
- Interpretation and reporting of results.

### Provider Terms and Metadata Reuse

External scholarly databases and enrichment providers
may have different terms governing:

- API access.
- Commercial use.
- Metadata reuse.
- Metadata redistribution.
- Storage and caching.
- Export functionality.
- Attribution.

Technical access to a provider API does not independently
establish permission for commercial use or unrestricted
metadata redistribution.

### Commercial Production Gate

Commercial production deployment remains subject to the
existing Commercial Production Gate.

The required assessment covers both intended
commercial models:

- SaaS subscription access.
- Paid literature search service workflows.

Commercial API usage permissions, metadata reuse
conditions, security, privacy and production readiness
must be assessed before commercial production approval.

Commercial production approval has not yet been
established.

Related documentation:

- [Provider Licensing](docs/provider-licensing.md)
- [API Licensing Matrix](docs/compliance/api-licensing-matrix.md)

---

## 18. Summary

LitSearch provides a structured and transparent framework
for scientific literature identification and retrieval
through:

- Six scholarly retrieval sources.
- Literature Search.
- Exact identifier lookup.
- Exact title retrieval.
- Centralized All Sources aggregation.
- Source-specific capability handling.
- Cross-source deduplication.
- Canonical metadata normalization.
- Source provenance preservation.
- Snapshot-based pagination.
- CSV, RIS and XLSX exports.
- Asynchronous bulk export workflows.
- Redis-backed caching.
- Containerized execution.

The application prioritizes retrieval reliability,
methodological transparency, maintainability and
reproducibility within documented architectural
boundaries.

LitSearch remains a literature retrieval tool rather
than an automated evidence interpretation system.

### Project Documentation

- [Architecture Documentation](docs/architecture/README.md)
- [Architecture Decision Log](docs/architecture/decision-log.md)
- [All Sources Behavior](docs/architecture/all-sources-behavior.md)
- [Metadata Enrichment](docs/architecture/metadata-enrichment.md)
- [v0.7.0 Roadmap](docs/roadmap/v0.7.0-roadmap.md)
- [v0.7.0 Development History](docs/roadmap/v0.7.0-development-history.md)

---

**Version:** 0.7.0

**Functional validation:** Completed within documented Step 209 and
Step 210 validation scopes.

**Final release acceptance:** Pending.

**Commercial production approval:** Pending.

**Last updated:** 28 December 2026.

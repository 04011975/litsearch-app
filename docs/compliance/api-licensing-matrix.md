# LitSearch — API & Licensing Compliance Matrix

**Project:** LitSearch
**Scope:** Entire application — v0.7.0
**Commercial models:** SaaS subscriptions and paid literature search services
**Initial assessment date:** 2026-10-12
**Updated:** 2026-12-29
**Status:** Preliminary provider assessment documented — commercial
production not approved.

## 1. Purpose

This document records API access conditions, licensing restrictions,
metadata reuse rights and commercial-use requirements for LitSearch.
It is a compliance assessment record, not a development checklist.
The detailed provider background is maintained in
[Provider Licensing Audit](../provider-licensing.md).

The assessment covers the approved v0.7.0 scope:

- Literature Search (individual sources and All Sources).
- Exact Identifier Lookup (DOI, PMID and PMCID).
- Exact Title Search.
- Metadata normalization, cross-source deduplication and merging.
- Paper-detail retrieval and enrichment.
- CSV, RIS and XLSX exports, including asynchronous export jobs.
- Temporary caching and pagination snapshots.
- The two intended commercial business models.

The six primary retrieval sources remain PubMed, Europe PMC, OpenAlex,
Semantic Scholar, Crossref and DOAJ. OpenCitations is an existing
detail-enrichment provider, not a seventh primary retrieval source.
PubMed also provides applicable MeSH enrichment. CORE and BASE are
outside the approved architecture and are not subjects of this matrix.

Technical API availability cannot establish commercial permission.
This document is an engineering and product-planning assessment of public
provider documentation, not legal advice or individual contractual
clearance.

## 2. Commercial-use overview

The same conditional assessment applies to both intended business
models unless the applicable agreement establishes a difference.

| Provider | Subscription SaaS | Paid literature search services | Metadata reuse, storage and export | Preliminary status |
| --- | --- | --- | --- | --- |
| PubMed / NCBI | Subject to NLM conditions and content rights | Subject to NLM conditions and content rights | Bibliographic data subject to applicable conditions; abstract rights assessed separately | YELLOW |
| Europe PMC | Production access terms and content rights not fully verified | Production access terms and content rights not fully verified | Content-specific rights; no blanket commercial clearance | YELLOW |
| OpenAlex | Broad reuse of stated CC0 metadata; service contract and third-party rights remain distinct | Broad reuse of stated CC0 metadata; service contract and third-party rights remain distinct | Stated CC0 data can be stored, combined and redistributed commercially; API terms and third-party rights require separate assessment | GREEN for stated CC0 metadata; YELLOW / PENDING for unverified service and content compliance |
| Crossref | Favorable for ordinary bibliographic metadata | Favorable for ordinary bibliographic metadata | Bibliographic facts and Crossref-generated CC0 material; abstracts remain rights-sensitive | GREEN for bibliographic metadata; YELLOW for abstracts |
| DOAJ | Favorable for stated CC0 metadata | Favorable for stated CC0 metadata | CC0 journal and article metadata; underlying works have separate rights | GREEN for stated CC0 metadata |
| Semantic Scholar | Not cleared under the standard API licence | Not cleared under the standard API licence | Appropriate expanded terms and permissions for the intended handling remain unverified | RED / PENDING |
| OpenCitations (detail enrichment only) | Favorable for covered CC0 citation data | Favorable for covered CC0 citation data | CC0 citation data; existing enrichment is not a standard bulk export field | GREEN for stated CC0 citation data |

No provider is marked as fully approved for commercial LitSearch
production. The metadata licence of one provider does not determine the
licence of a combined All Sources result.

## 3. Assessment Criteria

The assessment distinguishes the following categories of evidence:

- Applicable provider API terms, version and individual agreements.
- Commercial permissions for each business model.
- Retrieval, storage, display, combination, deduplication and reuse
  rights for the relevant metadata.
- CSV, RIS and XLSX export and redistribution rights.
- Attribution, notices, branding and source-link requirements.
- Authentication, rate limits, costs, quotas and service conditions.
- Distinct rights in abstracts, full text and other third-party content.
- Actual application compliance and evidence of the final decision.

The categories define what the compliance assessment covers. They do
not represent additional development commitments.

## 4. Assessment Status Definitions

The color definitions align with the Provider Licensing Audit:

- **GREEN:** Public provider information supports broad reuse of the
  specified data, including commercial reuse. Access conditions and
  other rights still apply.
- **YELLOW:** Content, access, downstream use or other conditions require
  particular care or further verification.
- **RED:** The standard terms restrict the contemplated commercial use,
  or necessary permission is absent.
- **PENDING:** Evidence of the applicable terms, permission or actual
  implementation compliance is incomplete.
- **Approved:** Reserved for a documented final commercial decision for
  the specified business model and use case.

These are risk and evidence classifications. A GREEN data classification
does not mean that a production service is approved.

## 5. Implementation Principles

LitSearch preserves the existing source-specific capabilities and
deterministic retrieval, canonical normalization, deduplication,
metadata merging, provenance and export architecture.

The current implementation distinguishes retrieval-source provenance
from enrichment provenance. Neither is evidence of a complete
field-level content-rights inventory. A successful search, an API key,
temporary cache storage, or successful export does not establish a
right to make commercial use of the resulting data.

Publication metadata, abstracts, full text and citation counts are
different content categories. Rights may vary by provider and record.
The existing development scope does not include full-text ingestion
or AI-assisted interpretation.

This document changes no connector, provider availability, search mode,
export format or roadmap task. Any production configuration decision
remains subject to the applicable permissions and project approval.

## 6. Provider Reviews

All seven assessments were initially recorded on 12 October 2026.
The following updates reflect the public information reviewed on
29 December 2026 and the existing Provider Licensing Audit. Historical
operational observations are identified separately.

### 6.1 PubMed / NCBI

**Status:** YELLOW
**Commercial SaaS / paid search services:** Subject to NLM conditions
and applicable content rights.
**Metadata reuse and export:** Conditional on applicable rights;
separate assessment of abstracts.
**Production approval:** Not established.

#### Official sources

- https://www.ncbi.nlm.nih.gov/books/NBK25497/
- https://www.ncbi.nlm.nih.gov/home/about/policies/
- https://www.ncbi.nlm.nih.gov/About/disclaimer.html
- https://www.nlm.nih.gov/databases/download.html
- https://pubmed.ncbi.nlm.nih.gov/disclaimer/

#### Findings

The NLM provides public bibliographic data access without requiring a
separate signed data licence, subject to its applicable conditions.
Conditions include prominent source acknowledgment, avoidance of
implied endorsement, and data currency or a conspicuous notice of
potentially outdated redistributed data. NCBI also requires its
disclaimer and copyright notice to be evident to E-utilities software
users.

PubMed abstracts can be subject to publisher or author rights; NLM
access does not confer blanket republication permission. The initial
assessment noted standard E-utilities request limits of three requests
per second without a key and generally ten with a key, along with
application identification and scheduling guidance. Actual access
configuration and production compliance are not certified by this matrix.

#### Decision

PubMed remains in the approved six-source development architecture,
including applicable identifier lookup, title retrieval and MeSH
enrichment. Commercial use is not finally approved. Relevant boundaries
include NLM notices, data freshness, E-utilities access conditions,
and rights affecting display, caching and delivery of abstracts.

### 6.2 Europe PMC

**Status:** YELLOW
**Commercial SaaS / paid search services:** Production access terms
and content-specific rights not fully verified.
**Metadata reuse and export:** Subject to applicable rights.
**Production approval:** Not established.

#### Official sources

- https://europepmc.org/RestfulWebService
- https://europepmc.org/developers
- https://europepmc.org/Copyright
- https://europepmc.org/downloads/openaccess
- https://dev.europepmc.org/Copyright (provider development mirror)

#### Findings

Europe PMC exposes publication metadata through official developer
interfaces. Its copyright guidance distinguishes access from
reproduction, redistribution and reuse rights. Publisher or author
rights and individual article licences may differ. Open availability
does not establish that all content may be commercially reused.

The 29 December provider audit consulted the copyright guidance
through the provider's development mirror because the main copyright
and developer pages could not be retrieved. Current production terms
therefore remain incompletely verified.

#### Decision

Europe PMC remains in the approved development architecture. Commercial
production is not approved on the basis of public accessibility alone.
The assessment remains bounded by the actual production API conditions
and the rights in bibliographic metadata, abstracts and linked content.

### 6.3 OpenAlex

**Status:** GREEN — stated CC0 metadata; YELLOW / PENDING — service
conditions and third-party rights have not been fully resolved.
**Commercial SaaS / paid search services:** Favorable for stated CC0
metadata; distinct service terms apply.
**Metadata reuse and export:** Broad reuse of the stated CC0 data,
subject to the applicable service and third-party rights assessment.
**Production approval:** Not established.

#### Official sources

- https://openalex.org/OpenAlex_termsofservice.pdf (last revised
  2026-12-27; retrieved 2026-12-29)
- https://help.openalex.org/access/pricing/ (updated 2026-12-16)
- https://help.openalex.org/data/licenses/
- https://help.openalex.org/

#### Findings

OpenAlex's pricing and data guidance explicitly describes its catalogue
metadata as CC0, with commercial storage, display, reuse and
redistribution supported. The guidance distinguishes data reuse from
service access, API keys, usage budgets and paid plans.

The October 2026 matrix recorded ambiguity between the CC0 declaration
and the service agreement's restrictions on unauthorized uses. The
Terms of Service PDF, revised on 27 December 2026, was retrievable
during this matrix update, unlike the terms page consulted during the
earlier provider audit. The PDF still includes a limited service-access
grant, prohibitions on unauthorized reproduction or distribution,
third-party rights caveats and operational restrictions.

The explicit CC0 guidance is favorable evidence for covered data reuse;
the service agreement and any applicable additional terms remain
relevant to the actual LitSearch access arrangement. This assessment
does not settle a possible contractual interpretation or imply that
linked publications are licensed under CC0.

#### Decision

OpenAlex remains in the approved development architecture. Its
documented CC0 metadata position is favorable for both proposed paid
services. No provider-specific written contractual clearance, applicable
service plan, actual production compliance or rights in third-party
content have been established by this matrix.

### 6.4 Crossref

**Status:** GREEN for ordinary bibliographic metadata and
Crossref-generated CC0 data; YELLOW for abstracts.
**Commercial SaaS / paid search services:** Favorable for covered
bibliographic metadata.
**Metadata reuse and export:** Broad reuse of bibliographic facts;
abstract permissions are separate.
**Production approval:** Not established.

#### Official sources

- https://www.crossref.org/documentation/retrieve-metadata/
- https://www.crossref.org/documentation/retrieve-metadata/rest-api/
- https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/
- https://www.crossref.org/documentation/metadata-plus/

#### Findings

Crossref provides a public REST API. Its licensing guidance treats
ordinary bibliographic metadata as reusable factual information and
releases its generated data under CC0. Abstracts are exceptions for
which author or publisher rights may remain. Crossref's ability to
distribute them does not establish blanket downstream commercial
republication rights.

The public API and paid Metadata Plus service have distinct operational
and capacity considerations. The initial assessment recorded client
identification and access-pool limits; actual production access and
capacity are not verified here.

#### Decision

Crossref is retained within the approved development architecture.
Commercial delivery of bibliographic facts has favorable supporting
evidence, whereas abstract handling remains rights-sensitive. The
existing decision to avoid automatic Crossref PMCID enrichment through
Europe PMC is unchanged. No commercial production certification is
established.

### 6.5 DOAJ

**Status:** GREEN for stated CC0 journal and article metadata.
**Commercial SaaS / paid search services:** Favorable for stated CC0
metadata.
**Metadata reuse and export:** Stated CC0 metadata; rights in the
underlying works and other content remain separate.
**Production approval:** Not established.

#### Official sources

- https://doaj.org/terms/
- https://doaj.org/docs/faq/
- https://doaj.org/docs/api/
- https://doaj.org/docs/premium
- https://doaj.org/docs/public-data-dump/

#### Findings

DOAJ's current terms describe CC0 waivers for its journal and
article metadata. The provider's metadata guidance distinguishes
its waiver from rights in the publications described by its records.
The initial assessment referred to regular and premium access,
historical licensing descriptions and bulk distribution facilities.
No premium service terms or additional rights are established here.

Open-access status does not establish uniform commercial reuse rights
for the underlying works, branding or material outside the metadata
waiver.

#### Decision

DOAJ remains in the approved development architecture. The documented
CC0 waiver is favorable for both business models and associated
metadata delivery. Actual API conditions and rights outside the
specified metadata remain distinct from that favorable assessment.
Existing relevance-only sorting, result-window and abstract-filter
behavior are unchanged.

### 6.6 Semantic Scholar

**Status:** RED / PENDING.
**Commercial SaaS / paid search services:** Not cleared under the
standard API agreement.
**Metadata reuse and export:** Appropriate commercial downstream
permissions not established.
**Production approval:** Not approved.

#### Official sources

- https://api.semanticscholar.org/license/
- https://www.semanticscholar.org/product/api#api-key-form
- https://api.semanticscholar.org/api-docs/

#### Findings

The standard AI2 API agreement grants access for specified internal,
non-commercial research and educational purposes. The public agreement
provides an Expanded License route for commercial or otherwise
out-of-scope use. It restricts unauthorized API reuse, repackaging
and resale, and includes public-display attribution and branding
requirements.

The actual agreement applicable to LitSearch, including any expanded
terms, is not independently verified. An API key and a functioning
connector do not establish commercial rights. The standard grant is
also not proof of unrestricted non-commercial public-facing use.

The August and October 2026 records described HTTP 403 with the
configured key, HTTP 429 without the key, provider contact and a
one-request-per-second policy. These are historical operational
observations, not a current diagnosis. Subsequent development records
documented operational retrieval and rate-limit validation; no final
licence or key-support outcome is established by this review.

#### Decision

The existing connector remains part of the development architecture,
subject to its applicable terms. Commercial activation is not approved
without sufficient authorization for SaaS, paid searches, display,
storage, cross-source combination and export. The same restriction
applies to relevant downstream All Sources workflows. This document
does not activate or disable any source, and does not create a new
implementation or provider-contact task.

### 6.7 OpenCitations

**Status:** GREEN for specified CC0 citation data.
**Commercial SaaS / paid search services:** Favorable for covered
citation data.
**Metadata reuse and export:** Covered citation data have a broad reuse
licence; current enrichment is not a standard bulk export field.
**Production approval:** Not established.

#### Official sources

- https://opencitations.net/
- https://opencitations.net/why-opencitations/
- https://api.opencitations.net/index/v2/
- https://opencitations.net/accesstoken/
- https://opencitations.net/opencitations-brand-guidelines-and-logo/

#### Findings

OpenCitations explicitly provides its datasets under CC0, including
commercial reuse. Data licensing differs from the licensing of website
text or branding and from third-party publication rights. API
documentation encourages access-token use for application requests.
The earlier matrix recorded an Index V2 rate limit of 180 requests per
minute per IP; this is a historical documentation figure, not
verification of the actual LitSearch endpoint or current quota.

In v0.7.0 the existing enrichment workflow adds applicable DOI-based
citation and reference counts to individual paper details. It is not a
primary retrieval source, and enrichment provenance and counts are not
standard bulk CSV, RIS or XLSX export fields.

#### Decision

The existing detail-enrichment provider remains in scope. Its stated
CC0 citation-data licence is favorable for the two intended business
models. The actual endpoint, API access conditions, presentation and
production implementation remain unverified by this matrix. No
additional enrichment or export fields are planned.

## 7. Commercial production boundary

The completed documentation and functional validation do not establish
legal or contractual approval. The existing roadmap Commercial
Production Gate remains applicable and unchanged.

Commercial production depends on sufficient permission for the chosen
business model, documented data reuse and export rights, applicable
abstract and other third-party rights, operational access conditions,
source attribution and required notices, privacy and security, and
a documented final decision supported by appropriate evidence.

The current architecture uses bounded All Sources retrieval, canonical
metadata normalization and merging, temporary Redis state, and
asynchronous export jobs. These mechanisms do not eliminate
source-specific content rights or access conditions. Current-page
and bulk export schemas can differ; in particular, RIS can include
abstracts where available, while the documented bulk CSV/XLSX schema
does not include them. Search and detail displays may contain abstracts.

Restricted provider data must not be included in an unauthorized
commercial workflow merely because it has been deduplicated, cached,
normalized or obtained through a source combination. Any production
source configuration must reflect the applicable permissions, without
interpreting this as an instruction to change the current implementation.

The remaining compliance questions are represented by the assessment
status and decision in each provider profile. The previous unfinished
action checklists and duplicate pre-launch task lists have been removed;
the underlying commercial conditions and uncertainties have not been
waived or declared satisfied.

The matrix is a documentation record. No individual licence agreement,
commercial quote, provider correspondence, application-level notice,
credential status or runtime compliance controls were independently
verified. Public provider documentation may change. The production
Europe PMC terms remain incompletely verified. OpenAlex's service PDF
has now been retrieved; its applicability and contractual interpretation
for the actual production service remain unresolved. The remaining
provider findings draw on the official documentation reviewed for the
Provider Licensing Audit on the same date, rather than a separate
complete re-audit of every provider.

Commercial production approval: **NOT ESTABLISHED.**

## 8. Review History

| Date | Change |
| --- | --- |
| 2026-10-12 | Initial API and licensing compliance matrix created |
| 2026-10-12 | Preliminary assessment of PubMed / NCBI completed |
| 2026-10-12 | Preliminary assessment of Europe PMC completed |
| 2026-10-12 | Preliminary assessment of OpenAlex completed; contractual clarification required |
| 2026-10-12 | Preliminary assessment of Crossref completed |
| 2026-10-12 | Preliminary assessment of DOAJ completed |
| 2026-10-12 | Preliminary assessment of Semantic Scholar completed; commercial licensing and API access unresolved |
| 2026-10-12 | Preliminary assessment of OpenCitations completed |
| 2026-10-12 | Compliance overview matrix updated for all seven providers |
| 2026-12-29 | Matrix aligned with v0.7.0 and updated Provider Licensing Audit; OpenAlex service terms dated 2026-12-27 reviewed; unfinished and duplicate task lists removed; commercial production gate preserved |

Earlier assessments remain historical records, not evidence of final
approval. No production authorization, provider integration, code
change or roadmap modification is introduced by this revision.

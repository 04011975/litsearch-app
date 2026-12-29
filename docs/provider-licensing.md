# LitSearch Provider Licensing Audit

Architecture scope: LitSearch v0.7.0

Document updated: 2026-12-29

Public provider documentation reviewed: 2026-12-29 (see source references
and review limitations below)

Commercial production status: NOT APPROVED — commercial compliance
assessment remains open.

## Purpose

This document tracks API access, commercial-use considerations,
content-licensing caveats and operational requirements for the external
scholarly data providers used by LitSearch.

The objective is to distinguish legitimate technical access from the
permissions needed to operate a sustainable commercial service.

The intended business models are:

- Subscription-based software as a service (SaaS) for researchers and
  institutions, including search, deduplication and export.
- Paid literature search services performed for individual clients or
  organizations, including delivery of bibliographic search results.

Both models require assessment. Offering an individual search function
without charge does not necessarily make its use in a paid downstream
workflow non-commercial.

This is an engineering and product-planning record based on publicly
available provider information. It is not legal advice, a contract
review, or a declaration of commercial-use clearance. Individual
agreements, applicable law and rights in third-party content may modify
the assessment.

## Approved provider scope

LitSearch v0.7.0 retains six primary literature retrieval sources:

- PubMed / NCBI
- Europe PMC
- OpenAlex
- Semantic Scholar
- Crossref
- DOAJ

OpenCitations is an existing metadata-enrichment provider for applicable
paper-detail requests. It is not a seventh retrieval source and does
not contribute publications to All Sources. PubMed also supplies MeSH
enrichment in applicable detail requests.

CORE and BASE are retained only in the historical provider-evaluation
record below. Neither is included in the approved retrieval architecture.

No additional provider integration or development workstream is introduced
by this document.

## Status definitions

The colors describe preliminary licensing risk for the specified data or
access mechanism, not complete commercial approval:

- **GREEN** — public provider documentation supports broad reuse of the
  specified data, including commercial reuse. API access conditions,
  third-party rights and product-level compliance still apply.
- **YELLOW** — use requires particular care concerning copyright,
  downstream content rights, access conditions or other limitations.
- **RED** — the applicable standard licence restricts contemplated
  commercial use, or a separate permission or agreement is necessary.
- **PENDING** — relevant terms, provider confirmation or implementation
  evidence remain unverified.

An operationally successful API request, an API key, free access or an
open-access indicator is not evidence that every commercial use is
permitted.

## Current providers

### PubMed / NCBI

**Status:** YELLOW

**LitSearch use:**

- Literature Search, identifier lookup and applicable title retrieval.
- Bibliographic metadata, abstracts and publication identifiers.
- MeSH retrieval and applicable MeSH detail enrichment.
- All Sources, deduplication, detail display and export.

**Current assessment:**

E-utilities provide programmatic access to PubMed. NLM's data-use
conditions require clear identification of NLM as the data source,
avoidance of implied endorsement, and either current redistributed data
or a conspicuous notice that redistributed data may not be current.

NCBI also requires software using E-utilities to present its disclaimer
and copyright notice to users. Its guidance distinguishes access to
bibliographic records from rights in publisher- or author-supplied
abstracts. NLM does not provide blanket permission to reproduce protected
abstracts.

**Commercial-use implication:**

Both intended business models must account for source acknowledgment,
currency notices, copyright and applicable processing restrictions.
Bibliographic retrieval can remain in the development architecture;
commercial display, caching and delivery of abstracts, including RIS
export, require separate assessment.

**Action before commercial production:**

- Verify required NCBI/NLM notices, attribution and data-currency
  disclosures in the actual user interface and applicable deliverables.
- Review abstract display, temporary storage, export and later AI use.
- Verify API-key usage, application identification and rate limits against
  the current E-utilities requirements.
- Document the permitted commercial workflow; retain the production gate
  until any required permissions are established.

**Official references:**

- https://www.ncbi.nlm.nih.gov/home/develop/api/
- https://www.ncbi.nlm.nih.gov/books/NBK25497/
- https://www.ncbi.nlm.nih.gov/About/disclaimer.html
- https://www.nlm.nih.gov/databases/download.html
- https://pubmed.ncbi.nlm.nih.gov/disclaimer/

---

### Europe PMC

**Status:** YELLOW

**LitSearch use:**

- Literature Search, applicable identifier and title lookup, detail
  retrieval and MeSH filtering.
- Bibliographic metadata, abstracts and open-access indicators.
- All Sources, deduplication and export.

**Current assessment:**

Europe PMC provides programmatic access to scholarly records. Its
copyright guidance distinguishes accessible material from the rights
to reproduce, redistribute or reuse the underlying content. Individual
articles can carry different licences; open availability does not
establish identical commercial reuse rights.

The copyright guidance was reviewed through the provider's development
mirror because the main copyright and developer pages could not be
retrieved during this review. The production terms and access conditions
must be reconfirmed before launch.

**Commercial-use implication:**

Separate bibliographic metadata from abstracts and linked full text in
both paid offerings. Do not treat every Europe PMC record as covered by a
single unrestricted commercial licence. Article-specific licence
information and the intended method of delivery matter.

**Action before commercial production:**

- Confirm current production API terms and permitted use for both models.
- Review metadata reuse, attribution, abstracts, caching and exports.
- Verify article-level licence information where required; this audit
  does not establish that the current Paper model captures all needed
  rights information.
- Review relevant API access and bulk-download rules.
- Keep full-text ingestion and AI interpretation outside the current
  implementation scope.

**Official references:**

- https://europepmc.org/developers
- https://europepmc.org/Copyright
- https://dev.europepmc.org/Copyright (provider development mirror;
  reviewed for copyright guidance)

---

### OpenAlex

**Status:** GREEN — OpenAlex CC0 metadata only; service conditions and
third-party content remain subject to review.

**LitSearch use:**

- Literature Search, applicable identifier and title lookup, detail
  retrieval and chronological retrieval.
- Bibliographic metadata, concepts and publication identifiers.
- All Sources, deduplication and export.

**Current assessment:**

OpenAlex describes its records as CC0 data that can be stored, displayed,
reused or redistributed, including in commercial products. The service
itself is governed separately by access arrangements, API keys, usage
budgets and paid plans. The provider's pricing documentation describes
free daily usage and paid capacity; those terms may change.

Licences for linked publications and full-text copies are distinct from
the licence of the OpenAlex catalogue.

**Commercial-use implication:**

The documented metadata licence supports broad reuse for both intended
business models, subject to the applicable service conditions and any
third-party rights. This favorable assessment is not a product-level
approval or permission to republish linked articles.

**Action before commercial production:**

- Confirm current service terms, authentication, rate limits and costs.
- Review expected API consumption for both paid offerings.
- Confirm the rights boundary for any third-party publication content or
  abstract representation requiring distinct treatment.
- Preserve retrieval provenance.

**Official references:**

- https://help.openalex.org/access/pricing/
- https://help.openalex.org/data/licenses/
- https://help.openalex.org/api/
- https://openalex.org/terms (full terms not retrievable in this review)

---

### Crossref

**Status:** GREEN for ordinary bibliographic metadata; YELLOW for
copyright-sensitive content, including abstracts.

**LitSearch use:**

- Literature Search, DOI lookup, applicable title lookup and details.
- Bibliographic metadata, identifiers and chronological retrieval.
- All Sources, DOI deduplication, abstract filtering and export.

**Current assessment:**

Crossref's metadata guidance distinguishes bibliographic facts and
Crossref-generated CC0 material from abstracts, for which authors or
publishers may retain copyright. The permission allowing Crossref to
distribute deposited abstracts does not itself establish downstream
commercial republication rights for LitSearch.

Crossref provides a public REST API and also offers paid service options
such as Metadata Plus. Access conditions and operational capacity are
distinct from the licence applying to the metadata.

**Commercial-use implication:**

Ordinary bibliographic data are a favorable basis for both business
models. Abstract display, caching and commercial delivery require their
own assessment. No requirement or entitlement to a particular paid API
plan is established by this document.

The accepted decision to retain an empty PMCID when unavailable, rather
than automatically enrich Crossref records through Europe PMC, remains
unchanged.

**Action before commercial production:**

- Confirm API identification, limits and service requirements.
- Review abstract handling and the distinction between factual metadata
  and protected content.
- Assess usage volume and whether additional service capacity is needed.
- Preserve retrieval provenance and relevant content rights.

**Official references:**

- https://www.crossref.org/documentation/retrieve-metadata/
- https://www.crossref.org/documentation/retrieve-metadata/rest-api/

---

### Semantic Scholar

**Status:** RED / PENDING — standard API licence is not sufficient
evidence of permission for either proposed commercial service.

**LitSearch use:**

- Relevance and chronological retrieval, applicable lookup and details.
- All Sources, metadata normalization, deduplication and export.

**Current assessment:**

The public AI2 API License Agreement limits the standard licence to
specified internal, non-commercial research or educational purposes.
Use beyond that scope, including commercial use, is directed to the
Expanded License process. The agreement also restricts redistribution
of access, API resale or repackaging, and other unauthorized uses. It
specifies source linking and branding obligations for public display.

A technically functioning connector or possession of an API key does
not establish that a SaaS offering or a paid search service is licensed.
The exact applicable agreement for LitSearch, including any expanded
terms, has not been supplied for examination.

**Commercial-use implication:**

Do not activate Semantic Scholar in either commercial offering unless
the necessary authorization for that specific workflow is established.
This includes downstream All Sources processing and client exports
containing Semantic Scholar-derived data; blending records with other
sources does not automatically remove applicable obligations.

Because the standard grant itself is limited, non-commercial and
public-facing development access should also be evaluated against the
actual agreement. This audit does not establish unrestricted permission
for current development use.

**Action before commercial production:**

- Establish the applicable API licence and clarify whether the existing
  key has any additional written permissions.
- Obtain appropriate written terms covering SaaS and paid search services,
  data presentation, merging, caching, export and attribution.
- Verify source links, branding requirements and credential handling
  against the applicable licence; rate limiting remains an independent
  operational requirement.
- If permission cannot be established, exclude restricted Semantic
  Scholar access and derived content from the commercial workflow.
  Any implementation decision remains subject to project approval.

**Historical operational note (August 2026):**

The earlier audit recorded HTTP 403 responses with the API key, HTTP 429
without it, and contact with Semantic Scholar support. Later development
records document operational rate-limit and retrieval validation, not
licence clearance. The original process-local limiter improvement is
not carried forward as a new task. This review has not retested the key
or verified the outcome of that support correspondence.

**Official references:**

- https://api.semanticscholar.org/license/
- https://www.semanticscholar.org/product/api#api-key-form

---

### DOAJ

**Status:** GREEN — DOAJ's stated CC0 metadata scope; rights in the
underlying works and third-party material remain distinct.

**LitSearch use:**

- Article retrieval, applicable identifier/title retrieval and details.
- Bibliographic metadata, identifiers, abstracts and open-access
  information where available.
- All Sources, local abstract filtering, deduplication and export.

**Current assessment:**

DOAJ's terms apply a CC0 waiver to its journal-level and article-level
metadata. Its metadata guidance confirms broad reuse without mandatory
DOAJ attribution and distinguishes that waiver from copyright in the
publications described by those records.

**Commercial-use implication:**

DOAJ's stated metadata waiver provides a favorable basis for both
business models. API access conditions and rights in the underlying
publications or third-party content still require attention. Open-access
status does not itself authorize every use of a linked work.

**Action before commercial production:**

- Confirm API access requirements and operational limits.
- Preserve source provenance and review the treatment of abstracts and
  any third-party material outside DOAJ's metadata waiver.
- Distinguish metadata export from republication of article content.
- Preserve the existing relevance-only retrieval and result-window
  architecture; no connector changes arise from this audit alone.

**Official references:**

- https://doaj.org/terms/
- https://doaj.org/docs/faq/
- https://doaj.org/api/

---

## Existing enrichment provider

### OpenCitations

**Status:** GREEN — OpenCitations CC0 citation data; API and product
conditions remain subject to review.

**LitSearch use:**

- DOI-based citation-count and reference-count enrichment in applicable
  paper details.
- Field-level enrichment provenance.

**Current assessment:**

OpenCitations identifies its datasets as CC0 and explicitly permits
commercial reuse. Its API documentation encourages access-token use for
applications; the applicable operational conditions must be verified for
the endpoint actually used by LitSearch.

Citation metadata are distinct from the original publication content.
Data licensing, website text licensing, brand usage and API operation
are separate matters.

**Commercial-use implication:**

The stated data licence is favorable for the existing enrichment use
in both business models. It does not authorize full-text redistribution
or establish production readiness.

**Action before commercial production:**

- Confirm applicable endpoint, authentication and limits.
- Preserve enrichment provenance and review presentation of citation
  and reference counts.
- Retain the existing detail-only enrichment scope; no bulk enrichment
  or additional enrichment export columns are introduced.

**Official references:**

- https://opencitations.net/
- https://opencitations.net/why-opencitations/
- https://api.opencitations.net/index/v2/ (current public Index API
  reference; the application's specific endpoint/version must be checked
  against the implementation)

---

## Preliminary commercial-use overview

The same conditional assessment applies to both proposed business models
unless a provider's applicable agreement establishes a difference.

| Provider | Paid SaaS | Paid literature search service | Principal unresolved requirement |
| --- | --- | --- | --- |
| PubMed / NCBI | YELLOW | YELLOW | Notices, source attribution and rights in abstracts |
| Europe PMC | YELLOW | YELLOW | Production terms and content-specific rights |
| OpenAlex | GREEN for stated CC0 metadata only | GREEN for stated CC0 metadata only | Service terms, third-party content and capacity |
| Crossref | GREEN for bibliographic facts; YELLOW for abstracts | GREEN for bibliographic facts; YELLOW for abstracts | Abstract permissions and access conditions |
| Semantic Scholar | RED / PENDING | RED / PENDING | Appropriate written licence and permitted downstream use |
| DOAJ | GREEN for stated CC0 metadata only | GREEN for stated CC0 metadata only | API conditions and non-metadata content rights |
| OpenCitations (enrichment only) | GREEN for stated CC0 citation data only | GREEN for stated CC0 citation data only | Applicable API conditions and provenance |

No row establishes complete approval to launch a paid LitSearch service.

## Historical provider evaluations — outside current scope

The following information is preserved from the August 2026 audit for
traceability. It is historical evidence, not a current terms review or
a prospective integration plan.

### CORE

Historical assessment: RED / PENDING.

The August 2026 audit recorded a 30-day non-academic trial API key with
an expiry date of 2026-09-14, a requirement for a licence beyond that
trial arrangement, and contact with CORE Enterprise about pricing and
licensing. Initial works-search access succeeded and rate limiting was
observed. No subsequent agreement or trial extension has been verified.

Current scope decision: CORE is not integrated into LitSearch v0.7.0.
No further implementation, trial or commercial negotiation is required
under the approved scope.

Historical references:

- https://core.ac.uk/services/api
- https://core.ac.uk/terms
- https://core.ac.uk/faq

### BASE

Historical assessment: RED.

The earlier audit referred to BASE Interface Guide version 1.29
(April 2026) and recorded a non-commercial-only API condition, a
mandatory API key, and a one-request-per-second limit. It also
recorded technical suitability for SOLR-style retrieval and rich
bibliographic metadata. The earlier conclusion was not to integrate
BASE for commercial purposes without permission.

Current scope decision: BASE is explicitly outside the approved
LitSearch retrieval architecture. The historical terms and limit have
not been reverified; no further integration or commercial negotiation
is planned.

Historical references:

- BASE Interface Guide, version 1.29, April 2026 (as recorded in the
  original audit)
- https://api.base-search.net/

## Provider strategy

Retain the six primary retrieval sources and existing detail-enrichment
architecture for the documented development scope, subject to applicable
provider terms. Do not equate this design decision with authorization
for commercial use.

The metadata reuse position is favorable for the specified OpenAlex,
Crossref, DOAJ and OpenCitations data. PubMed and Europe PMC remain
methodologically important; content-specific limitations require review.
Semantic Scholar presents an explicit commercial licensing barrier
under the public standard agreement.

Existing scope decisions do not create an obligation to retain an
unlicensed provider in a commercial service. A future decision to
change commercial source availability must be assessed separately; no
source has been disabled or implemented by this document.

## Engineering and product compliance requirements

Before commercial production, record for each applicable provider:

- Official access terms and any individual agreement, including the
  applicable version and date.
- Commercial permissions for both intended business models.
- Authentication, identification, pricing and rate-limit requirements.
- Rights affecting factual metadata, abstracts and full-text content.
- Permitted storage, cache retention, reuse and downstream delivery.
- Attribution, notices, branding and source-link requirements.
- Export and redistribution conditions, including mixed-source results.
- Required permissions, unresolved restrictions and supporting evidence.

The existing API Licensing Matrix
(`docs/compliance/api-licensing-matrix.md`) is the structured compliance
record. This audit provides provider-specific background and does not
replace the matrix.

### Application-specific boundaries

The current architecture uses a canonical Paper model, cross-source
deduplication and metadata merging, temporary Redis state, and
asynchronous CSV, RIS and XLSX export workflows. The commercial review
must consider each stage separately.

- Search and detail views may display abstracts even where the standard
  bulk CSV/XLSX schema does not contain them.
- RIS can include abstracts where available. Any commercial delivery of
  RIS records therefore requires consideration of content rights.
- Snapshot and export caches are temporary operational storage; their
  temporary nature alone is not proof of permission to store content.
- Retrieval-source provenance and enrichment provenance assist
  traceability but are not a complete field-level rights inventory.
- Merging records, normalizing fields or supplying a download link does
  not itself establish a right to reuse restricted content.
- AI-assisted interpretation, full-text ingestion and commercial
  deployment remain separate from the current deterministic retrieval
  scope. Any future processing requires its own applicable assessment.
- Security, privacy, credentials and production readiness remain subject
  to the existing commercial production gate.

The listed items represent the existing roadmap compliance obligations,
not new feature commitments.

## Review trigger

Review this audit before commercial deployment or material changes to
the intended use, when provider conditions or access arrangements
change, before introducing separately approved AI/content-processing
features, and periodically when preparing major releases.

## Review limitations and current decision

Public provider documentation was reviewed on 29 December 2026.
The production Europe PMC pages and full OpenAlex terms could not be
retrieved; the corresponding access terms remain to be confirmed.
No provider was contacted during this review. No individual agreement,
commercial quote, provider correspondence, runtime compliance control,
key status, or user-facing attribution implementation was independently
verified. Historical CORE and BASE information is intentionally not
represented as a current assessment.

Functional acceptance of Step 209 / SI-03 and Step 210 is separate from
licensing and commercial production approval.

Commercial production therefore remains pending. No new integrations,
code changes or roadmap changes are introduced by this audit.

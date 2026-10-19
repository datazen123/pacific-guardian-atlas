# Validation: Google AI-mode "IDRM" architecture advice vs Pacific Guardian Atlas (PGA)

Date: 2026-10-19 · Scope: read-only review of repo + primary sources + live endpoint probes (curl -I, 2026-10-19)

## 0. Bottom line

- The advice is written for a **hard-real-time edge alerting system** (RTUs, sirens, EEW actuators). PGA is a **batch/near-real-time evidence lake** in Python + PostGIS that drives no actuators.

- Two of its points are sound principles PGA already half-follows:
  - keep LLMs out of any trigger path
  - keep anything safety-critical deterministic

- Most of the rest is **misapplied** at PGA's scale (minutes-to-days cadence), and several claims are **technically wrong**:
  - CAP is XML (binary is only an optional ASN.1 encoding)
  - Protobuf is not zero-copy
  - SeedLink/miniSEED are already binary standards; wrapping them in Protobuf adds a custom format
  - a message queue is not an air gap

- None of the advice addresses the owner's actual problem: **API drift tolerance with near-zero maintenance tokens and human-approved source onboarding.** Section 3 covers that.

## 1. Claim-by-claim verdicts

| # | Claim | Verdict | Evidence | Applies to PGA? |
|---|---|---|---|---|
| 1 | IDRM telemetry is binary: SeedLink, MiniSEED, CAP XML, Modbus | **Partly correct / sloppy** | miniSEED is binary (https://docs.fdsn.org/projects/miniseed3/); SeedLink is a binary-framed TCP protocol carrying miniSEED (https://docs.fdsn.org/projects/seedlink/en/latest/protocol.html). CAP 1.2's *primary* form is an XML document, with an optional ASN.1 PER compact binary encoding (CAP 1.2 §2.1, §3.5: https://docs.oasis-open.org/emergency/cap/v1.2/CAP-v1.2-os.html). Modbus is industrial control and has no role in any of PGA's 8 sources. | **No.** None of PGA's 8 sources speak SeedLink or Modbus. Hi-net serves WIN32 files over HTTPS after login. JMA is Atom + XML. The rest are JSON/XML/HTML/CSV/PDF. |
| 2 | Text-vs-binary mismatch = HIGH risk; fix with zero-copy Protobuf/FlatBuffers | **Wrong + misapplied** | Protobuf is not zero-copy: its docs only mention `CodedInputStream` to avoid buffer copies and say it "is not designed to handle large messages" (https://protobuf.dev/programming-guides/techniques/). FlatBuffers is zero-copy: "access the data directly without unpacking or parsing" (https://flatbuffers.dev). Transcoding standard miniSEED into a custom Protobuf schema loses interoperability with ObsPy, SeisComP and FDSN tooling. | **No.** Keep native formats in the raw lake (WIN32/miniSEED/XML bytes). Normalize to Parquet/PostGIS. Serialization speed is irrelevant at PGA's cadence. |
| 3 | POSIX text pipes cause jitter on low-power RTUs → shared-memory zero-copy queues | **Correct in its niche, misapplied** | Context-switch cost matters only at kHz sample rates on constrained hardware. PGA's fastest source (JMA high-frequency feed) updates once per minute (https://xml.kishou.go.jp/xmlpull.html). | **No.** PGA runs on cloud runners or a laptop, at minute-to-day cadence. |
| 4 | "Worse is better" unacceptable at edge actuators; use MISRA C / embedded Rust; WiB only for dashboards | **Correct principle, sloppy framing** | Safety-related E/E/PE systems fall under IEC 61508 (SIL levels; https://www.iec.ch/functional-safety). MISRA C is the usual coding standard there (https://misra.org.uk). Gabriel's "worse is better" is about adoption of simple designs, not about determinism. | **Later.** Only if PGA ever drives sirens or actuators, which is out of scope today. Then it needs a certified path, not just a language choice. |
| 5 | LLM loops add seconds of non-deterministic latency → disconnect AI from alert trigger paths | **Correct** | Real EEW keeps decisions in deterministic algorithms. ShakeAlert: EPIC/FinDer → Solution Aggregator → Decision Module checks publication thresholds (https://www.shakealert.org/system-information/shakealert-system-algorithms/; USGS OFR 2014-1097). | **Yes, already partly true.** The `safety/` gate is LLM-extract, deterministic-validate. Caveat: `safety/escalation.py` describes "auto-execute → dispatch immediately". Keep that path disabled or simulated, and document that no LLM output can reach it unvalidated. |
| 6 | Text parsing only at edge-to-cloud ingress | **Correct, trivially** | Standard ingest pattern: parse once at the boundary into a typed model. | **Yes.** Parse once at ingest into versioned typed records. Store raw bytes alongside. |
| 7 | Bounded HAL with mmap; static memory; bounded loops | **Correct for embedded C, misapplied** | MISRA/IEC 61508 practice. Meaningless in CPython. | **Later / no.** The useful translation for PGA is bounded resources: timeouts, max response size, max pages, retry caps. config.yaml already has timeouts and retries. |
| 8 | "Zero-state parsimony" to avoid i-cache misses | **Wrong / jargon** | Not a recognized term. i-cache optimization is irrelevant for an I/O-bound Python ETL. | **No.** |
| 9 | Immutable config via compile-time static maps instead of JSON/YAML | **Misapplied** | Python has no compile time. Immutability is achievable another way: load YAML once, validate with a schema (pydantic), freeze, and version in git. | **Partly.** Adopt "validated, frozen, versioned config". Reject "no YAML". |
| 10 | Failsafe deterministic recovery | **Correct** | General reliability practice. | **Yes,** as idempotent re-runs: content-hash dedupe and cursor/watermark per source, so a crashed run can simply re-run. |
| 11 | Shared-memory ring buffers for telemetry IPC | **Correct in niche, misapplied** | Earthworm uses shared-memory "rings" for waveform IPC (ShakeAlert testing docs mention "earthworm rings/modules"). | **No.** PGA has no streaming waveform IPC. |
| 12 | "Air-gap" AI via async message queues | **Wrong use of term; idea partly right** | An air gap is physical/logical network isolation (NIST: https://csrc.nist.gov/glossary/term/air_gap). A queue is a decoupling channel, not isolation. Real EEW does use brokers between modules: ShakeAlert ran ActiveMQ brokers linking waveform processors, associators and the Decision Module (AGU FM15 abstract: https://agu.confex.com/agu/fm15/webprogram/Paper63437.html). | **Yes, reframed.** Use one-way data flow: LLM jobs read from the lake and write only to a `proposals` table or PR. They have no write path to canonical tables or alert outputs. |
| 13 | Limit AI to post-disaster logistics, damage assessment, planning | **Reasonable** | Consistent with #5. | **Yes.** Also allow the LLM offline in dev tooling (adapter-patch drafts), never in steady-state ingest. |

**Unmentioned but important facts:**

- **JMA public XML is pull-only.** PUSH ended 2020-09-01 (https://xml.kishou.go.jp/).
  - Latency is at least about 1 minute of polling.
  - PGA must never present itself as an EEW channel.
  - Real-time EEW distribution goes through JMBSC (気象業務支援センター) licensed feeds.

- **Hi-net prohibits redistribution** (https://www.hinet.bosai.go.jp/about_data/?LANG=en).
  - The public repo and any public lake must not republish raw waveforms.
  - Store them privately, publish derived products only, and acknowledge sources.

## 2. Real formats, push/pull and cadence per source

Probed live 2026-10-19 unless marked "doc".

| Source | Real interface / format | Push? | Auth | Practical cadence | Notes |
|---|---|---|---|---|---|
| 1 JMA 防災情報XML | Atom feeds at `https://www.data.jma.go.jp/developer/xml/feed/{regular,extra,eqvol,other}[_l].xml` linking to individual JMA XML telegrams (気象庁防災情報XML, own schema, not CAP). High-frequency feeds update every minute (≥10 min window). `_l` feeds update hourly (several days of entries). | **No** (PUSH ended 2020-09-01) | None | **Hourly `eqvol_l.xml` + `extra_l.xml`** fits GitHub cron. Optional 5–10 min `eqvol.xml` poll if near-real-time is wanted (GHA min 5 min, often delayed). | Live headers: `ETag`, `Last-Modified`, `max-age=60` → use conditional GET. Doc: IP block at ≥10 GB/day; don't re-fetch entries you have. Real drift event: on 2026-11-04 the full-content stylesheet output changes from Shift-JIS to UTF-8. `www.jma.go.jp/bosai/quake/data/list.json` is undocumented (website backend). Treat it as optional and fragile. |
| 2 NIED Hi-net / MOWLAS | Continuous waveforms in **WIN32** files, 1-min segments, plus channel tables. HTTPS download after free login, 50 MB per request. Event catalogs (JMA unified hypocenters) also downloadable. HinetPy is the de facto client. | No | **Registration required** | **Daily** catalog sync. Waveforms on demand per event, not continuous. | No redistribution, so keep raw data private (not in a public repo or GH artifacts). Login page is EUC-JP HTML, so screen-scraping is fragile. Prefer HinetPy and pin its version. Hi-net SeedLink is not publicly offered (not verified for MOWLAS-wide). |
| 3 J-SHIS | REST GET `https://www.j-shis.bosai.go.jp/map/api/<postfix>` (e.g. `pshm/<ver>/meshinfo.json`, `sstrct/*/meshinfo.*`). Output JSON/XML/GeoJSON/GML. Bulk mesh downloads are versioned yearly. API list: https://www.j-shis.bosai.go.jp/en/api-list | No | None | **Monthly** check of the model-version list. Re-pull only on a new version (models update roughly yearly). | Bare `/map/api/` returns 403 (expected). Contract key is the version string in the URL. |
| 4 MLIT | MLIT Data Platform (`https://www.mlit-data.jp/`) API (account required). 川の防災情報 / 水文水質DB (`www1.river.go.jp`, HTML/CSV). GSI ハザードマップポータル tiles (`disaportal.gsi.go.jp`, static tiles). | No | DPF: account/API key | River/road status: **30–60 min** while active, else daily. Hazard tiles: **monthly** (ETag present). | Current `mlit_client.py` targets generic www.mlit.go.jp, which is not a data API. Pick DPF API as the primary contract. |
| 5 Cabinet Office | `https://www.cao.go.jp/rss/news.rdf` (RSS 1.0, live 200, ETag) plus HTML/PDF on bousai.go.jp (no feed found). | No | None | **Daily** | **Bug:** `clients/cabinet_office_client.py` uses `https://www.cas.go.jp/jp/pages/feed.xml`, which returns **404**. bousai.go.jp has no RSS, so use page fingerprinting with ETag/Last-Modified (the home page sends both). |
| 6 e-Gov データポータル | **CKAN API** `https://data.e-gov.go.jp/data/api/3/action/package_search` (JSON, 18,826 datasets live) | No | None | **Daily** incremental: `fq=metadata_modified:[<watermark> TO *]` | Missing from config.yaml and has no client yet. |
| 7 J-STAGE / CiNii | J-STAGE WebAPI `https://api.jstage.jst.go.jp/searchapi/do` (XML/Atom). CiNii Research OpenSearch `https://cir.nii.ac.jp/opensearch/...&format=json` (JSON-LD-ish). Repo also uses Crossref and OpenAlex (JSON). | No | CiNii: appid recommended (verify) | **Weekly** (daily at most) | `jstage_cinii_client.py` points CiNii at `api.nii.ac.jp/ncid`, which looks wrong. Verify against CiNii docs. |
| 8 NIED CKAN / SIP4D | **CKAN 2.x** `https://ckan.bosai.go.jp/api/3/action/*` (live; has harvest, datastore and spatial extensions) | No (CKAN has no webhooks here) | Public read; keycloak for write | **Daily** incremental by `metadata_modified`. Event-driven bursts after major quakes. | Same adapter as e-Gov (both are CKAN), so one generic client covers two sources. |

**Cadence summary:**

- No PGA source offers push today.

- Everything is pull plus conditional GET or watermark.

- Hourly (JMA) is the tightest cadence that matters for an evidence lake.

## 3. Recommended ingestion architecture for PGA

### 3.1 Shape

- **One adapter per interface type, not per agency:**
  - `AtomFeedAdapter` (JMA)
  - `CkanAdapter` (e-Gov, SIP4D)
  - `RestJsonAdapter` (J-SHIS, CiNii, J-STAGE, Crossref, OpenAlex, MLIT DPF)
  - `RssAdapter` (Cabinet Office)
  - `PageFingerprintAdapter` (bousai.go.jp HTML/PDF)
  - `HinetPyAdapter` (private, credentialed)

- **Declarative source registry** (`sources.yaml`, validated by pydantic, frozen at load). Per source:
  - URL
  - adapter type
  - cadence
  - auth env var name
  - license/redistribution flag
  - contract file path
  - watermark field

- **Each run is idempotent.** It follows this sequence:
  - conditional GET (`If-None-Match` / `If-Modified-Since`)
  - store raw bytes under a content-addressed path (sha256)
  - parse to a typed record
  - upsert by natural key
  - advance the watermark only on success

- **Bounded everything:**
  - timeout
  - max bytes
  - max pages
  - retries with jitter
  - per-host rate limit
  - honor JMA's "don't re-fetch" rule

### 3.2 Contract testing and drift detection (the API-change tolerance piece)

- **Contract per source** = committed snapshot of:
  - a JSON Schema (or XSD/XPath set for XML) of the fields PGA uses
  - a **shape fingerprint**: hash of the sorted key paths and types (XML: element paths + namespaces + JMA `InfoKind`/`InfoKindVersion`)
  - a small golden sample response (fixture)

- **Tolerant reader:**
  - Parse only the fields you need.
  - Ignore unknown additions, as FDSN miniSEED 3 itself mandates tolerating unknown extras.

- **Drift classes:**
  - **Additive** (new optional fields): log the event and keep ingesting.
  - **Breaking** (required path missing, type change, HTTP 404/410, encoding change, new JMA `InfoKindVersion`): quarantine the raw payload, stop advancing the watermark for that source, open a **GitHub Issue** labeled `drift:<source>` with a diff of old vs new fingerprint and the sample. **Never auto-fix.**
  - **Silent** (200 OK but zero records for N runs when history says otherwise): treat as an issue. Volume baselines catch this.

- **Weekly canary job:** hits each source with a fixed query and compares against the fingerprint, so drift is caught even for sources with no new data.

- **Mock-based unit tests:**
  - CI tests run against the fixtures, so contract tests cost zero network.
  - A separate job does live checks.

### 3.3 Scheduling (laptop can sleep)

- **GitHub Actions cron** in the public repo:
  - `hourly` → JMA `_l` feeds
  - `daily` → CKAN x2, Cabinet RSS/fingerprints, catalog
  - `weekly` → papers, canaries
  - `monthly` → J-SHIS versions, GSI tiles

- **GHA constraints** (https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows):
  - minimum 5-minute interval
  - runs can be delayed under load
  - **scheduled workflows auto-disable after 60 days without repo activity in public repos**
  - Mitigation: the run commits a tiny state/heartbeat file, or an issue is raised on disable.

- **Where to keep state** (free options):
  - watermarks and ETags in a small JSON in a `state` branch, or GH Actions cache
  - the lake in free Postgres (Neon/Supabase free tier) or Parquet in object storage (Cloudflare R2 free tier)
  - Verify current free-tier terms before choosing.

- **Hi-net credentials and raw waveforms:** keep them **out of the public repo's Actions**.
  - Use a private repo or a self-hosted runner, with secrets only there.
  - Licensing forbids redistribution.

### 3.4 Human-in-the-loop for new primary sources

- **Discovery is deterministic:**
  - CKAN `package_search` for new orgs/datasets matching ontology keywords
  - new links/domains seen in Cabinet Office/JMA documents
  - new JMA `InfoKind` values

- **Each candidate becomes a GitHub Issue** using a template:
  - URL
  - publisher
  - license
  - format probe (content-type, sample)
  - proposed adapter type

- **Onboarding requires an explicit maintainer action:**
  - add a `sources.yaml` entry and a contract file via PR
  - CODEOWNERS review
  - Nothing ingests until merged.

### 3.5 Where an LLM is acceptable

- **Zero LLM tokens in steady state.**
  - Scheduling, fetching, parsing, validation and drift detection are all deterministic code.

- **Acceptable, offline, human-gated:**
  - **Drafting an adapter patch** when a `drift:` issue opens. It is triggered manually; the output is a PR that must pass contract tests and get human review.
  - **Summarizing/triaging a candidate-source issue**, e.g. reading a Japanese license page. Advisory only.
  - **Entity extraction from documents** (the existing `safety/` pattern). Output goes to a staging table with deterministic validation, never to canonical or alert outputs.

- **Not acceptable:**
  - any LLM in the fetch → parse → upsert loop
  - auto-merging LLM patches
  - any path from LLM output to the `escalation.py` "auto-execute/dispatch" branch

- **Repo hygiene:**
  - `config.yaml` names `evidence_extraction_model: "claude-3-sonnet"`, which is a retired model id. Pin a current id, and only in the offline extraction job.

## 4. Adopt now / later / reject

**Adopt now:**

- Keep LLMs out of every trigger and ingest path (#5, #13). Reframe "air-gap" as one-way data flow with proposals-only writes (#12).

- Parse once at ingress into typed records, and keep raw bytes (#6).

- Validated, frozen, git-versioned config, not "compile-time maps" (#9).

- Deterministic, idempotent recovery: watermarks, content-hash dedupe (#10).

- Bounded resources as timeouts, size caps and retry caps (Python translation of #7).

- Keep native standard formats (WIN32/miniSEED/JMA XML/CAP if it ever appears) in raw storage. Use ObsPy/HinetPy, not custom Protobuf (corrects #1–2).

**Adopt later** (only if PGA ever drives real-time alerts or edge hardware):

- A deterministic edge actuator path under IEC 61508 / MISRA C or embedded Rust, with certification (#4).

- Zero-copy serialization (FlatBuffers/Cap'n Proto, not Protobuf) and shared-memory rings for kHz telemetry IPC (#2, #3, #11).

- Static allocation, bounded loops, mmap HAL on RTUs (#7).

- A licensed real-time feed (JMBSC, or SeedLink from a network that offers it) instead of polling.

**Reject:**

- "Zero-state parsimony" / i-cache tuning (#8). It is not a real practice and is irrelevant to Python ETL.

- Replacing YAML/JSON config with compile-time maps in a Python platform (#9 as stated).

- Protobuf as a "zero-copy" fix, and wrapping standard seismic binaries in a custom schema (#2).

- Treating text pipes as a risk at PGA's minute-to-day cadence (#3).

- Calling a message queue an "air gap" (#12 terminology).

## 5. Repo issues found in passing

- `clients/cabinet_office_client.py`: `https://www.cas.go.jp/jp/pages/feed.xml` returns **404**. Use `https://www.cao.go.jp/rss/news.rdf`.

- `config.yaml` has pipelines for only 5 sources. e-Gov, J-SHIS and SIP4D CKAN are missing despite the README's "8 sources".

- `config.yaml` sets `nied.fetch_waveforms: true` with no note about registration or redistribution limits.

- `safety/escalation.py` and the status doc describe "dispatch immediately" on auto-pass. Label it simulation-only.

- `sources/*` directories are empty, so clients are stubs (consistent with the brief).

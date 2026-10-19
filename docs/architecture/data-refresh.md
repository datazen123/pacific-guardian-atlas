# Data refresh design (planned)

Goal: every source stays current with **zero LLM tokens in steady state**, survives upstream API changes without silent breakage, and never adds a new source without a person approving it.

Background and evidence: [2026-10-19 validation of external IDRM architecture advice](2026-10-19-idrm-advice-validation.md).

## Principles

- **Deterministic and idempotent.** Conditional GET (ETag / Last-Modified) → store raw bytes by sha256 → parse to typed records → upsert by natural key → advance the watermark only on success.
- **One adapter per interface type, not per agency:** Atom feed (JMA), CKAN (e-Gov, SIP4D), REST/JSON (J-SHIS, CiNii, J-STAGE, OpenAlex, MLIT), RSS (Cabinet Office), page fingerprint (bousai.go.jp HTML/PDF), HinetPy (private, credentialed).
- **Declarative registry.** `sources.yaml` lists each source's URL, adapter, cadence, auth env var, licence/redistribution flag, contract path and watermark field. Validated with pydantic at startup, frozen, versioned in git.
- **Keep native formats raw** (JMA XML, WIN32, miniSEED). No custom re-encoding.
- **Bounded:** timeouts, byte caps, page caps, retry caps with jitter, per-host rate limits.
- **No push exists** for any of the 8 public sources (JMA XML push ended 2020-09-01), so everything is polled. The Atlas is a record, never an early-warning channel.

## Cadence

| Source | Cadence |
|---|---|
| JMA XML feeds | hourly |
| MLIT river / road status | 30–60 min while an event is active, else daily |
| Cabinet Office RSS, e-Gov CKAN, SIP4D CKAN, NIED catalog | daily |
| J-STAGE / CiNii / OpenAlex | weekly |
| J-SHIS hazard model versions | monthly |

## API-change tolerance

- Each source has a **contract**: a schema of the fields we use, a shape fingerprint (sorted key paths + types; for JMA XML also `InfoKind` / `InfoKindVersion`), and a golden sample.
- **Tolerant reader:** parse only needed fields; ignore additions.
- **Drift classes:**
  - Additive → log and continue.
  - Breaking (missing required path, type change, 404/410, new `InfoKindVersion`) → quarantine the payload, freeze the watermark, open a GitHub issue `drift:<source>` with the fingerprint diff. Never auto-fix.
  - Silent (200 OK but zero records for N runs against history) → open an issue.
- **Weekly canary** queries every source even when nothing is new.
- Unit tests run on fixtures (no network); a separate job runs live checks.

## Human in the loop

- New candidate sources (e.g. from CKAN catalog diffs) open a review issue. Nothing is ingested until a person merges a PR adding it to `sources.yaml`.
- Reviewers: the project lead first, then volunteer domain experts.
- An LLM may only be used offline to **draft** an adapter fix as a PR for human review. It never writes to the lake or the trigger path.

## Running without a laptop

- GitHub Actions cron (minimum 5-min interval; runs can be delayed). Scheduled workflows in public repos switch off after 60 days without activity, so each run commits a small heartbeat/state file.
- State (watermarks, ETags) in a `state` branch; lake in a free hosted Postgres or Parquet in object storage (check free-tier terms first).
- **Hi-net** needs registration and forbids redistribution: credentials and raw waveforms stay out of this public repo's Actions (private repo or self-hosted runner).

## Known repo fixes before building

- Cabinet Office feed URL in `clients/cabinet_office_client.py` returns 404; use `https://www.cao.go.jp/rss/news.rdf`.
- `config.yaml` covers 5 of 8 sources (e-Gov, J-SHIS, SIP4D missing) and names a retired model id.
- Label the "dispatch immediately" branch in `safety/escalation.py` as simulation-only.

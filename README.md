# Pacific Guardian Atlas
## Evidence-First, Reproducible Earthquake Resilience Research Infrastructure

Canonical data platform for Japan's disaster ecosystem. Integrates 8 authoritative sources into a unified evidence lake serving policy analysis, scientific research, and operational response.

---

## The 8 Core Data Sources

| Tier | Source | Coverage | Priority |
|------|--------|----------|----------|
| 1 | JMA (Japan Meteorological Agency) | Live earthquakes, EEW, tsunami, warnings | 🟢 Highest |
| 2 | NIED MOWLAS / Hi-net | Waveforms, station data, catalogs (1997+) | 🟢 Highest |
| 3 | J-SHIS | Seismic hazard maps, fault models, GIS layers | 🟢 Highest |
| 4 | MLIT Disaster Portal | Roads, rivers, landslides, logistics, infrastructure | 🟢 Highest |
| 5 | Cabinet Office | Policy, committee minutes, disaster reports | 🟢 Highest |
| 6 | e-Gov Open Data | Government datasets & metadata | 🟢 Highest |
| 7 | CiNii + J-STAGE | Research papers, academic publications | 🟢 Highest |
| 8 | NIED CKAN / SIP4D | Disaster datasets, metadata catalog | 🟢 Highest |

---

## Repository Structure

```
pacific-guardian-atlas/
├── schemas/
│   ├── 01_foundation.sql          # Core tables: events, organizations, documents
│   ├── 02_sources.sql              # Source-specific tables (JMA, NIED, MLIT, etc)
│   └── evidence_object.json        # JSON schema for extracted evidence
│
├── sources/
│   ├── jma/                        # JMA XML feed ingestion
│   ├── nied/                       # NIED MOWLAS, Hi-net, J-SHIS clients
│   ├── mlit/                       # MLIT infrastructure & logistics APIs
│   ├── cabinet/                    # Cabinet Office document harvester
│   └── jstage/                     # J-STAGE/CiNii research pipeline
│
├── ontology/
│   └── disaster_vocabulary.yaml    # Standardized disaster domain vocabulary
│
├── clients/
│   ├── jma_client.py               # JMA earthquake event client
│   ├── nied_client.py              # NIED waveforms & station data client
│   ├── mlit_client.py              # MLIT infrastructure status client
│   ├── cabinet_office_client.py    # Cabinet Office document harvester
│   └── jstage_cinii_client.py      # Research paper ingestion clients
│
├── pipelines/
│   ├── ingestion_orchestrator.py   # Main coordinator (runs all 5 pipelines)
│   └── __init__.py
│
├── evidence/
│   └── (extracted claims & consensus clusters)
│
├── config.yaml                     # Pipeline configuration & scheduling
└── README.md                       # This file
```

---

## Database Schema Overview

### Foundation Tables
- **events** — Canonical earthquake timeline (live + historical, 1995–present)
- **documents** — Government policies, committee minutes, reports
- **evidence_objects** — Extracted claims from documents
- **organizations** — Government agencies, research institutions

### Source-Specific Tables
- **jma_feed_log** — Ingestion timestamps and feed status
- **nied_waveforms** — Seismic waveform index (millions of records)
- **nied_stations** — Network station metadata & coordinates
- **hazard_layers** — GIS hazard map metadata & geometries
- **infrastructure** — Road closures, bridges, ports, rivers (geo-indexed)
- **research_papers** — Academic papers with DOI, authors, keywords

See `schemas/01_foundation.sql` and `schemas/02_sources.sql` for complete schema.

---

## The 5 Core Ingestion Pipelines (v0.1)

### 1. JMA Event Pipeline
**What:** Canonical earthquake timeline  
**Frequency:** Hourly (live) + periodic historical backfill  
**Output:** `events` table (every earthquake since 1995)  
**Coverage:** 
- Live: Earthquake, EEW, tsunami warnings (seconds latency)
- Historical: Complete JMA catalog (1995–present)

```python
from clients.jma_client import JMAClient
jma = JMAClient()
recent = jma.fetch_recent_earthquakes(limit=100)
historical = jma.fetch_historical_catalog(start_date, end_date)
```

### 2. Cabinet Office Evidence Pipeline
**What:** Official disaster policy documents & committee analysis  
**Frequency:** Daily (RSS) + weekly (document scrape)  
**Output:** `documents` + `evidence_objects` tables  
**Coverage:**
- Basic Disaster Management Plan
- Nankai Trough Working Group minutes
- Noto review committees & analysis
- Annual disaster white papers
- Budget requests & cabinet recommendations

```python
from clients.cabinet_office_client import CabinetOfficeClient
cabinet = CabinetOfficeClient()
rss_feeds = cabinet.fetch_rss_feeds()
nankai_wg = cabinet.fetch_nankai_trough_working_group_minutes()
noto_review = cabinet.fetch_noto_review_working_group()
```

### 3. NIED Research Pipeline
**What:** Seismic science data: waveforms, station networks, hazard maps  
**Frequency:** Weekly  
**Output:** `nied_waveforms`, `nied_stations`, `hazard_layers` tables  
**Coverage:**
- MOWLAS + Hi-net network (thousands of stations)
- Waveform archives (millions of files)
- JMA unified catalog (validated)
- J-SHIS GIS layers (active faults, liquefaction, amplification)

```python
from clients.nied_client import NIEDClient
nied = NIEDClient()
stations = nied.fetch_station_metadata(network="Hi-net")
waveforms = nied.fetch_waveforms(event_id="2024XXXXX")
catalog = nied.fetch_earthquake_catalog(start_date, end_date)
```

### 4. MLIT Infrastructure Pipeline
**What:** Operational infrastructure status during disasters  
**Frequency:** Every 30 minutes (during emergencies) / hourly (normal)  
**Output:** `infrastructure` table (geo-indexed)  
**Coverage:**
- Road closures & damage
- Bridge inventory & status
- River water levels & flood risk
- Port operations
- Railway disruptions
- Power/water/gas lifelines

```python
from clients.mlit_client import MLITClient
mlit = MLITClient()
roads = mlit.fetch_road_closures()
rivers = mlit.fetch_river_gauges()
landslides = mlit.fetch_landslide_alerts()
```

### 5. J-STAGE/CiNii Research Pipeline
**What:** Academic frontier: published research on disaster science  
**Frequency:** Daily  
**Output:** `research_papers` table + researcher graph  
**Coverage:**
- Journal of Disaster Research
- Journal of Natural Disaster Science
- JAEE, JSCE Disaster Engineering
- Earthquake-related papers (OpenAlex for researcher graphs)

```python
from clients.jstage_cinii_client import JSTAGEClient, CiNiiClient
jstage = JSTAGEClient()
papers = jstage.search_papers(["earthquake", "SIP4D", "Noto"])

cinii = CiNiiClient()
papers_jp = cinii.search_papers(["地震", "防災", "復旧"])
```

---

## Running the Pipelines

### Full Orchestration
```python
from pipelines.ingestion_orchestrator import IngestionOrchestrator

orchestrator = IngestionOrchestrator("postgresql://user:pass@localhost/pacific_guardian")
results = orchestrator.run_all_pipelines()
orchestrator.save_execution_log("ingestion_run.json")
```

### Individual Pipelines
```python
# Just JMA events
orchestrator._run_jma_pipeline()

# Just research papers
orchestrator._run_research_pipeline()

# Just MLIT infrastructure
orchestrator._run_mlit_pipeline()
```

---

## Configuration

See `config.yaml` for:
- Pipeline frequency & timeouts
- Retry policies
- Evidence extraction model
- Storage paths

Environment variables required:
```bash
export PG_USER=atlas_user
export PG_PASSWORD=<secure_password>
export PG_HOST=localhost
export PG_DATABASE=pacific_guardian
```

---

## MVP Capabilities (v0.1)

Using only these 5 pipelines + 8 sources, you get:

✅ **Earthquake events:** 1995–present (JMA + NIED)  
✅ **Strong-motion observations:** Millions of station records (MOWLAS)  
✅ **Government policy:** White papers, Nankai WG, Noto reviews, disaster plans  
✅ **Infrastructure operations:** Road closures, rivers, logistics, lifelines (MLIT)  
✅ **Seismic hazard maps:** Active faults, probabilistic hazard, liquefaction (J-SHIS)  
✅ **Academic frontier:** Disaster research papers (J-STAGE/CiNii/OpenAlex)  
✅ **Consensus extraction:** Recurring gaps & recommendations from policy docs  

This corpus supports:
- Disaster timeline reconstruction (any event: Noto, Tohoku, Kumamoto)
- Policy gap analysis (what wasn't done, should have been)
- Research frontier mapping (what's studied, what's missing)
- Infrastructure dependency graphs (earthquake → road closure → village isolated)
- State-of-resilience dossier (e.g., "State of Japan Earthquake Resilience 2026")

---

---

## Design docs

- [Data refresh design (planned)](docs/architecture/data-refresh.md): deterministic, zero-token ingestion with drift detection and human approval of new sources.
- [Validation of external IDRM architecture advice](docs/architecture/2026-10-19-idrm-advice-validation.md)

---

## Field notes

- [2026-10-19 — health-vulnerable people in evacuation](docs/field-notes/2026-10-19-health-vulnerable-evacuation.md): local government EHRs as the focal point, pilot in developed countries first, consolidated digital-health records as the precondition.

---

## Next Steps (v0.2+)

1. **Evidence Extraction Engine** — LLM + deterministic parsing for policy docs
2. **Consensus Graph** — Neo4j or PostgreSQL graphs connecting papers → projects → disasters
3. **GIS Integration** — Tile server for interactive hazard maps
4. **Researcher Graph** — Building expert network from affiliations & citations
5. **Atlas Web UI** — DIL/Next.js frontend for exploration & evidence review
6. **Health-vulnerability layer** — consent-based, aggregated flags from government EHRs for evacuation planning (see field notes)

---

## Ontology

See `ontology/disaster_vocabulary.yaml` for standardized terms:
- Event types (earthquake, tsunami, aftershock, etc)
- Hazard types (seismic_hazard, liquefaction, landslide, etc)
- Infrastructure types (road, bridge, hospital, shelter)
- Evidence types (gap, recommendation, finding, lesson_learned)
- Disaster phases (pre_disaster, warning, impact, response, recovery)
- Organization roles (JMA, NIED, MLIT, Cabinet Office, etc)

---

## Architecture Philosophy

> "Build an Evidence Lakehouse, not a document scraper."

Each layer is independent and reproducible:
- **Raw source layer:** XML, PDF, GeoJSON, RSS, CKAN feeds
- **Normalized records:** PostgreSQL + PostGIS
- **Evidence extraction:** LLM + deterministic parsers
- **Consensus graph:** Neo4j or PostgreSQL graph tables
- **UI layer:** Web frontend for analysis & exploration

Every future capability (consensus synthesis, Noto replay, human behavior analysis, infrastructure dependency graphs) can be derived from this same evidence lake instead of scraping repeatedly.

---

## Status

- ✅ Repository structure defined
- ✅ Database schema (foundation + sources)
- ✅ Ontology/vocabulary
- ✅ Client libraries for all 5 sources (stub implementations)
- ✅ Ingestion orchestrator
- ⏳ Implementation of actual API calls (next phase)
- ⏳ Evidence extraction engine
- ⏳ Consensus graph layer
- ⏳ Web UI


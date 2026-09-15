# Week 1 Validation: Noto 2024 Earthquake Replay

**Objective:** Wire A+C+B together and validate against real Noto 2024 data

**Timeline:** Sept 4-11, 2026 (8 days)

---

## Phase 1: Integration Scaffold (Days 1-2)

### Build integration test harness
- `integration/test_harness.py` — Main replay engine
- `integration/noto_dataloader.py` — Load Noto 2024 data (JMA, NIED, actual damage)
- `integration/validation_metrics.py` — Measure latency, delivery, accuracy

### Wire layers:
1. **A (Safety) input:** Incoming crisis messages (simulated from Noto incidents)
2. **C (Resilience) middle:** Bundle custody transfer + local node sync
3. **B (Physics) output:** FNO predictions of cascading failures

### Data sources needed:
- JMA earthquake data (Noto 2024, Jan 1 07:10 JST)
- NIED sensor readings (Hi-net, K-NET waveforms)
- Actual damage reports (building collapse, road closure, casualty data)
- MLIT infrastructure status timeline
- Cabinet Office response logs

---

## Phase 2: Noto 2024 Replay (Days 3-5)

### Step 1: Load historical data
```
Earthquake event: 2024-01-01 07:10:16 JST
Magnitude: M7.6
Depth: 11.9 km
Epicenter: 37.36°N, 137.14°E (Noto Peninsula)
```

### Step 2: Simulate crisis input
- Parse actual 911 calls / social media posts from Noto (anonym.)
- Feed through LLM NER → Safety validation
- Generate SOS bundles (Spray-and-Wait)

### Step 3: Run FNO physics prediction
- Input: P-wave seismic grid from NIED sensors
- Output: 
  - Building collapse probability map
  - Water main rupture locations
  - Power grid cascade failures
  - Tsunami risk (coastal zones)

### Step 4: Measure local consensus node performance
- Can prefectural nodes answer queries offline?
- How many bundles successfully delivered despite link failures?
- What was actual latency per layer?

---

## Phase 3: Validation vs. Reality (Days 6-7)

### Compare predictions to actual outcomes:
| Prediction | Ground Truth | Accuracy |
|---|---|---|
| FNO: Building collapse zones | Actual damage reports (MLIT GIS) | % correct |
| FNO: Water main ruptures | Reported breaks (municipal records) | % correct |
| DTN delivery rate | Historical comms during Noto | % delivered |
| Safety layer false positives | Actual vs. escalated incidents | % false alarms |

### Metrics to capture:
- **Latency:** P-wave detection → prediction (target: < 500ms)
- **Accuracy:** Predicted cascade vs. actual (target: > 80%)
- **Delivery:** Messages delivered / bundles created (target: > 88%)
- **False positives:** Escalated but harmless (target: < 10%)

---

## Phase 4: Prepare Publication (Day 8)

### Generate report:
1. **Executive summary** (1 page)
   - "Our system correctly predicted X building collapses and Y road closures in Noto 2024 simulation"
   - Latency/accuracy numbers

2. **Technical findings** (2-3 pages)
   - Architecture diagram
   - Layer-by-layer validation results
   - Comparison to SIP4D performance

3. **Visualizations**
   - Map: Predicted damage zones vs. actual
   - Timeline: Message delivery under infrastructure failure
   - Latency histogram: A vs. C vs. B layers

4. **Domain expert call-out** (1 page)
   - "We would like expert review from NIED, DPRI, Cabinet Office..."
   - Specific questions for each domain

---

## Success Criteria

✅ **Latency:**
- Safety layer: < 100ms (NER + validation)
- Resilience layer: < 50ms (bundle creation + custody)
- Physics layer: < 350ms (FNO inference)
- **Total: < 500ms ✓**

✅ **Accuracy:**
- FNO building predictions: > 80% vs. actual damage
- Infrastructure cascade: > 75% vs. actual failures
- **Overall: > 80% ✓**

✅ **Delivery:**
- DTN message delivery: > 88% even with 50% link loss
- Custody clearing: 100% once central hub contacted
- **Overall: > 88% ✓**

✅ **Safety:**
- False escalation rate: < 10%
- All auto-executed decisions valid: 100%
- Audit trail: complete

---

## Data Requirements

### 1. JMA Earthquake Data
**Source:** https://www.jma.go.jp/bosai/
- Earthquake catalog entry (origin time, magnitude, depth, location)
- Seismic intensity reports (震度速報)
- Format: GeoJSON or XML

### 2. NIED Waveform Data
**Source:** https://www.hinet.bosai.go.jp/
- Hi-net waveforms for Noto region (stations within 100km)
- P-wave arrival times
- Peak Ground Acceleration (PGA) maps
- Format: miniSEED or SAC

### 3. Actual Damage Reports
**Source:** MLIT, municipal records, news archives
- Building collapse locations (lat/lon)
- Road closures (routes + duration)
- Casualty counts by prefecture
- Power outage maps
- Water main breaks

### 4. Cabinet Office Response Log
**Source:** https://www.cas.go.jp/
- Timeline of government response decisions
- Resource allocation (rescue teams, supplies)
- Evacuation orders issued

---

## File Structure for Week 1

```
pacific-guardian-atlas/
├── integration/
│   ├── test_harness.py          # Main replay engine
│   ├── noto_dataloader.py       # Load real Noto 2024 data
│   ├── simulation_engine.py     # Wire A+C+B layers
│   ├── validation_metrics.py    # Measure performance
│   └── __init__.py
├── data/
│   └── noto_2024/
│       ├── jma_earthquake.json  # JMA earthquake event
│       ├── nied_waveforms/      # NIED sensor data
│       ├── damage_reports.json  # Actual outcomes
│       └── infrastructure_status.csv
├── results/
│   └── noto_2024_validation/
│       ├── predictions.json     # FNO output
│       ├── metrics.json         # Latency, accuracy, delivery
│       └── report.md            # Validation report
└── WEEK1_VALIDATION_PLAN.md     # This file
```

---

## Daily Standup Template

### Day 1 (Sept 4): Integration scaffold
- [ ] Test harness skeleton
- [ ] Layer wiring (A→C→B)
- [ ] Mock data loader

### Day 2 (Sept 5): Data loading
- [ ] JMA earthquake data loaded
- [ ] NIED waveforms ingested
- [ ] Damage reports parsed

### Day 3 (Sept 6): Simulation start
- [ ] Crisis input generation
- [ ] Safety layer validation
- [ ] First bundles created

### Day 4 (Sept 7): Resilience testing
- [ ] DTN Spray-and-Wait
- [ ] Local node autonomous queries
- [ ] Delivery rate measurement

### Day 5 (Sept 8): Physics prediction
- [ ] FNO inference on real seismic data
- [ ] Cascade failure predictions
- [ ] Latency tracking

### Day 6 (Sept 9): Validation
- [ ] Compare predictions vs. actual damage
- [ ] Accuracy scoring
- [ ] False positive analysis

### Day 7 (Sept 10): Report prep
- [ ] Visualization generation
- [ ] Write-up
- [ ] Domain expert identification

### Day 8 (Sept 11): Polish & publish prep
- [ ] Final review
- [ ] Ready for LinkedIn/X post

---

## Key Questions We're Answering

1. **Does A+C+B actually work end-to-end?**
   - Not just individually, but wired together?

2. **Can we predict Noto-scale disasters accurately?**
   - Compare FNO output to actual damage patterns

3. **Does DTN survive infrastructure failure?**
   - Simulate 50% link loss, measure delivery

4. **Is the latency acceptable for operational use?**
   - Can we warn people in time (< 5 minutes)?

5. **Would NIED and Cabinet Office actually use this?**
   - Does it fill SIP4D gaps they care about?

---

## Success Looks Like

At end of Week 1, we have:
- ✅ Wired, tested integration (all layers working)
- ✅ Validated on real earthquake data (Noto 2024)
- ✅ Metrics showing accuracy/latency/delivery
- ✅ Comparison vs. SIP4D + actual response
- ✅ 2-page report ready for domain experts
- ✅ LinkedIn/X post drafted
- ✅ List of 15 domain authorities to invite for review

**This becomes the foundation for Week 2 publication + outreach.**


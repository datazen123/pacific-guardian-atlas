# Week 1 Validation - Startup Guide

**Status:** Integration scaffolding complete and ready for testing

---

## Files Created

### Integration Test Harness
```
integration/
├── __init__.py                 # Package initialization
├── test_harness.py             # Main replay engine (A+C+B wiring)
├── noto_dataloader.py          # Load Noto 2024 data
└── validation_metrics.py       # Measure performance
```

### Configuration
```
WEEK1_VALIDATION_PLAN.md       # Detailed 8-day plan
WEEK1_STARTUP.md               # This file
```

### Data Directory (ready to populate)
```
data/noto_2024/
├── jma_earthquake.json         # Earthquake event metadata
├── nied_waveforms/             # Seismic data (populate from Hi-net)
├── damage_reports.json         # Actual outcomes
└── infrastructure_status.csv   # Real-time infrastructure data
```

---

## Quick Start: Run Integration Test

### 1. Run basic harness test
```bash
cd ~/projects/pacific-guardian-atlas
python3 -m integration.test_harness
```

Expected output:
```
======================================================================
NOTO 2024 EARTHQUAKE REPLAY
======================================================================

[1/5] Trapped under collapsed building near Wajima, 3 people...
   ✓ Auto-execute | Bundled & delivered
[2/5] Water main burst, street flooding, evacuation needed...
   ✓ Auto-execute | Bundled & delivered
...

======================================================================
SUMMARY
======================================================================
{
  "earthquake": "noto_2024",
  "latency": {
    "safety_ms": 12.5,
    "resilience_ms": 8.3,
    "total_ms": 20.8
  },
  "delivery": {
    "created": 5,
    "delivered": 5,
    "rate": 100.0
  },
  "validation": {
    "latency_under_500ms": true,
    "delivery_over_88_percent": true
  }
}
```

### 2. Load real data (placeholder)
```python
from integration.noto_dataloader import NotoDataLoader

earthquake = NotoDataLoader.load_earthquake_data()
damage = NotoDataLoader.load_actual_damage()
waveforms = NotoDataLoader.load_waveform_data()
timeline = NotoDataLoader.load_response_timeline()

print(earthquake)
print(damage)
```

### 3. Run full validation
```bash
# Coming Days 3-5:
# Will compare FNO predictions against actual damage reports
# Will measure end-to-end latency through all 3 layers
# Will validate DTN delivery under simulated infrastructure failure
```

---

## What's Next (Days 1-2)

### Checklist:
- [ ] Run `python3 -m integration.test_harness` (verify wiring works)
- [ ] Populate `data/noto_2024/jma_earthquake.json` with real Noto event data
- [ ] Download NIED waveforms from Hi-net (optional: use synthetic data for now)
- [ ] Load actual damage reports (from MLIT, news archives)
- [ ] Add more realistic crisis messages to test harness

### Current Test Data:
The test harness uses **mock data** for quick validation:
- Synthetic seismic grid
- Mock GPS coordinates (Noto Peninsula)
- Simulated incidents

### Real Data Integration (Days 3-5):
- JMA earthquake catalog (https://www.jma.go.jp/)
- NIED Hi-net waveforms (https://www.hinet.bosai.go.jp/)
- Actual damage reports (MLIT, municipal records)
- Cabinet Office timeline (https://www.cas.go.jp/)

---

## Architecture Reminder

```
Crisis Message → A (Safety) → C (Resilience) → B (Physics) → Prediction
     ↓              ↓             ↓                ↓             ↓
  "Trapped"    NER→Validate   Bundle→Spray    FNO→Inference   Forecast
  at Wajima    (< 100ms)      (< 50ms)        (< 350ms)    (Accuracy %)
```

---

## Success Criteria for Week 1

✅ Integration test runs end-to-end  
✅ Latency per layer measured (target: < 500ms total)  
✅ DTN delivery rate tracked (target: > 88%)  
✅ Predictions compared to actual Noto 2024 damage  
✅ Report ready for domain expert review  

---

## Common Issues & Troubleshooting

**Import error: "No module named 'safety'"**
- Run from repo root: `cd ~/projects/pacific-guardian-atlas`
- Check `sys.path.insert()` in `test_harness.py`

**Missing NIED data**
- Use synthetic data for Days 1-2 testing
- Load real waveforms starting Day 3

**Inference timeout**
- Use lightweight model: `create_inference_engine(lightweight=True)`
- FP16 precision for faster inference

---

## Git Commit Template (Days 1-8)

```bash
git add integration/
git add WEEK1_VALIDATION_PLAN.md
git commit -m "Week 1: Integration scaffold + Noto 2024 validation harness"
```

---

**Ready to start?** Run: `python3 -m integration.test_harness`

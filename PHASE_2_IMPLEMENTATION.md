# Pacific Guardian Atlas — Phase 2 Implementation (A → C → B)

**Status:** Building in parallel (Haiku agents)

## Timeline: 8-12 weeks total

---

## Option A: Zero-Trust Coercion Layer (Safety) — 2 weeks

**Guard rail between humans and math. LLM can only do NER.**

### Architecture:
```
[Crisis Input: Frantic messages, sensor data, social media]
           ↓
    [LLM NER Node: Extract entities only]
           ↓
    [Pydantic Schema: Validate JSON structure]
           ↓
    [Deterministic Validator: Check against NIED hazard maps + sensors]
           ↓
    ├─→ [Valid] Auto-execute (no human review needed)
    │
    └─→ [Conflict] Escalate Exception Brief to human operator
```

### Files Being Built:
- `safety/schemas.py` — Pydantic models for safe NER output
- `safety/validator.py` — Hard-coded deterministic checks
- `safety/escalation.py` — Exception routing to humans

### Key Properties:
- LLM extracts: `{location, entity_type, urgency, people_count, hazard_type}`
- Validator checks: GPS valid? Sensor match? Threshold exceeded?
- Exception if: LLM says "4 people" but telemetry shows "40 pings"
- Safety guarantee: LLM can't make fatal decisions (no math authority)

---

## Option C: DTN Mesh + Local Consensus Nodes (Resilience) — 3 weeks

**Network survives when infrastructure fails. Store-and-forward, not TCP/IP.**

### Architecture:
```
[Earthquake: Cell towers down, fiber cut, chaos]
           ↓
[Local Consensus Nodes per prefecture]
  - Run independently
  - Evidence graph: local subset (buildings + infrastructure)
  - Bundle custody queue: incoming/outgoing SOS messages
           ↓
[Spray-and-Wait Routing: L-copy adaptive replication]
  - SOS message created with L copies
  - Find contact (drone/vehicle nearby)
  - Split L/2 to neighbor, retain L/2
  - Freeze when L=1 (preserve network capacity)
           ↓
[Data Mules: Mobile relay assets]
  - Drone flies overhead → picks up custody
  - Ambulance drives by → carries messages to next node
  - Helicopter extracts survivors → delivers buffered data
           ↓
[Delivery: When contact reaches central hub or surviving SIP4D node]
  - Central hub broadcasts "custody cleared"
  - All nodes purge buffers simultaneously
```

### Files Being Built:
- `resilience/local_node.py` — Consensus node logic (independent operation)
- `resilience/dtn_protocol.py` — Bundle Protocol custody + Spray-and-Wait
- `resilience/mule_registry.py` — Track drones, ambulances, helicopters

### Key Properties:
- No central dependency (each node works solo)
- RFC 9171 Bundle Protocol compliant
- Storage equation: prevents buffer overflow during surge
- Delivery rate: ≥88% even with 50% link failure
- Latency: messages arrive within hours, not minutes (acceptable for non-SOS)

---

## Option B: Neural Operator Physics Engine (Speed/Prediction) — 4 weeks

**Real-time cascade prediction in milliseconds, not hours.**

### Architecture:
```
[Earthquake: P-wave detected by NIED seismometer]
           ↓
[Fourier Neural Operator (FNO): Learn physics patterns, not equations]
  - Input: Seismic waveform + sensor grid
  - Output: Instant prediction of water collapse, building shear, grid cascade
  - Latency: < 500ms (trained on GPU)
           ↓
[Spatial-Temporal GNN (ST-GNN): Infrastructure dependency graph]
  - Nodes: Buildings, water mains, power substations
  - Edges: Interdependencies
  - Updates: Real-time sensor input
  - Output: Cascade probability per location (next 30 min)
           ↓
[Multi-Model Ensemble: Combine FNO + ST-GNN + GenTu]
  - Probabilistic predictions
  - Confidence intervals per prediction
  - Uncertainty bounds
           ↓
[Management-by-Exception: Escalate if prediction confidence < threshold]
```

### Files Being Built:
- `prediction/fno_model.py` — Fourier Neural Operator
- `prediction/stgnn_model.py` — Spatial-Temporal GNN
- `prediction/ensemble.py` — Multi-model fusion
- `prediction/inference.py` — < 500ms latency wrapper

### Key Properties:
- Training data: Tohoku 2011, Kumamoto 2016, Noto 2024 replay
- Latency: < 500ms P-wave → full prefecture prediction
- Output: "Building A: 73% collapse probability. Water main B: rupture in 8min. Grid C: cascade in 12min."
- No solving differential equations (FNO learns patterns instead)
- Compared to traditional FEM: 100x faster, 95% accuracy retained

---

## Integration Order

1. **A first** (Week 1-2): Safety guardrails enable safe testing
2. **C second** (Week 3-5): Resilience lets system work during infrastructure failure
3. **B third** (Week 6-9): Speed prediction becomes live (A+C foundation ready)

## Success Criteria

✅ **Option A Success:**
- LLM extraction < 100ms
- Deterministic validator < 50ms
- Exception escalation < 1s
- Zero false positive (no invalid orders executed)

✅ **Option C Success:**
- Local node autonomy: answers queries with no central connection
- Spray-and-Wait: achieve 88%+ delivery with 50% link failure
- DTN simulation: pass Noto 2024 replay scenario
- Custody tracking: zero data loss

✅ **Option B Success:**
- FNO inference: < 500ms on single GPU
- ST-GNN ensemble: < 1s full prefecture prediction
- Confidence intervals: ±5% on historical events
- Latency SLA: 95th percentile < 2s

---

## Parallel Build Status

- **Agent A** (Zero-Trust): Building schemas + validator + escalation
- **Agent C** (DTN Mesh): Building local node + Bundle Protocol + mule registry
- **Agent B** (Neural Ops): Building FNO + ST-GNN + ensemble + inference

**Estimated completion:** Next 24-48 hours

---

## Next Actions After Phase 2

1. **Integration test:** A + C + B working together end-to-end
2. **Noto 2024 replay:** Run all three layers against recorded Noto data
3. **Validation:** Compare predictions to actual damage + response outcomes
4. **Phase 3:** UI (MBE dashboard) + field ops handoff


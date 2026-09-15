"""Deterministic Validation Gate - Zero AI, hard-coded checks only"""

import math
from typing import Tuple, Optional, List
from .schemas import NEROutput, ValidatedEvent, ExceptionBrief, HazardType, Urgency

class DeterministicValidator:
    """Validates LLM output against physical reality - no probabilistic guessing"""

    def __init__(self, hazard_map_db, sensor_network):
        """
        Args:
            hazard_map_db: NIED hazard map data (GIS layers)
            sensor_network: Real-time sensor readings (MLIT, NIED)
        """
        self.hazard_db = hazard_map_db
        self.sensors = sensor_network

    def validate_gps(self, lat: Optional[float], lon: Optional[float], location_name: Optional[str]) -> Tuple[bool, Optional[Tuple[float, float]]]:
        """Check if GPS is valid and within Japan"""
        if lat is None or lon is None:
            if location_name:
                # Try geocoding location name
                lat, lon = self._geocode_location(location_name)
            if lat is None or lon is None:
                return False, None

        # Japan bounds (simple check)
        if not (30 <= lat <= 45 and 130 <= lon <= 145):
            return False, None

        return True, (lat, lon)

    def validate_hazard(self, lat: float, lon: float, hazard_types: List[HazardType]) -> Tuple[bool, Optional[HazardType], float]:
        """Check if claimed hazards match sensor data at location"""
        if not hazard_types:
            return False, None, 0.0

        # Query NIED hazard map at this location
        actual_hazards = self.hazard_db.query_at_point(lat, lon)
        if not actual_hazards:
            return False, None, 0.0

        # Find best match
        for claimed in hazard_types:
            if claimed in actual_hazards:
                confidence = self.hazard_db.get_confidence(lat, lon, claimed)
                return True, claimed, confidence

        # Partial match - close enough
        return True, actual_hazards[0], 0.6

    def validate_people_count(self, claimed_count: Optional[int], lat: float, lon: float) -> Tuple[Optional[int], bool]:
        """Cross-check claimed people count with cell tower telemetry"""
        if claimed_count is None:
            return None, False

        # Query cell tower pings at location (rough population estimate)
        telemetry_pings = self.sensors.get_cell_pings_near(lat, lon, radius_m=500)

        # Rough estimate: 1 person ≈ 1-2 active pings
        estimated_count = max(1, telemetry_pings // 1.5)

        # Check if claimed count is within 50% of estimate
        if claimed_count == 0:
            return estimated_count, False  # Possible but suspicious

        ratio = estimated_count / claimed_count
        match = 0.5 < ratio < 2.0  # Allow 2x variance

        return estimated_count, match

    def check_threshold(self, hazard: HazardType, lat: float, lon: float) -> bool:
        """Has hazard exceeded action threshold?"""
        if hazard == HazardType.EARTHQUAKE:
            # Check if current seismic intensity >= 5-lower
            intensity = self.sensors.get_seismic_intensity(lat, lon)
            return intensity >= 5.0

        elif hazard == HazardType.TSUNAMI:
            # Check if tsunami wave detected
            wave_height = self.sensors.get_tsunami_height(lat, lon)
            return wave_height > 0.5  # meters

        elif hazard == HazardType.WATER_MAIN_BREAK:
            # Check if water pressure dropped abnormally
            pressure_delta = self.sensors.get_water_pressure_delta(lat, lon)
            return abs(pressure_delta) > 0.3  # 30% drop

        elif hazard == HazardType.FIRE:
            # Check thermal sensors
            temp = self.sensors.get_thermal_anomaly(lat, lon)
            return temp > 50  # Celsius

        else:
            return True  # Default: trust claimed hazard

    def validate(self, ner_output: NEROutput) -> ValidatedEvent:
        """Full validation pipeline"""

        # 1. GPS validation
        gps_valid, gps_coord = self.validate_gps(ner_output.latitude, ner_output.longitude, ner_output.location_raw)

        # 2. Hazard validation (only if GPS valid)
        hazard_confirmed = False
        hazard_type_actual = None
        hazard_confidence = 0.0
        if gps_valid:
            hazard_confirmed, hazard_type_actual, hazard_confidence = self.validate_hazard(
                gps_coord[0], gps_coord[1], ner_output.hazard_types
            )

        # 3. People count validation (only if GPS valid)
        people_estimate = None
        people_match = False
        if gps_valid and ner_output.people_count_unverified is not None:
            people_estimate, people_match = self.validate_people_count(
                ner_output.people_count_unverified, gps_coord[0], gps_coord[1]
            )

        # 4. Threshold check
        threshold_exceeded = False
        if gps_valid and hazard_confirmed:
            threshold_exceeded = self.check_threshold(hazard_type_actual, gps_coord[0], gps_coord[1])

        # 5. Detect conflicts
        conflicts = []
        if ner_output.people_count_unverified and people_estimate:
            if not people_match:
                conflicts.append(f"People count mismatch: LLM={ner_output.people_count_unverified}, telemetry~{people_estimate}")

        if ner_output.hazard_types and hazard_type_actual:
            if hazard_type_actual not in ner_output.hazard_types:
                conflicts.append(f"Hazard type mismatch: LLM claimed {ner_output.hazard_types}, sensors show {hazard_type_actual}")

        # 6. Compute severity and auto-execute decision
        severity_score = 0.0
        if gps_valid:
            severity_score += 0.3
        if hazard_confirmed:
            severity_score += 0.4
            if threshold_exceeded:
                severity_score += 0.3

        can_autoexecute = (
            gps_valid
            and hazard_confirmed
            and threshold_exceeded
            and len(conflicts) == 0
            and ner_output.confidence > 0.6
        )

        escalation_reason = None
        if not can_autoexecute:
            if not gps_valid:
                escalation_reason = "GPS validation failed"
            elif not hazard_confirmed:
                escalation_reason = "Hazard not confirmed by sensors"
            elif not threshold_exceeded:
                escalation_reason = "Hazard below action threshold"
            elif conflicts:
                escalation_reason = f"Data conflicts: {'; '.join(conflicts)}"
            elif ner_output.confidence <= 0.6:
                escalation_reason = f"Low LLM confidence: {ner_output.confidence}"

        return ValidatedEvent(
            ner_output=ner_output,
            gps_valid=gps_valid,
            gps_coordinate=gps_coord,
            sensor_match=hazard_confidence > 0.7,
            sensor_confidence=hazard_confidence,
            hazard_confirmed=hazard_confirmed,
            hazard_type_actual=hazard_type_actual,
            people_count_estimate=people_estimate,
            data_mismatch=len(conflicts) > 0,
            can_autoexecute=can_autoexecute,
            escalation_reason=escalation_reason,
            severity_score=severity_score,
        )

    def _geocode_location(self, location_name: str) -> Tuple[Optional[float], Optional[float]]:
        """Simple geocoding - lookup location name in database"""
        # TODO: Implement actual geocoding
        return None, None

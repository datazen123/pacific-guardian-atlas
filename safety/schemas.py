"""Zero-Trust NER Output Schemas - LLM can only extract entities, not math"""

from pydantic import BaseModel, Field, validator
from typing import Optional, List
from enum import Enum

class EntityType(str, Enum):
    PERSON = "person"
    LOCATION = "location"
    SHELTER = "shelter"
    ROAD = "road"
    HOSPITAL = "hospital"
    HAZARD = "hazard"
    RESOURCE = "resource"

class HazardType(str, Enum):
    EARTHQUAKE = "earthquake"
    TSUNAMI = "tsunami"
    FIRE = "fire"
    FLOOD = "flood"
    LANDSLIDE = "landslide"
    LIQUEFACTION = "liquefaction"
    STRUCTURE_FAILURE = "structure_failure"
    WATER_MAIN_BREAK = "water_main_break"
    POWER_OUTAGE = "power_outage"
    GAS_LEAK = "gas_leak"

class Urgency(str, Enum):
    IMMEDIATE = "immediate"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

class NEROutput(BaseModel):
    """LLM extracts ONLY these fields - no math, no decisions"""

    location_raw: Optional[str] = Field(None, description="Location name or GPS (unvalidated)")
    latitude: Optional[float] = Field(None, description="Raw lat (not checked)")
    longitude: Optional[float] = Field(None, description="Raw lon (not checked)")

    entity_type: EntityType = Field(..., description="What kind of entity")
    entity_name: Optional[str] = Field(None, description="Name of entity")

    people_count_unverified: Optional[int] = Field(None, description="Count (not confirmed)")
    people_status: Optional[str] = Field(None, description="Status: trapped, injured, evacuated, etc")

    hazard_types: List[HazardType] = Field(default_factory=list, description="Detected hazards")
    urgency: Urgency = Field(default=Urgency.MEDIUM, description="Perceived urgency")

    incident_description: Optional[str] = Field(None, description="Raw incident text")

    confidence: float = Field(default=0.5, ge=0.0, le=1.0, description="LLM confidence (0-1)")

    @validator('people_count_unverified')
    def reasonable_count(cls, v):
        """Sanity check - catch obvious hallucinations"""
        if v is not None and (v < 0 or v > 10000):
            raise ValueError(f"People count {v} unreasonable, suspect hallucination")
        return v

    @validator('confidence')
    def confidence_range(cls, v):
        if not (0.0 <= v <= 1.0):
            raise ValueError("Confidence must be 0-1")
        return v


class ValidatedEvent(BaseModel):
    """After deterministic validation - ready for action or escalation"""

    ner_output: NEROutput

    # Validation results (from deterministic gate)
    gps_valid: bool = Field(description="Is GPS coordinate valid?")
    gps_coordinate: Optional[tuple] = Field(None, description="Validated (lat, lon)")

    sensor_match: bool = Field(description="Does sensor data confirm this location?")
    sensor_confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    hazard_confirmed: bool = Field(description="Are hazards real per NIED data?")
    hazard_type_actual: Optional[HazardType] = None

    people_count_estimate: Optional[int] = Field(None, description="Revised count from telemetry")
    data_mismatch: bool = Field(description="LLM vs sensor conflict detected?")

    can_autoexecute: bool = Field(description="All checks passed - safe to auto-dispatch?")
    escalation_reason: Optional[str] = Field(None, description="Why escalate to human?")

    severity_score: float = Field(default=0.5, ge=0.0, le=1.0, description="Overall threat (0-1)")


class ExceptionBrief(BaseModel):
    """For human review when automatic execution not safe"""

    validated_event: ValidatedEvent

    anomaly_type: str = Field(description="gps_invalid, sensor_conflict, threshold_exceeded, etc")
    anomaly_description: str = Field(description="Plain English explanation for human")

    recommended_actions: List[str] = Field(description="3-5 options for human to choose from")

    escalation_priority: str = Field(description="critical, high, medium, low")
    escalation_to: str = Field(description="Which human operator? (location/role)")

    require_human_override: bool = Field(default=True)

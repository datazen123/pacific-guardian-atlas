"""Exception Escalation - Routes conflicts to humans for final authority"""

from typing import List, Optional, Dict
from datetime import datetime
from .schemas import ValidatedEvent, ExceptionBrief, Urgency
import logging

logger = logging.getLogger(__name__)

class ExceptionRouter:
    """Routes validated events - auto-execute or escalate to human"""

    def __init__(self, human_operators_registry: Dict):
        """
        Args:
            human_operators_registry: Map of location/role → operator contact info
        """
        self.operators = human_operators_registry
        self.escalation_log = []

    def route(self, validated: ValidatedEvent) -> Dict:
        """
        Route validated event to execution or human review
        Returns: {"action": "auto_execute" | "escalate", "result": ...}
        """

        if validated.can_autoexecute:
            return self._auto_execute(validated)
        else:
            return self._escalate_to_human(validated)

    def _auto_execute(self, validated: ValidatedEvent) -> Dict:
        """Event is safe to auto-execute - no human needed"""

        logger.info(f"AUTO-EXECUTE: {validated.ner_output.entity_name} at {validated.gps_coordinate}")

        # Log for audit trail
        self.escalation_log.append({
            "timestamp": datetime.now().isoformat(),
            "event_type": "auto_execute",
            "location": validated.gps_coordinate,
            "hazard": validated.hazard_type_actual,
            "people_count": validated.people_count_estimate,
            "severity": validated.severity_score,
            "status": "executed",
        })

        return {
            "action": "auto_execute",
            "executed": True,
            "timestamp": datetime.now().isoformat(),
            "location": validated.gps_coordinate,
            "hazard": validated.hazard_type_actual,
            "severity": validated.severity_score,
            "audit_id": len(self.escalation_log),
        }

    def _escalate_to_human(self, validated: ValidatedEvent) -> Dict:
        """Event has conflicts or low confidence - needs human review"""

        logger.warning(f"ESCALATE: {validated.escalation_reason} at {validated.gps_coordinate}")

        # Build exception brief for human
        brief = ExceptionBrief(
            validated_event=validated,
            anomaly_type=self._classify_anomaly(validated),
            anomaly_description=self._describe_anomaly(validated),
            recommended_actions=self._generate_options(validated),
            escalation_priority=self._compute_priority(validated),
            escalation_to=self._route_to_operator(validated),
            require_human_override=True,
        )

        # Route to appropriate human operator
        operator = self.operators.get(brief.escalation_to)
        if operator:
            self._notify_operator(operator, brief)

        # Log escalation
        self.escalation_log.append({
            "timestamp": datetime.now().isoformat(),
            "event_type": "escalated",
            "location": validated.gps_coordinate,
            "hazard": validated.hazard_type_actual,
            "reason": validated.escalation_reason,
            "priority": brief.escalation_priority,
            "operator": brief.escalation_to,
            "status": "pending_human_review",
        })

        return {
            "action": "escalate",
            "brief": brief.dict(),
            "timestamp": datetime.now().isoformat(),
            "audit_id": len(self.escalation_log),
        }

    def _classify_anomaly(self, validated: ValidatedEvent) -> str:
        """Classify type of anomaly for triage"""

        if not validated.gps_valid:
            return "gps_invalid"
        elif validated.data_mismatch:
            return "sensor_conflict"
        elif not validated.hazard_confirmed:
            return "hazard_unconfirmed"
        elif validated.ner_output.confidence < 0.6:
            return "low_confidence"
        else:
            return "other"

    def _describe_anomaly(self, validated: ValidatedEvent) -> str:
        """Plain English description for human operator"""

        if not validated.gps_valid:
            return f"Location '{validated.ner_output.location_raw}' could not be validated. Possible typo or unknown place name."

        elif validated.data_mismatch:
            details = []
            if validated.people_count_estimate and validated.ner_output.people_count_unverified:
                ratio = validated.people_count_estimate / validated.ner_output.people_count_unverified
                details.append(f"People count: LLM={validated.ner_output.people_count_unverified}, telemetry~{validated.people_count_estimate} ({ratio:.1f}x)")
            return f"Sensor data conflicts with LLM extraction: {'; '.join(details)}"

        elif not validated.hazard_confirmed:
            return f"Claimed hazards {validated.ner_output.hazard_types} not detected in sensor data at location."

        elif validated.ner_output.confidence < 0.6:
            return f"LLM confidence is low ({validated.ner_output.confidence:.1%}). Message may be unclear or noisy."

        else:
            return validated.escalation_reason or "Anomaly detected but reason unknown."

    def _generate_options(self, validated: ValidatedEvent) -> List[str]:
        """Generate 3-5 human decision options"""

        options = []

        if validated.gps_valid and validated.hazard_type_actual:
            # Option 1: Trust the hazard, dispatch anyway
            options.append(f"Dispatch rescue to {validated.gps_coordinate} assuming hazard confirmed")

        # Option 2: Request more information
        if validated.ner_output.confidence < 0.8:
            options.append("Request clarification from source (call/radio)")

        # Option 3: Tentative dispatch with caution
        options.append("Deploy rescue team with heightened caution pending confirmation")

        # Option 4: Wait for additional data
        options.append("Hold action, wait for next sensor update (30-60 seconds)")

        # Option 5: Log and close if low severity
        if validated.severity_score < 0.4:
            options.append("Log event, no action required at this time")

        return options[:5]  # Max 5 options

    def _compute_priority(self, validated: ValidatedEvent) -> str:
        """Compute escalation priority"""

        if validated.severity_score > 0.8:
            return "critical"
        elif validated.severity_score > 0.6:
            return "high"
        elif validated.severity_score > 0.4:
            return "medium"
        else:
            return "low"

    def _route_to_operator(self, validated: ValidatedEvent) -> str:
        """Route escalation to correct human operator"""

        # Simple routing: by location
        if validated.gps_coordinate:
            lat, lon = validated.gps_coordinate
            # TODO: Implement geographic routing
            return "disaster_coordinator_central"
        else:
            return "duty_officer"

    def _notify_operator(self, operator: Dict, brief: ExceptionBrief):
        """Send notification to human operator"""

        # TODO: Implement actual notification (email, SMS, dashboard alert)
        logger.info(f"Notifying {operator.get('name')} ({operator.get('contact')}): {brief.anomaly_type}")

    def get_audit_log(self) -> List[Dict]:
        """Return audit trail of all decisions"""

        return self.escalation_log.copy()

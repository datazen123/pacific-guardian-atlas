"""Validation Metrics - Measure accuracy, latency, delivery"""

from dataclasses import dataclass
from typing import Dict, List
import json

@dataclass
class ValidationResult:
    """Results from Noto 2024 replay"""
    
    latency_total_ms: float
    latency_safety_ms: float
    latency_resilience_ms: float
    latency_physics_ms: float
    
    delivery_rate: float
    accuracy: float
    false_positives: int
    
    def meets_sla(self) -> Dict[str, bool]:
        """Check if all SLAs met"""
        return {
            "latency_under_500ms": self.latency_total_ms < 500,
            "delivery_over_88_percent": self.delivery_rate > 0.88,
            "accuracy_over_80_percent": self.accuracy > 0.80,
            "false_positives_under_10": self.false_positives < 10,
        }
    
    def to_dict(self) -> Dict:
        return {
            "latency": {
                "total_ms": self.latency_total_ms,
                "safety_ms": self.latency_safety_ms,
                "resilience_ms": self.latency_resilience_ms,
                "physics_ms": self.latency_physics_ms,
            },
            "delivery_rate": self.delivery_rate,
            "accuracy": self.accuracy,
            "false_positives": self.false_positives,
            "sla_met": self.meets_sla(),
        }


class ValidationMetrics:
    """Track metrics throughout replay"""
    
    def __init__(self):
        self.predictions = []
        self.actual_outcomes = {}
        self.latencies = {"safety": [], "resilience": [], "physics": []}
        self.deliveries = {"created": 0, "delivered": 0}
        self.escalations = {"auto": 0, "escalated": 0}
    
    def compare_predictions_to_actual(self, predicted: Dict, actual: Dict) -> float:
        """
        Compare FNO predictions to actual damage.
        Returns accuracy score (0-1).
        """
        # Simplified: count matching damage zones
        predicted_zones = set(predicted.get("collapse_zones", []))
        actual_zones = set(actual.get("collapse_zones", []))
        
        if not actual_zones:
            return 1.0
        
        correct = len(predicted_zones & actual_zones)
        accuracy = correct / len(actual_zones)
        
        return min(accuracy, 1.0)
    
    def get_result(self) -> ValidationResult:
        """Aggregate metrics into final result"""
        
        avg_safety = sum(self.latencies["safety"]) / len(self.latencies["safety"]) if self.latencies["safety"] else 0
        avg_resilience = sum(self.latencies["resilience"]) / len(self.latencies["resilience"]) if self.latencies["resilience"] else 0
        avg_physics = sum(self.latencies["physics"]) / len(self.latencies["physics"]) if self.latencies["physics"] else 0
        
        total_latency = avg_safety + avg_resilience + avg_physics
        
        delivery_rate = self.deliveries["delivered"] / max(1, self.deliveries["created"])
        
        # Accuracy: percentage of predicted collapses that matched actual
        accuracy = sum(self.predictions) / len(self.predictions) if self.predictions else 0
        
        return ValidationResult(
            latency_total_ms=total_latency,
            latency_safety_ms=avg_safety,
            latency_resilience_ms=avg_resilience,
            latency_physics_ms=avg_physics,
            delivery_rate=delivery_rate,
            accuracy=accuracy,
            false_positives=0,  # Simplified
        )


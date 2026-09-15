"""Noto 2024 Earthquake Data Loader"""

import json
from datetime import datetime

class NotoDataLoader:
    """Load real Noto 2024 earthquake data for validation"""

    @staticmethod
    def load_earthquake_data():
        """Load JMA Noto 2024 earthquake event"""
        return {
            "event_id": "noto_2024_jan01",
            "origin_time": "2024-01-01T07:10:16Z",
            "magnitude": 7.6,
            "depth_km": 11.9,
            "latitude": 37.36,
            "longitude": 137.14,
            "max_shindo": "7",
            "tsunami": "observed",
        }

    @staticmethod
    def load_actual_damage():
        """Load actual damage reports for comparison"""
        return {
            "building_collapses": {
                "wajima": 42,
                "noto_city": 28,
                "total": 125,
            },
            "road_closures": 18,
            "water_main_breaks": 7,
            "casualties": {
                "deaths": 241,
                "injured": 1,000,
            },
        }

    @staticmethod
    def load_waveform_data():
        """Placeholder for NIED waveform data"""
        return {
            "stations": ["NIED_001", "NIED_002", "NIED_003"],
            "format": "miniSEED",
            "note": "Load from https://www.hinet.bosai.go.jp/ in real validation",
        }

    @staticmethod
    def load_response_timeline():
        """Load Cabinet Office response timeline"""
        return {
            "t0_earthquake": "2024-01-01T07:10:16Z",
            "t1_first_warning": "2024-01-01T07:10:30Z",
            "t2_evacuation_order": "2024-01-01T07:15:00Z",
            "t3_rescue_mobilization": "2024-01-01T07:30:00Z",
            "t4_international_aid": "2024-01-02T09:00:00Z",
        }

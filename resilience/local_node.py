"""Local Consensus Node - Autonomous prefecture-level earthquake response"""

from typing import Dict, List, Optional, Tuple
from datetime import datetime
import sqlite3
from .dtn_protocol import DTNNode, Bundle, BundleStatus

class LocalConsensusNode:
    """
    Autonomous evidence node per prefecture.
    Runs independently if central connection fails.
    Maintains local subset of evidence graph.
    """

    def __init__(self, node_id: str, prefecture: str, db_path: str = ":memory:"):
        self.node_id = node_id
        self.prefecture = prefecture

        # DTN layer for resilience
        self.dtn = DTNNode(node_id, storage_quota_mb=500)

        # Local evidence graph (subset for this prefecture)
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path)
        self.conn.isolation_level = None  # autocommit
        self._init_local_db()

        # Local state
        self.is_connected_to_central = True
        self.last_sync_time = datetime.now()
        self.sync_interval_seconds = 300  # 5 minutes

    def _init_local_db(self):
        """Initialize local SQLite for evidence graph"""

        cursor = self.conn.cursor()

        # Buildings in prefecture with structural metadata
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS buildings (
                building_id TEXT PRIMARY KEY,
                latitude REAL, longitude REAL,
                building_type TEXT,
                construction_year INTEGER,
                height_m REAL,
                roof_weight_kg REAL,
                vulnerability_score REAL
            )
        """)

        # Infrastructure (roads, water mains, power substations)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS infrastructure (
                infra_id TEXT PRIMARY KEY,
                infra_type TEXT,
                latitude REAL, longitude REAL,
                status TEXT,
                last_status_update TIMESTAMP
            )
        """)

        # Local predictions (updated in real-time)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS predictions (
                prediction_id TEXT PRIMARY KEY,
                target_id TEXT,
                prediction_type TEXT,
                risk_score REAL,
                confidence REAL,
                created_at TIMESTAMP
            )
        """)

        # SOS/incident reports
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id TEXT PRIMARY KEY,
                latitude REAL, longitude REAL,
                incident_type TEXT,
                severity REAL,
                reported_at TIMESTAMP,
                bundle_id TEXT
            )
        """)

    def query_building_risk(self, latitude: float, longitude: float, radius_m: int = 500) -> List[Dict]:
        """Query buildings in area with risk scores (works offline)"""

        cursor = self.conn.cursor()

        # Simple distance query (Haversine would be better)
        query = """
            SELECT building_id, building_type, vulnerability_score
            FROM buildings
            WHERE ABS(latitude - ?) < 0.01 AND ABS(longitude - ?) < 0.01
            ORDER BY vulnerability_score DESC
        """

        cursor.execute(query, (latitude, longitude))
        results = cursor.fetchall()

        return [
            {
                "building_id": r[0],
                "type": r[1],
                "vulnerability_score": r[2],
            }
            for r in results
        ]

    def query_infrastructure_status(self, latitude: float, longitude: float) -> List[Dict]:
        """Query infrastructure dependencies (works offline)"""

        cursor = self.conn.cursor()

        query = """
            SELECT infra_id, infra_type, status, last_status_update
            FROM infrastructure
            WHERE ABS(latitude - ?) < 0.01 AND ABS(longitude - ?) < 0.01
        """

        cursor.execute(query, (latitude, longitude))
        results = cursor.fetchall()

        return [
            {
                "infra_id": r[0],
                "type": r[1],
                "status": r[2],
                "last_update": r[3],
            }
            for r in results
        ]

    def create_sos_bundle(self, incident: Dict) -> Bundle:
        """Create SOS bundle for disaster response"""

        payload = f"""
INCIDENT REPORT:
Type: {incident.get('type')}
Location: {incident.get('latitude')}, {incident.get('longitude')}
Severity: {incident.get('severity')}
Description: {incident.get('description')}
Time: {datetime.now().isoformat()}
""".encode()

        # Create bundle with L=2 copies for Spray-and-Wait
        bundle = self.dtn.create_bundle(
            destination_node="central_hub",
            payload=payload,
            payload_type="sos_message",
            ttl_hours=24,
            copies=2,  # L=2: will split in spray phase
        )

        # Log incident locally
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT INTO incidents (incident_id, latitude, longitude, incident_type, severity, reported_at, bundle_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            bundle.bundle_id,
            incident.get('latitude'),
            incident.get('longitude'),
            incident.get('type'),
            incident.get('severity'),
            datetime.now(),
            bundle.bundle_id,
        ))

        return bundle

    def handle_contact(self, contact_node_id: str) -> List[Bundle]:
        """
        Handle contact with another node (data mule, drone, rescue vehicle).
        Spray-and-Wait: split copies of bundles.
        """

        print(f"[{self.node_id}] Contact with {contact_node_id}")

        # Use DTN Spray-and-Wait
        bundles_to_send = self.dtn.spray_and_wait(contact_node_id)

        print(f"[{self.node_id}] Sending {len(bundles_to_send)} bundles to {contact_node_id}")

        return bundles_to_send

    def receive_bundle(self, bundle: Bundle) -> bool:
        """Receive bundle from another node via DTN"""

        success = self.dtn.accept_custody(bundle)

        if success:
            print(f"[{self.node_id}] Accepted custody of bundle {bundle.bundle_id}")

            # If this is our destination, deliver it locally
            if bundle.destination_node == self.node_id:
                self.dtn.deliver_bundle(bundle.bundle_id)
                print(f"[{self.node_id}] Delivered bundle {bundle.bundle_id} locally")

        else:
            print(f"[{self.node_id}] Buffer full, rejected bundle {bundle.bundle_id}")

        return success

    def sync_with_central(self, central_node: "LocalConsensusNode") -> bool:
        """
        Sync with central hub (if connection available).
        Bundles accumulated at this node are forwarded.
        """

        if not self.is_connected_to_central:
            return False

        print(f"[{self.node_id}] Syncing with central hub...")

        # Forward all SOS bundles to central
        bundles_sent = self.dtn.spray_and_wait("central_hub")

        for bundle in bundles_sent:
            central_node.receive_bundle(bundle)

        # Central broadcasts custody_cleared for delivered bundles
        for bid in self.dtn.delivery_log:
            self.dtn.purge_custody(bid)

        self.last_sync_time = datetime.now()

        print(f"[{self.node_id}] Sync complete: sent {len(bundles_sent)} bundles")

        return True

    def get_status(self) -> Dict:
        """Return node status for monitoring"""

        return {
            "node_id": self.node_id,
            "prefecture": self.prefecture,
            "connected": self.is_connected_to_central,
            "last_sync": self.last_sync_time.isoformat(),
            "dtn": self.dtn.get_storage_status(),
        }

    def cleanup_expired(self):
        """Periodic cleanup of expired bundles"""

        expired_count = self.dtn.cleanup_expired()

        print(f"[{self.node_id}] Cleaned up {expired_count} expired bundles")

        return expired_count


class PrefecturalNetwork:
    """Network of local consensus nodes across Japan prefectures"""

    def __init__(self):
        self.nodes: Dict[str, LocalConsensusNode] = {}
        self.contact_history: List[Dict] = []

    def add_node(self, prefecture: str) -> LocalConsensusNode:
        """Add new local consensus node for prefecture"""

        node = LocalConsensusNode(
            node_id=f"node_{prefecture.lower()}",
            prefecture=prefecture,
        )

        self.nodes[prefecture] = node

        return node

    def simulate_contact(self, node1_id: str, node2_id: str):
        """Simulate contact between two nodes (for testing)"""

        node1 = self.nodes.get(node1_id)
        node2 = self.nodes.get(node2_id)

        if not node1 or not node2:
            return

        # Node1 sprays bundles to Node2
        bundles = node1.dtn.spray_and_wait(node2_id)

        for bundle in bundles:
            node2.receive_bundle(bundle)

        self.contact_history.append({
            "timestamp": datetime.now(),
            "from": node1_id,
            "to": node2_id,
            "bundles_transferred": len(bundles),
        })

    def get_network_status(self) -> Dict:
        """Return status of all nodes"""

        return {
            "timestamp": datetime.now().isoformat(),
            "nodes": {
                name: node.get_status() for name, node in self.nodes.items()
            },
            "contact_history_count": len(self.contact_history),
        }

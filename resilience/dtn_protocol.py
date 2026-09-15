"""RFC 9171 Bundle Protocol - Store-and-Forward with Custody Transfer"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict
from datetime import datetime, timedelta
from enum import Enum
import hashlib
import json

class BundleStatus(str, Enum):
    CREATED = "created"
    IN_TRANSIT = "in_transit"
    STORED_LOCALLY = "stored_locally"
    DELIVERED = "delivered"
    EXPIRED = "expired"

@dataclass
class Bundle:
    """RFC 9171 Bundle - atomic unit of data that survives network failure"""

    bundle_id: str  # Unique identifier
    source_node: str  # Origin (e.g., "phone_001")
    destination_node: str  # Target (e.g., "central_hub")
    creation_time: datetime

    payload: bytes  # Raw SOS message, disaster data, etc
    payload_type: str  # "sos_message", "sensor_reading", "resource_request"

    copies: int = 1  # L-value: how many copies exist in network
    expiration: datetime = field(default_factory=lambda: datetime.now() + timedelta(hours=24))

    custody_holder: str = ""  # Current node holding this bundle
    custody_history: List[str] = field(default_factory=list)

    status: BundleStatus = BundleStatus.CREATED
    hop_count: int = 0
    max_hops: int = 32

    def __post_init__(self):
        self.custody_history.append(self.source_node)
        self.custody_holder = self.source_node

    def is_expired(self) -> bool:
        return datetime.now() > self.expiration

    def to_bytes(self) -> bytes:
        """Serialize bundle for transmission"""
        header = {
            "bundle_id": self.bundle_id,
            "source_node": self.source_node,
            "destination_node": self.destination_node,
            "creation_time": self.creation_time.isoformat(),
            "copies": self.copies,
            "expiration": self.expiration.isoformat(),
            "custody_holder": self.custody_holder,
            "status": self.status.value,
            "hop_count": self.hop_count,
            "payload_type": self.payload_type,
            "payload_size": len(self.payload),
        }
        header_bytes = json.dumps(header).encode()
        return header_bytes + b"||PAYLOAD||" + self.payload

    @staticmethod
    def from_bytes(data: bytes) -> "Bundle":
        """Deserialize bundle from transmission"""
        parts = data.split(b"||PAYLOAD||", 1)
        header_dict = json.loads(parts[0].decode())
        payload = parts[1] if len(parts) > 1 else b""

        bundle = Bundle(
            bundle_id=header_dict["bundle_id"],
            source_node=header_dict["source_node"],
            destination_node=header_dict["destination_node"],
            creation_time=datetime.fromisoformat(header_dict["creation_time"]),
            payload=payload,
            payload_type=header_dict["payload_type"],
            copies=header_dict["copies"],
            expiration=datetime.fromisoformat(header_dict["expiration"]),
            custody_holder=header_dict["custody_holder"],
            status=BundleStatus(header_dict["status"]),
            hop_count=header_dict["hop_count"],
        )
        return bundle


class DTNNode:
    """Delay-Tolerant Network node - survives disconnection"""

    def __init__(self, node_id: str, storage_quota_mb: int = 500):
        self.node_id = node_id
        self.storage_quota_mb = storage_quota_mb
        self.storage_used_mb = 0

        self.bundles_in_custody: Dict[str, Bundle] = {}  # bundle_id → Bundle
        self.forward_queue: List[Bundle] = []  # Bundles waiting for contact window

        self.contact_log: List[Dict] = []  # History of contacts with other nodes
        self.delivery_log: List[str] = []  # Successfully delivered bundle_ids

    def create_bundle(
        self,
        destination_node: str,
        payload: bytes,
        payload_type: str,
        ttl_hours: int = 24,
        copies: int = 1,
    ) -> Bundle:
        """Create new SOS or data bundle"""

        bundle_id = self._generate_bundle_id(destination_node, payload)

        bundle = Bundle(
            bundle_id=bundle_id,
            source_node=self.node_id,
            destination_node=destination_node,
            creation_time=datetime.now(),
            payload=payload,
            payload_type=payload_type,
            copies=copies,
            expiration=datetime.now() + timedelta(hours=ttl_hours),
        )

        self.bundles_in_custody[bundle_id] = bundle
        self._update_storage_equation()

        return bundle

    def accept_custody(self, bundle: Bundle) -> bool:
        """Accept custody of bundle from another node (Spray-and-Wait)"""

        bundle_size_mb = len(bundle.to_bytes()) / (1024 * 1024)

        # Check if we have storage capacity
        if self.storage_used_mb + bundle_size_mb > self.storage_quota_mb:
            return False  # Buffer full, cannot accept

        # Accept custody
        bundle.custody_holder = self.node_id
        bundle.custody_history.append(self.node_id)
        bundle.status = BundleStatus.STORED_LOCALLY

        self.bundles_in_custody[bundle.bundle_id] = bundle
        self.forward_queue.append(bundle)

        self._update_storage_equation()

        return True

    def spray_and_wait(self, contact_node_id: str) -> List[Bundle]:
        """
        Spray-and-Wait routing: split L copies with contact
        Returns: bundles handed off to contact node
        """

        bundles_to_send = []

        for bundle in self.forward_queue[:]:
            if bundle.copies <= 0 or bundle.is_expired():
                continue

            if bundle.copies == 1:
                # Last copy - wait for direct delivery, don't spray
                continue

            if bundle.destination_node == contact_node_id:
                # Direct delivery - send all copies
                bundle.status = BundleStatus.IN_TRANSIT
                bundles_to_send.append(bundle)
                self.forward_queue.remove(bundle)

            else:
                # Spray: split copies with contact
                # Give contact_node L/2 copies, retain L/2
                new_copies = (bundle.copies + 1) // 2  # L/2 rounded up
                bundle.copies = bundle.copies - new_copies

                # Clone bundle for contact
                contact_bundle = Bundle(
                    bundle_id=bundle.bundle_id,
                    source_node=bundle.source_node,
                    destination_node=bundle.destination_node,
                    creation_time=bundle.creation_time,
                    payload=bundle.payload,
                    payload_type=bundle.payload_type,
                    copies=new_copies,
                    expiration=bundle.expiration,
                    custody_holder=contact_node_id,
                )
                contact_bundle.custody_history = bundle.custody_history.copy()
                contact_bundle.custody_history.append(contact_node_id)
                contact_bundle.status = BundleStatus.IN_TRANSIT

                bundles_to_send.append(contact_bundle)

                # If we're down to 1 copy, freeze it
                if bundle.copies == 1:
                    bundle.status = BundleStatus.STORED_LOCALLY

        self._update_storage_equation()
        return bundles_to_send

    def deliver_bundle(self, bundle_id: str) -> bool:
        """Deliver bundle to destination (data mule arrived, or gateway contact)"""

        if bundle_id not in self.bundles_in_custody:
            return False

        bundle = self.bundles_in_custody[bundle_id]
        bundle.status = BundleStatus.DELIVERED

        self.delivery_log.append(bundle_id)
        del self.bundles_in_custody[bundle_id]

        self._update_storage_equation()

        return True

    def purge_custody(self, bundle_id: str):
        """Purge bundle from custody after central hub confirms delivery"""

        if bundle_id in self.bundles_in_custody:
            del self.bundles_in_custody[bundle_id]
            self._update_storage_equation()

    def cleanup_expired(self):
        """Remove expired bundles from storage"""

        expired = [bid for bid, b in self.bundles_in_custody.items() if b.is_expired()]

        for bid in expired:
            del self.bundles_in_custody[bid]

        self._update_storage_equation()

        return len(expired)

    def _update_storage_equation(self):
        """
        dS_i(t)/dt = Σ(R_ji(t) * C_ji(t)) - Σ(R_ik(t) * C_ik(t) * I_active(e_ik, t))

        S_i(t): Current buffer storage on node i
        R_ji: Incoming data rate from node j
        C_ji: Custody acceptance (0 or 1)
        R_ik: Outgoing transmission rate to node k
        I_active: Indicator if link to k is active
        """

        self.storage_used_mb = sum(
            len(b.to_bytes()) / (1024 * 1024) for b in self.bundles_in_custody.values()
        )

    def get_storage_status(self) -> Dict:
        """Return buffer status"""

        return {
            "node_id": self.node_id,
            "storage_used_mb": self.storage_used_mb,
            "storage_quota_mb": self.storage_quota_mb,
            "percent_full": (self.storage_used_mb / self.storage_quota_mb * 100) if self.storage_quota_mb > 0 else 0,
            "bundles_in_custody": len(self.bundles_in_custody),
            "bundles_delivered": len(self.delivery_log),
        }

    def _generate_bundle_id(self, destination: str, payload: bytes) -> str:
        """Generate unique bundle ID"""

        hash_obj = hashlib.sha256(f"{self.node_id}{destination}{len(payload)}{datetime.now().isoformat()}".encode())
        return hash_obj.hexdigest()[:16]


class CustodyTransferManager:
    """Manages custody handoff between DTN nodes - handles acknowledgments"""

    def __init__(self):
        self.custody_transfers: Dict[str, Dict] = {}  # bundle_id → transfer status

    def initiate_transfer(self, bundle: Bundle, to_node: str):
        """Record start of custody transfer"""

        self.custody_transfers[bundle.bundle_id] = {
            "from_node": bundle.custody_holder,
            "to_node": to_node,
            "timestamp": datetime.now(),
            "acknowledged": False,
        }

    def acknowledge_transfer(self, bundle_id: str, receiving_node: str) -> bool:
        """Confirm receipt and custody acceptance"""

        if bundle_id not in self.custody_transfers:
            return False

        transfer = self.custody_transfers[bundle_id]
        if transfer["to_node"] != receiving_node:
            return False

        transfer["acknowledged"] = True
        transfer["acknowledged_at"] = datetime.now()

        return True

    def broadcast_custody_cleared(self, bundle_id: str) -> bool:
        """Broadcast custody cleared signal (central hub → all nodes purge)"""

        if bundle_id not in self.custody_transfers:
            return False

        transfer = self.custody_transfers[bundle_id]
        transfer["custody_cleared"] = True
        transfer["cleared_at"] = datetime.now()

        return True

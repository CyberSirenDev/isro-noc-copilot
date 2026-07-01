"""
topology.py — Multi-site SD-WAN/MPLS Network Topology Definition

Simulates a realistic enterprise network:
  - 3 Branch sites (CE routers)
  - 1 Hub/Regional aggregation site (PE + CE)
  - 1 Datacenter site (PE + P cores)
  - MPLS L3VPN with BGP/OSPF
  - SD-WAN IPSec overlay tunnels
  - QoS policies (DSCP marking, priority queuing)
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
import json

# ── Device Roles ──────────────────────────────────────────────────────────────

ROLE_CE = "CE"          # Customer Edge
ROLE_PE = "PE"          # Provider Edge (MPLS label imposition)
ROLE_P  = "P"           # Provider Core (MPLS transit)
ROLE_HUB = "HUB-PE"    # Hub aggregation (PE with SD-WAN controller)
ROLE_DC  = "DC-PE"      # Datacenter PE

# ── VPN / VRF Definitions ─────────────────────────────────────────────────────

VRFS = {
    "VPN-CORP": {"rd": "65000:100", "rt_import": "65000:100", "rt_export": "65000:100", "description": "Corporate data VPN"},
    "VPN-VOICE": {"rd": "65000:200", "rt_import": "65000:200", "rt_export": "65000:200", "description": "VoIP / Unified Comms"},
    "VPN-MGMT": {"rd": "65000:900", "rt_import": "65000:900", "rt_export": "65000:900", "description": "OOB Management VPN"},
}

# ── QoS Classes ───────────────────────────────────────────────────────────────

QOS_CLASSES = {
    "EF":   {"dscp": 46, "priority": 1, "bandwidth_pct": 30, "description": "Expedited Forwarding (VoIP)"},
    "AF41": {"dscp": 34, "priority": 2, "bandwidth_pct": 25, "description": "Video Conferencing"},
    "AF21": {"dscp": 18, "priority": 3, "bandwidth_pct": 20, "description": "Business Critical"},
    "BE":   {"dscp": 0,  "priority": 4, "bandwidth_pct": 25, "description": "Best Effort"},
}

# ── Device Dataclass ──────────────────────────────────────────────────────────

@dataclass
class Interface:
    name: str
    ip: str
    mask: str
    bandwidth_mbps: int
    connected_to: Optional[str] = None       # peer device_id
    connected_intf: Optional[str] = None
    mpls_enabled: bool = False
    ospf_area: Optional[str] = None
    vrf: Optional[str] = None

@dataclass
class Device:
    device_id: str
    hostname: str
    role: str
    site: str
    loopback_ip: str
    interfaces: Dict[str, Interface] = field(default_factory=dict)
    bgp_asn: int = 65000
    ospf_router_id: str = ""
    vrfs: List[str] = field(default_factory=list)
    sdwan_enabled: bool = False
    sdwan_tunnel_ips: Dict[str, str] = field(default_factory=dict)  # peer -> tunnel IP

@dataclass
class Link:
    link_id: str
    src_device: str
    src_intf: str
    dst_device: str
    dst_intf: str
    bandwidth_mbps: int
    mpls_enabled: bool = False
    link_type: str = "fiber"   # fiber | wireless | mpls-te

@dataclass
class Tunnel:
    tunnel_id: str
    src_device: str
    dst_device: str
    src_ip: str
    dst_ip: str
    protocol: str = "IPSec"   # IPSec | GRE
    encryption: str = "AES-256-GCM"
    rekey_interval_sec: int = 3600
    vrf: str = "VPN-CORP"

# ── Topology Builder ──────────────────────────────────────────────────────────

class MPLSTopology:
    """
    Constructs and holds the full multi-site SD-WAN/MPLS topology.
    
    Sites:
      BRANCH-1, BRANCH-2, BRANCH-3  → CE routers (10.1.x.0/24)
      HUB                            → Hub PE + CE (10.10.0.0/24)
      DC                             → Datacenter PE + P core (10.100.0.0/24)
    """

    def __init__(self):
        self.devices: Dict[str, Device] = {}
        self.links: Dict[str, Link] = {}
        self.tunnels: Dict[str, Tunnel] = {}
        self._build()

    def _build(self):
        import os
        if os.path.exists("data/custom_topology.json"):
            self.load_custom("data/custom_topology.json")
        elif os.path.exists("data/default_topology.json"):
            self.load_custom("data/default_topology.json")

    def reload(self):
        self.devices.clear()
        self.links.clear()
        self.tunnels.clear()
        self._build()

    def load_custom(self, path: str):
        import os
        if not os.path.exists(path):
            return
        try:
            with open(path, "r") as f:
                data = json.load(f)
            
            for n in data.get("nodes", []):
                dev_id = n.get("id")
                if dev_id not in self.devices:
                    self.devices[dev_id] = Device(
                        device_id=dev_id,
                        hostname=n.get("label", dev_id),
                        role=n.get("role", "Router"),
                        site=n.get("site", "Custom"),
                        loopback_ip=n.get("loopback_ip", "10.0.0.1"),
                        bgp_asn=n.get("bgp_asn", 65000),
                        sdwan_enabled=n.get("sdwan_enabled", False),
                    )
            
            intf_idx = {dev_id: 0 for dev_id in self.devices}
            
            for l in data.get("links", []):
                link_id = l.get("id")
                src = l.get("source")
                dst = l.get("target")
                
                if link_id not in self.links:
                    src_intf = f"GigabitEthernet0/{intf_idx.get(src, 0)}"
                    dst_intf = f"GigabitEthernet0/{intf_idx.get(dst, 0)}"
                    
                    if src in intf_idx: intf_idx[src] += 1
                    if dst in intf_idx: intf_idx[dst] += 1
                    
                    bw = l.get("bandwidth_mbps", 1000)
                    self.links[link_id] = Link(
                        link_id=link_id,
                        src_device=src,
                        src_intf=src_intf,
                        dst_device=dst,
                        dst_intf=dst_intf,
                        bandwidth_mbps=bw
                    )
                    
                    if src in self.devices:
                        self.devices[src].interfaces[src_intf] = Interface(name=src_intf, ip="0.0.0.0", mask="0", bandwidth_mbps=bw)
                    if dst in self.devices:
                        self.devices[dst].interfaces[dst_intf] = Interface(name=dst_intf, ip="0.0.0.0", mask="0", bandwidth_mbps=bw)
                        
            for t in data.get("tunnels", []):
                tid = t.get("id")
                if tid not in self.tunnels:
                    self.tunnels[tid] = Tunnel(
                        tunnel_id=tid,
                        src_device=t.get("source"),
                        dst_device=t.get("target"),
                        src_ip="0.0.0.0",
                        dst_ip="0.0.0.0",
                        protocol=t.get("protocol", "IPSec"),
                        vrf=t.get("vrf", "VPN-CORP")
                    )
        except Exception as e:
            print(f"[Topology] Error loading custom topology: {e}")

    # ── Serialization ─────────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "devices": {k: self._device_to_dict(v) for k, v in self.devices.items()},
            "links": {k: vars(v) for k, v in self.links.items()},
            "tunnels": {k: vars(v) for k, v in self.tunnels.items()},
            "vrfs": VRFS,
            "qos_classes": QOS_CLASSES,
        }

    def _device_to_dict(self, d: Device) -> dict:
        return {
            "device_id": d.device_id,
            "hostname": d.hostname,
            "role": d.role,
            "site": d.site,
            "loopback_ip": d.loopback_ip,
            "bgp_asn": d.bgp_asn,
            "ospf_router_id": d.ospf_router_id,
            "vrfs": d.vrfs,
            "sdwan_enabled": d.sdwan_enabled,
            "interfaces": {k: vars(v) for k, v in d.interfaces.items()},
        }

    def get_device_ids(self) -> List[str]:
        return list(self.devices.keys())

    def get_links_for_device(self, device_id: str) -> List[Link]:
        return [l for l in self.links.values()
                if l.src_device == device_id or l.dst_device == device_id]

    def get_tunnels_for_device(self, device_id: str) -> List[Tunnel]:
        return [t for t in self.tunnels.values()
                if t.src_device == device_id or t.dst_device == device_id]

    def save_json(self, path: str):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

# Singleton topology instance
_topology: Optional[MPLSTopology] = None

def get_topology() -> MPLSTopology:
    global _topology
    if _topology is None:
        _topology = MPLSTopology()
        _topology.load_custom("data/custom_topology.json")
    return _topology

if __name__ == "__main__":
    topo = MPLSTopology()
    print(f"Devices: {list(topo.devices.keys())}")
    print(f"Links:   {len(topo.links)}")
    print(f"Tunnels: {len(topo.tunnels)}")
    topo.save_json("data/topology.json")
    print("Topology saved to data/topology.json")

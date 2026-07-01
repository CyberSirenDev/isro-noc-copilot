"""
digital_twin.py - NetworkX-based Digital Twin
"""

import networkx as nx
from typing import Dict, List, Any
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from simulation.topology import get_topology

class DigitalTwin:
    def __init__(self):
        self.graph = nx.DiGraph()
        self.topo = get_topology()
        self._build_graph()

    def _build_graph(self):
        # 1. Add Device Nodes
        for d_id, d in self.topo.devices.items():
            self.graph.add_node(d_id, type="router", role=d.role, site=d.site)

        # 2. Add Physical Links (bi-directional)
        for link in self.topo.links.values():
            self.graph.add_edge(link.src_device, link.dst_device, type="link", capacity=link.bandwidth_mbps)
            self.graph.add_edge(link.dst_device, link.src_device, type="link", capacity=link.bandwidth_mbps)

        # 3. Add Tunnels (overlay)
        for t in self.topo.tunnels.values():
            self.graph.add_edge(t.src_device, t.dst_device, type="tunnel", vrf=t.vrf, protocol=t.protocol)
            self.graph.add_edge(t.dst_device, t.src_device, type="tunnel", vrf=t.vrf, protocol=t.protocol)

        # 4. Add Services & Users (Mocked for Impact Analysis)
        services = [
            ("SAP ERP", "DC", 1500, "VPN-CORP"),
            ("VoIP Server", "DC", 2000, "VPN-VOICE"),
            ("O365 Gateway", "HUB", 3000, "VPN-CORP")
        ]
        
        for s_name, site, max_users, vrf in services:
            s_id = f"svc_{s_name.replace(' ', '_').lower()}"
            self.graph.add_node(s_id, type="service", name=s_name, vrf=vrf)
            # Find the PE/router in that site
            site_routers = [d_id for d_id, d in self.topo.devices.items() if d.site == site]
            if site_routers:
                # Link service to the first router in the site
                self.graph.add_edge(site_routers[0], s_id, type="service_link")
                self.graph.add_edge(s_id, site_routers[0], type="service_link")

        # 5. Add Branch Users
        branch_users = {
            "BRANCH-1": {"users": 430, "vrf": "VPN-CORP"},
            "BRANCH-2": {"users": 120, "vrf": "VPN-CORP"},
            "BRANCH-3": {"users": 250, "vrf": "VPN-CORP"},
        }
        for site, info in branch_users.items():
            u_id = f"users_{site.lower()}"
            self.graph.add_node(u_id, type="users", count=info["users"], vrf=info["vrf"])
            site_routers = [d_id for d_id, d in self.topo.devices.items() if d.site == site]
            if site_routers:
                self.graph.add_edge(site_routers[0], u_id, type="user_link")
                self.graph.add_edge(u_id, site_routers[0], type="user_link")

    def get_impact_prediction(self, failure_point: str) -> Dict[str, Any]:
        """
        Calculate the impact (blast radius) of a failure on the given node or link.
        """
        if failure_point not in self.graph.nodes:
            # Try to see if it's an interface on a device, default to device name heuristics
            for node in self.graph.nodes:
                if node in failure_point:
                    failure_point = node
                    break

        if failure_point not in self.graph.nodes:
            return {"error": f"Failure point {failure_point} not found in nodes"}

        # Simulate removing the node
        sim_graph = self.graph.copy()
        sim_graph.remove_node(failure_point)

        impacted_services = []
        total_users_affected = 0
        
        # Check connectivity from users to services
        users_nodes = [n for n, attr in self.graph.nodes(data=True) if attr.get("type") == "users"]
        service_nodes = [n for n, attr in self.graph.nodes(data=True) if attr.get("type") == "service"]

        for u in users_nodes:
            for s in service_nodes:
                # Check original graph
                has_orig = nx.has_path(self.graph, u, s)
                # Check simulated graph
                has_sim = nx.has_path(sim_graph, u, s) if u in sim_graph and s in sim_graph else False

                if has_orig and not has_sim:
                    u_count = self.graph.nodes[u].get("count", 0)
                    s_name = self.graph.nodes[s].get("name", s)
                    impacted_services.append(f"{u.replace('users_', 'branch-')} lost access to {s_name}")
                    total_users_affected += u_count

        # De-duplicate total_users_affected logic (each user branch counts once)
        unique_affected_branches = set(msg.split(' ')[0] for msg in impacted_services)
        real_total = 0
        for branch in unique_affected_branches:
            if branch == "branch-branch-1": real_total += 430
            elif branch == "branch-branch-2": real_total += 120
            elif branch == "branch-branch-3": real_total += 250

        return {
            "failure_point": failure_point,
            "total_users_affected": real_total,
            "impacted_services": impacted_services,
            "time_to_impact": "18 minutes" # Example fixed time
        }

_twin = None
def get_digital_twin() -> DigitalTwin:
    global _twin
    if _twin is None:
        _twin = DigitalTwin()
    return _twin

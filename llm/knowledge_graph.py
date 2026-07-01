"""
knowledge_graph.py - NetworkX Graph-RAG Engine

Parses the Containerlab topology and builds a graph of the network entities
and their relationships. Used by the ContextBroker to provide explicit
subgraph context to the LLM.
"""

import yaml
import networkx as nx
from typing import Dict, Any, List

class KnowledgeGraph:
    def __init__(self, topo_path: str = "simulation/topology.clab.yml"):
        self.topo_path = topo_path
        self.G = nx.Graph()
        self._build_graph()

    def _build_graph(self):
        """Parse topology and build the base graph."""
        try:
            with open(self.topo_path, "r") as f:
                topo = yaml.safe_load(f)
                
            # Add Nodes
            for name, data in topo.get("topology", {}).get("nodes", {}).items():
                self.G.add_node(name, 
                                type="device", 
                                kind=data.get("kind", "unknown"),
                                role=data.get("labels", {}).get("role", "unknown"),
                                site=data.get("labels", {}).get("site", "unknown"))

            # Add Links
            for link in topo.get("topology", {}).get("links", []):
                endpoints = link.get("endpoints", [])
                if len(endpoints) == 2:
                    # endpoints look like ["hub-pe01:eth1", "br1-ce01:eth1"]
                    node1, iface1 = endpoints[0].split(":")
                    node2, iface2 = endpoints[1].split(":")
                    self.G.add_edge(node1, node2, type="physical_link", iface1=iface1, iface2=iface2)
                    
            print(f"[KnowledgeGraph] Initialized with {self.G.number_of_nodes()} nodes and {self.G.number_of_edges()} edges.")
        except Exception as e:
            print(f"[KnowledgeGraph] Failed to build graph: {e}")

    def get_device_subgraph(self, device_id: str, radius: int = 1) -> str:
        """Return a string representation of the device's immediate topology."""
        if not self.G.has_node(device_id):
            return f"Device {device_id} not found in topology graph."
            
        subgraph = nx.ego_graph(self.G, device_id, radius=radius)
        
        desc = [f"Topology Context for {device_id}:"]
        
        # Describe node
        node_data = self.G.nodes[device_id]
        desc.append(f"  Role: {node_data.get('role')}, Site: {node_data.get('site')}")
        
        # Describe connections
        desc.append("  Connections:")
        for u, v, data in subgraph.edges(data=True):
            if u == device_id:
                desc.append(f"    - {u}({data.get('iface1')}) <--> {v}({data.get('iface2')})")
            elif v == device_id:
                desc.append(f"    - {v}({data.get('iface2')}) <--> {u}({data.get('iface1')})")
                
        return "\n".join(desc)

# Singleton
_kg = None
def get_knowledge_graph() -> KnowledgeGraph:
    global _kg
    if _kg is None:
        _kg = KnowledgeGraph()
    return _kg

import os

NODES = ["br1-ce01", "br2-ce01", "br3-ce01", "hub-pe01", "dc-p01", "dc-pe01"]

DAEMONS_PE = """zebra=yes
bgpd=yes
ospfd=yes
ldpd=yes
"""

DAEMONS_CE = """zebra=yes
bgpd=yes
ospfd=no
ldpd=no
"""

def generate_configs():
    base_dir = os.path.join(os.path.dirname(__file__), "configs")
    os.makedirs(base_dir, exist_ok=True)
    
    for node in NODES:
        node_dir = os.path.join(base_dir, node)
        os.makedirs(node_dir, exist_ok=True)
        
        # Write daemons file
        daemons = DAEMONS_PE if "pe" in node or "p0" in node else DAEMONS_CE
        with open(os.path.join(node_dir, "daemons"), "w") as f:
            f.write(daemons)
            
        # Write basic frr.conf
        frr_conf = f"""!
frr version 8.5
frr defaults traditional
hostname {node}
log syslog informational
no ipv6 forwarding
!
"""
        
        if node == "hub-pe01":
            frr_conf += """
interface eth4
 ip ospf area 0
 mpls enable
!
router ospf
 network 172.20.0.0/24 area 0
!
router bgp 65000
 neighbor 10.100.0.2 remote-as 65000
 neighbor 10.100.0.2 update-source 10.10.0.1
 address-family ipv4 vpn
  neighbor 10.100.0.2 activate
 exit-address-family
!
"""
        elif node == "dc-p01":
            frr_conf += """
interface eth1
 ip ospf area 0
 mpls enable
!
interface eth2
 ip ospf area 0
 mpls enable
!
router ospf
 network 172.20.0.0/24 area 0
 network 172.20.1.0/24 area 0
!
"""
        elif node == "dc-pe01":
            frr_conf += """
interface eth1
 ip ospf area 0
 mpls enable
!
router ospf
 network 172.20.1.0/24 area 0
!
router bgp 65000
 neighbor 10.10.0.1 remote-as 65000
 neighbor 10.10.0.1 update-source 10.100.0.2
 address-family ipv4 vpn
  neighbor 10.10.0.1 activate
 exit-address-family
!
"""
        elif "br" in node:
            frr_conf += """
router bgp 65000
!
"""
            
        with open(os.path.join(node_dir, "frr.conf"), "w") as f:
            f.write(frr_conf)
            
    print("Generated FRR configs for all nodes in simulation/configs/")

if __name__ == "__main__":
    generate_configs()

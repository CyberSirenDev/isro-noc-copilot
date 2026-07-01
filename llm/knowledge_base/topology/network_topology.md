# Network Topology Reference

## Site Overview

| Site | Device | Role | Loopback | WAN IP | Capacity |
|------|--------|------|----------|--------|----------|
| BRANCH-1 | br1-ce01 | CE | 10.1.1.1 | 172.16.1.2/30 | 100 Mbps |
| BRANCH-2 | br2-ce01 | CE | 10.1.2.1 | 172.16.2.2/30 | 100 Mbps |
| BRANCH-3 | br3-ce01 | CE | 10.1.3.1 | 172.16.3.2/30 | 100 Mbps |
| HUB | hub-pe01 | HUB-PE | 10.10.0.1 | 172.16.1.1/30 | 1 Gbps |
| DATACENTER | dc-p01 | P Core | 10.100.0.1 | 172.20.0.2/30 | 10 Gbps |
| DATACENTER | dc-pe01 | DC-PE | 10.100.0.2 | 172.20.1.1/30 | 10 Gbps |

## BGP Configuration

- AS Number: 65000 (single AS, iBGP)
- Route Reflector: hub-pe01
- All CE routers peer with hub-pe01

## VPN/VRF Definitions

| VPN | RD | Description |
|-----|----|-------------|
| VPN-CORP | 65000:100 | Corporate data |
| VPN-VOICE | 65000:200 | VoIP/UC |
| VPN-MGMT | 65000:900 | OOB Management |

## SD-WAN Overlay

IPSec tunnels: Branch-1↔Hub, Branch-2↔Hub, Branch-3↔Hub
Protocol: IKEv2/IPSec, AES-256-GCM
Rekey interval: 3600 seconds

## QoS Policy

| Class | DSCP | Bandwidth |
|-------|------|-----------|
| EF (VoIP) | 46 | 30% priority |
| AF41 (Video) | 34 | 25% guaranteed |
| AF21 (Business) | 18 | 20% guaranteed |
| BE (Default) | 0 | 25% shared |

## Critical Link Capacities

- Branch→Hub: 100 Mbps each (congestion risk > 75%)
- Hub→DC: 1 Gbps (aggregation link)
- DC internal: 10 Gbps

## Fault Impact Matrix

| Device Down | Services Affected | Sites Impacted |
|-------------|-------------------|----------------|
| hub-pe01 | ALL VPNs | All Branches |
| dc-p01 | VPN-CORP, VPN-VOICE | All Sites |
| br2-ce01 | Branch-2 services | BRANCH-2 |
| Any CE | That site's VPN | That branch |

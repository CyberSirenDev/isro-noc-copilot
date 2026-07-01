#!/bin/bash
echo "Starting Traffic Generators for ISRO NOC Simulator..."

# Start iperf3 servers on the datacenter host
docker exec -d clab-isro-noc-simulator-dc-host iperf3 -s -p 5201
docker exec -d clab-isro-noc-simulator-dc-host iperf3 -s -p 5202
docker exec -d clab-isro-noc-simulator-dc-host iperf3 -s -p 5203

echo "Servers running on DC Host."

# Wait a moment for servers to initialize
sleep 2

# Start clients on branch hosts generating continuous background traffic (10Mbps each)
docker exec -d clab-isro-noc-simulator-br1-host iperf3 -c 172.20.1.2 -p 5201 -t 86400 -b 10M
docker exec -d clab-isro-noc-simulator-br2-host iperf3 -c 172.20.1.2 -p 5202 -t 86400 -b 10M
docker exec -d clab-isro-noc-simulator-br3-host iperf3 -c 172.20.1.2 -p 5203 -t 86400 -b 10M

echo "Clients running on Branch Hosts."
echo "Traffic is now flowing across the MPLS/SD-WAN network!"

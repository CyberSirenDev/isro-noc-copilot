# BGP Route Flap Runbook

## RB-003: BGP Session Instability and Route Flapping

**Fault Type**: BGP_ROUTE_FLAP  
**Severity**: HIGH  
**Affected Services**: VPN-CORP, VPN-VOICE, VPN-MGMT  

### Symptoms
- BGP session cycling: ESTABLISHED → IDLE → ACTIVE → ESTABLISHED
- Route table churn: prefixes appearing/disappearing
- Traffic blackholing (30–120 second outages per flap)
- Syslog: `%BGP-5-ADJCHANGE: neighbor X.X.X.X Down Hold Timer Expired`
- Downstream sites unable to reach datacenter resources

### BGP State Machine Reference
```
IDLE → CONNECT → ACTIVE → OPENSENT → OPENCONFIRM → ESTABLISHED
```
- **IDLE**: No attempt to connect. Admin-down or backoff timer.
- **ACTIVE**: TCP connection failing — check reachability, firewall, ACL.
- **ESTABLISHED**: Operational — all prefix exchanges complete.

### Diagnosis Steps

1. **Check BGP neighbor summary**
   ```
   show bgp summary
   show bgp neighbors X.X.X.X | include BGP state|Hold|Keepalive|Notification
   ```

2. **Review BGP NOTIFICATION messages** (reason for session drops)
   ```
   show bgp neighbors X.X.X.X | include received NOTIFICATION
   debug ip bgp X.X.X.X events
   ```

3. **Verify TCP connectivity to BGP peer**
   ```
   ping X.X.X.X source Loopback0 repeat 100
   telnet X.X.X.X 179
   ```

4. **Check for route policy conflicts**
   ```
   show ip bgp X.X.X.X received-routes
   show ip bgp X.X.X.X advertised-routes
   ```

5. **Inspect hold timer consistency**
   - Local: `show bgp neighbors | include Hold time`
   - Both peers must have compatible hold times (either both use default 180s or match)

### Remediation Actions

**Immediate**:
1. Apply BGP route dampening to suppress flapping prefixes:
   ```
   router bgp 65000
    bgp dampening 10 2000 3000 60
   ```
   (half-life=10min, reuse=2000, suppress=3000, max-suppress=60min)

2. Pre-position static failover routes for critical prefixes:
   ```
   ip route vrf VPN-CORP 10.1.3.0 255.255.255.0 172.16.3.1 254
   ```

3. Manually clear BGP session to force clean reconnection:
   ```
   clear ip bgp X.X.X.X soft
   ```

**Short-term**:
- Reduce keepalive/holdtime for faster failure detection:
  ```
  neighbor X.X.X.X timers 10 30
  ```
- Review and align BGP UPDATE policies between CE and PE

### Recovery Criteria
- BGP session ESTABLISHED for > 5 minutes without drop
- Full routing table restored (verify prefix count matches baseline)
- No BGP NOTIFICATION messages in last 15 minutes

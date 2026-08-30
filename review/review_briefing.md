# Review briefing

Companion to `review/review_log.csv`. One section per case: what the model
said, what the answer key says, and what it cited as evidence.

The signals are measurements, not verdicts. **Overlap** is how much of the
expected fault's distinctive vocabulary the model's root cause reuses — a low
score can mean a wrong answer *or* a right answer in different words, so it
marks cases to read carefully, nothing more. **Evidence** is whether every
identifier the model cited actually appears in what it was given.

**Read these 6 first:** C14, C20, C21, C26, C28, C29

For each case ask: does the root cause name the same mechanism as the
expected fault, and does the cited evidence support it? Then record
Accepted / Edited / Rejected in the CSV, and write in your own words what
the model missed.

---

## C01 — VLAN / High

- **AI confidence:** high   
- **Overlap with answer key:** 50%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 2`, model said `Layer 2`

**Symptom**  
PC1 (VLAN 20, SW1) cannot reach Server1 (VLAN 20, SW2). PC1 can ping its own gateway and other hosts in VLAN 20 on SW1.

**Model's root cause**  
VLAN 20 is not permitted on the trunk between SW1 and SW2, so traffic for that VLAN is dropped at Layer 2.

**Expected fault (answer key)**  
Trunk on SW1 (Gi0/1) has 'switchport trunk allowed vlan' set to 1,10,30 -- VLAN 20 is not permitted across the trunk, so VLAN 20 traffic from SW1 never reaches SW2.

**Evidence the model cited**  
> SW1 trunk shows 'Vlans allowed on trunk ... 1,10,30' while SW2 trunk shows '1,10,20,30'. VLAN 20 is missing on SW1.

**Show output it was given**

```
SW1# show interfaces trunk
Port      Mode    Encapsulation  Status     Native vlan
Gi0/1     on      802.1q         trunking   1
Port      Vlans allowed on trunk
Gi0/1     1,10,30
SW2# show interfaces trunk
Port      Mode    Encapsulation  Status     Native vlan
Gi0/1     on      802.1q         trunking   1
Port      Vlans allowed on trunk
Gi0/1     1,10,20,30
```

---

## C02 — VLAN / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 43%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 2`, model said `Layer 2`

**Symptom**  
PC2 plugged into SW1 Fa0/8 gets no link-layer connectivity at all; port LED is amber and interface never comes up in 'connected' state.

**Model's root cause**  
The access port is assigned to VLAN 50, but VLAN 50 does not exist or is inactive, so the port stays in an unusable state and never comes up.

**Expected fault (answer key)**  
VLAN 50 does not exist in the switch's VLAN database (only 1, 10, 30 are defined), so Fa0/8's access VLAN is inactive and the port cannot forward traffic.

**Evidence the model cited**  
> show interfaces Fa0/8 switchport shows 'Access Mode VLAN: 50 (Inactive)' and 'show vlan brief' lists no VLAN 50 entry.

**Show output it was given**

```
SW1# show vlan brief
VLAN Name                             Status    Ports
1    default                          active    Gi0/1, Gi0/2
10   Sales                             active    Fa0/1-4
30   Servers                           active    Fa0/9-12
SW1# show interfaces Fa0/8 switchport
Name: Fa0/8
Administrative Mode: static access
Access Mode VLAN: 50 (Inactive)
```

---

## C03 — VLAN / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 60%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 2`, model said `Layer 2`

**Symptom**  
PC3 was moved to the Finance VLAN by IT but is still receiving an IP address and connectivity consistent with the old Sales VLAN.

**Model's root cause**  
The access port fa0/6 is still configured for VLAN 10, so the PC continues to receive a Sales VLAN address and policies.

**Expected fault (answer key)**  
Fa0/6 access VLAN was never changed from 10 to 40; the port config still assigns PC3 to the old Sales VLAN.

**Evidence the model cited**  
> Running-config for fa0/6 shows 'switchport access vlan 10'.

**Show output it was given**

```
SW1# show running-config interface fa0/6
interface FastEthernet0/6
 switchport mode access
 switchport access vlan 10
 no shutdown
```

---

## C04 — VLAN / Low

- **AI confidence:** high   
- **Overlap with answer key:** 79%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 2`, model said `Layer 2`

**Symptom**  
Intermittent connectivity and CDP native VLAN mismatch warnings logged between SW1 and SW2; some untagged traffic seems to land in the wrong VLAN.

**Model's root cause**  
Native VLAN mismatch on the trunk between SW1 and SW2; SW1 uses VLAN 1 as native while SW2 uses VLAN 99, causing untagged frames to be placed in the wrong VLAN and resulting in intermittent connectivity.

**Expected fault (answer key)**  
Native VLAN mismatch on the trunk (SW1 = VLAN 1, SW2 = VLAN 99) causes untagged frames to be misdelivered between VLANs.

**Evidence the model cited**  
> SW1 trunk shows 'Native vlan 1' while SW2 trunk shows 'Native vlan 99' and the log reports '%CDP-4-NATIVE_VLAN_MISMATCH' on Gi0/2.

**Show output it was given**

```
SW1# show interfaces gi0/2 trunk
Port      Mode    Encapsulation  Status     Native vlan
Gi0/2     on      802.1q         trunking   1
SW2# show interfaces gi0/2 trunk
Port      Mode    Encapsulation  Status     Native vlan
Gi0/2     on      802.1q         trunking   99
%CDP-4-NATIVE_VLAN_MISMATCH: Native VLAN mismatch discovered on GigabitEthernet0/2
```

---

## C05 — Gateway / High

- **AI confidence:** high   
- **Overlap with answer key:** 60%
- **Evidence:** FROM_CONTEXT — some identifiers came from the symptom/topology, not the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
PC4 (192.168.30.10/24) can ping other hosts on its own subnet but cannot reach anything outside VLAN 30, including the router.

**Model's root cause**  
PC4 is using an incorrect default gateway (192.168.30.100) that does not exist on the router; the router's VLAN 30 interface is actually 192.168.30.1, so the host cannot reach any off‑subnet destination.

**Expected fault (answer key)**  
PC4's default gateway (192.168.30.100) does not match the router subinterface IP (192.168.30.1); the gateway field is misconfigured.

**Evidence the model cited**  
> PC4 ipconfig shows 'Default Gateway.: 192.168.30.100' while the topology note and router config state 'Gi0/0/1.30 is configured as 192.168.30.1/24' and the ping to 192.168.30.1 times out.

**Show output it was given**

```
PC4> ipconfig
IP Address.....: 192.168.30.10
Subnet Mask.....: 255.255.255.0
Default Gateway.: 192.168.30.100
PC4> ping 192.168.30.1
Request timed out. (4/4)
```

---

## C06 — Gateway / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 83%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
PC5 can communicate with every device on its local subnet but 'ping 8.8.8.8' and any off-subnet destination fail with 'Destination host unreachable' generated locally.

**Model's root cause**  
PC5 has no default gateway configured, so it cannot forward traffic to any off‑subnet address and generates 'Destination host unreachable' locally.

**Expected fault (answer key)**  
No default gateway is configured on PC5, so the PC has no route off its local subnet.

**Evidence the model cited**  
> 'ipconfig' shows 'Default Gateway.: 0.0.0.0', indicating no gateway is set on the host.

**Show output it was given**

```
PC5> ipconfig
IP Address.....: 192.168.10.55
Subnet Mask.....: 255.255.255.0
Default Gateway.: 0.0.0.0
```

---

## C07 — Gateway / High

- **AI confidence:** high   
- **Overlap with answer key:** 45%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 2`  ← differs

**Symptom**  
All hosts in VLAN 40 lost connectivity to everything, including their own gateway, at the same time.

**Model's root cause**  
The VLAN 40 gateway interface is administratively shut down, so hosts cannot reach their default gateway.

**Expected fault (answer key)**  
The router subinterface for VLAN 40 (Gi0/0/1.40) is administratively down, taking the entire VLAN's gateway offline.

**Evidence the model cited**  
> show ip interface brief shows GigabitEthernet0/0/1.40 status 'administratively down' and protocol 'down'.

**Show output it was given**

```
R1# show ip interface brief
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0/1.10 192.168.10.1   YES manual up                    up
GigabitEthernet0/0/1.40 192.168.40.1   YES manual administratively down down
```

---

## C08 — Gateway / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 60%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 2`  ← differs

**Symptom**  
PC6 has intermittent connectivity to the gateway -- pings alternate between success and 'Reply from 192.168.20.1: Destination host unreachable', and MAC table for the gateway IP keeps flapping.

**Model's root cause**  
Duplicate IP/MAC conflict on VLAN 20 – two different MAC addresses (0050.0000.AAAA and 0050.0000.BBBB) are associated with the gateway IP 192.168.20.1, causing ARP flapping and intermittent reachability.

**Expected fault (answer key)**  
Duplicate IP address 192.168.20.1 -- a second device (likely a misconfigured PC or rogue router) is also using the gateway address, causing ARP flapping.

**Evidence the model cited**  
> SW1# show ip arp | include 192.168.20.1
Internet  192.168.20.1   -   0050.0000.AAAA  ARPA  Vlan20
Internet  192.168.20.1   -   0050.0000.BBBB  ARPA  Vlan20

**Show output it was given**

```
R1# show ip interface brief | include 20
GigabitEthernet0/0/1.20 192.168.20.1   YES manual up   up
SW1# show ip arp | include 192.168.20.1
Internet  192.168.20.1   -   0050.0000.AAAA  ARPA  Vlan20
Internet  192.168.20.1   -   0050.0000.BBBB  ARPA  Vlan20
```

---

## C09 — DHCP / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 62%
- **Evidence:** DERIVED — identifiers computed from shown values (masks, ports, abbreviations)
- **OSI:** expected `Layer 7`, model said `Layer 3`  ← differs

**Symptom**  
New PCs added to VLAN 10 get 'Automatic Private IP Addressing failed' / APIPA 169.254.x.x address instead of a DHCP lease, while existing PCs still work.

**Model's root cause**  
The DHCP pool for VLAN 10 is exhausted – it shows 254 leased addresses out of a /24, leaving no free addresses for new clients.

**Expected fault (answer key)**  
The DHCP pool for VLAN 10 has 254 leases active out of a possible 254 usable addresses -- the pool is exhausted, so new clients cannot obtain a lease.

**Evidence the model cited**  
> show ip dhcp pool SALES reports 'Leased addresses : 254' for network 192.168.10.0/24 (255 usable hosts) with only one excluded address, meaning all usable addresses are already assigned.

**Show output it was given**

```
R1# show ip dhcp pool SALES
Pool SALES :
 Network         : 192.168.10.0    mask 255.255.255.0
 Leased addresses : 254
 Excluded addresses : 192.168.10.1 - 192.168.10.1
```

---

## C10 — DHCP / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 58%
- **Evidence:** DERIVED — identifiers computed from shown values (masks, ports, abbreviations)
- **OSI:** expected `Layer 7`, model said `Layer 3`  ← differs

**Symptom**  
PCs in VLAN 30 receive an IP address via DHCP, but the assigned default gateway is unreachable and doesn't match the router's actual interface address.

**Model's root cause**  
The DHCP pool for VLAN 30 is configured with an incorrect default‑router address (192.168.30.254) that does not exist on the router, so clients receive an unreachable gateway.

**Expected fault (answer key)**  
The DHCP pool's default-router option (192.168.30.254) does not match the router's real interface IP (192.168.30.1), so clients get a gateway that doesn't exist.

**Evidence the model cited**  
> In the DHCP pool definition: 'default-router 192.168.30.254' while the router interface is documented as 192.168.30.1/24.

**Show output it was given**

```
R1# show run | section ip dhcp pool SERVERS
ip dhcp pool SERVERS
 network 192.168.30.0 255.255.255.0
 default-router 192.168.30.254
 dns-server 8.8.8.8
```

---

## C11 — DHCP / High

- **AI confidence:** medium   
- **Overlap with answer key:** 55%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
PCs in VLAN 40, a remote subnet reached only through R1, never receive a DHCP-assigned address at all; DHCP works fine for VLANs directly attached to the DHCP server's own subnet.

**Model's root cause**  
DHCP requests from VLAN 40 never reach the DHCP server because the router interface for that VLAN lacks a DHCP relay (ip helper-address) configuration.

**Expected fault (answer key)**  
No 'ip helper-address 192.168.99.10' is configured on Gi0/0/1.40, so DHCP broadcast requests from VLAN 40 are never relayed to the remote DHCP server.

**Evidence the model cited**  
> The interface gi0/0/1.40 configuration shows only encapsulation and IP address; there is no 'ip helper-address' line present.

**Show output it was given**

```
R1# show run interface gi0/0/1.40
interface GigabitEthernet0/0/1.40
 encapsulation dot1Q 40
 ip address 192.168.40.1 255.255.255.0
```

---

## C12 — DHCP / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 50%
- **Evidence:** FROM_CONTEXT — some identifiers came from the symptom/topology, not the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
PC7 in VLAN 50 receives an IP address from DHCP, but it is on a completely different subnet than the router's VLAN 50 interface, so the PC cannot reach its gateway.

**Model's root cause**  
The DHCP pool GUEST is configured with the wrong network (192.168.5.0/24) while the VLAN 50 interface is 192.168.50.1/24, so clients receive addresses that are not on the router's subnet and cannot reach their gateway.

**Expected fault (answer key)**  
The DHCP pool network statement (192.168.5.0/24) does not match the actual VLAN 50 subnet (192.168.50.0/24), so leased addresses are unusable on that segment.

**Evidence the model cited**  
> show run | section ip dhcp pool GUEST shows 'network 192.168.5.0 255.255.255.0' and 'default-router 192.168.50.1' while the topology note states 'R1 Gi0/0/1.50 is 192.168.50.1/24'.

**Show output it was given**

```
R1# show run | section ip dhcp pool GUEST
ip dhcp pool GUEST
 network 192.168.5.0 255.255.255.0
 default-router 192.168.50.1
```

---

## C13 — DNS / Low

- **AI confidence:** high   
- **Overlap with answer key:** 38%
- **Evidence:** FROM_CONTEXT — some identifiers came from the symptom/topology, not the show output
- **OSI:** expected `Layer 7`, model said `Layer 7`

**Symptom**  
PC8 can successfully 'ping 192.168.30.20' (Server1) but 'ping server1.netsage.local' fails with 'Ping request could not find host'.

**Model's root cause**  
The PC has no DNS server configured (DNS Servers: 0.0.0.0), so it cannot resolve server1.netsage.local despite being able to reach the host by IP.

**Expected fault (answer key)**  
PC8 has no DNS server configured (0.0.0.0), so it cannot resolve any hostnames even though IP connectivity works.

**Evidence the model cited**  
> PC8 ipconfig shows 'DNS Servers.....: 0.0.0.0' while ping to 192.168.30.20 succeeds.

**Show output it was given**

```
PC8> ipconfig /all
IP Address.....: 192.168.10.40
Default Gateway.: 192.168.10.1
DNS Servers.....: 0.0.0.0
```

---

## C14 — DNS / Medium ⚑

- **AI confidence:** low   
- **Overlap with answer key:** 10%
- **Evidence:** ASSERTED_ABSENT — claims something is missing -- check that it really is
- **OSI:** expected `Layer 7`, model said `Layer 3/4`  ← differs

**Symptom**  
Every PC behind R1 can ping the DNS server directly but name resolution fails for all of them, and R1's own 'ping server1.netsage.local' also fails.

**Model's root cause**  
The router can reach the DNS server at layer‑3 (ping works) but DNS queries are not getting a response, most likely because UDP/TCP port 53 traffic is being blocked (e.g., by an ACL on the interface toward the DNS server) or the DNS server is not listening on the address the router is using.

**Expected fault (answer key)**  
The configured name-server address (192.168.30.50) is not the real DNS server (192.168.30.5) -- a typo/wrong IP means lookups are sent nowhere useful.

**Evidence the model cited**  
> R1 can ping the DNS server (implied by 'Every PC behind R1 can ping the DNS server directly') yet 'ping server1.netsage.local' fails, indicating name resolution queries are not succeeding despite layer‑3 connectivity.

**Show output it was given**

```
R1# show run | include name-server|domain lookup
ip domain lookup
ip name-server 192.168.30.50
```

---

## C15 — DNS / Low

- **AI confidence:** high   
- **Overlap with answer key:** 36%
- **Evidence:** ASSERTED_ABSENT — claims something is missing -- check that it really is
- **OSI:** expected `Layer 7`, model said `Layer 7`

**Symptom**  
'ping server1.netsage.local' works, but 'ping printer1.netsage.local' fails with unknown host, even though the printer itself is reachable by IP.

**Model's root cause**  
The DNS zone does not contain an A record for printer1.netsage.local, so the name cannot be resolved even though the device is reachable by IP.

**Expected fault (answer key)**  
No A record exists for printer1 in the netsage.local zone; the missing DNS entry causes resolution failure for that host specifically.

**Evidence the model cited**  
> The 'show host-records netsage.local' output lists only server1 and switch1 A records; there is no entry for printer1.

**Show output it was given**

```
DNS1# show host-records netsage.local
server1     A   192.168.30.20
switch1     A   192.168.30.2
```

---

## C16 — DNS / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 60%
- **Evidence:** ASSERTED_ABSENT — claims something is missing -- check that it really is
- **OSI:** expected `Layer 7`, model said `Layer 7`

**Symptom**  
PC9 can resolve internet names like google.com but cannot resolve internal names such as server1.netsage.local.

**Model's root cause**  
The client is configured to use only the public DNS server (8.8.8.8), which has no knowledge of the internal zone netsage.local, so internal names cannot be resolved.

**Expected fault (answer key)**  
PC9 is configured only with the public DNS server (8.8.8.8), which has no record of the internal netsage.local zone; it needs the internal DNS server (192.168.30.5).

**Evidence the model cited**  
> PC9 ipconfig shows 'DNS Servers.....: 8.8.8.8' and no entry for the internal DNS server 192.168.30.5.

**Show output it was given**

```
PC9> ipconfig /all
IP Address.....: 192.168.10.42
Default Gateway.: 192.168.10.1
DNS Servers.....: 8.8.8.8
```

---

## C17 — Routing / High

- **AI confidence:** medium   
- **Overlap with answer key:** 50%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
PC10 in VLAN 10 (behind R1) cannot reach Server2 in VLAN 60 (behind R2). Traceroute from PC10 dies at R1's own interface.

**Model's root cause**  
R1 has no route to the 192.168.60.0/24 network, so traffic from PC10 is dropped at R1.

**Expected fault (answer key)**  
R1 has no route (static or via a routing protocol) to 192.168.60.0/24, so traffic destined for VLAN 60 is dropped at R1.

**Evidence the model cited**  
> 'show ip route' on R1 lists the directly‑connected 192.168.10.0/24 and 10.0.0.0/30 networks, and explicitly states '192.168.60.0/24 is not in the routing table'.

**Show output it was given**

```
R1# show ip route
C    192.168.10.0/24 is directly connected, GigabitEthernet0/0/1.10
C    10.0.0.0/30 is directly connected, Serial0/1/0
     192.168.60.0/24 is not in the routing table
```

---

## C18 — Routing / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 36%
- **Evidence:** ASSERTED_ABSENT — claims something is missing -- check that it really is
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
Two directly connected routers, R1 and R2, cannot ping each other across their shared link even though both interfaces show 'up/up'.

**Model's root cause**  
The two serial interfaces are configured with IP addresses that are not in the same /30 subnet, so they cannot communicate at Layer 3 despite the link being up.

**Expected fault (answer key)**  
R1 (10.0.0.1) and R2 (10.0.0.5) are configured with masks/addressing that put them in different /30 subnets, so they cannot reach each other at Layer 3 despite the link being physically up.

**Evidence the model cited**  
> R1 shows Serial0/1/0 10.0.0.1 and R2 shows Serial0/1/0 10.0.0.5, which are not within the same 10.0.0.0/30 network (hosts would be .1 and .2).

**Show output it was given**

```
R1# show ip interface brief | include Serial
Serial0/1/0  10.0.0.1   YES manual up   up
R2# show ip interface brief | include Serial
Serial0/1/0  10.0.0.5   YES manual up   up
```

---

## C19 — Routing / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 60%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
R1 and R2 run OSPF but R1's routing table never learns any routes from R2, despite the link between them being up.

**Model's root cause**  
OSPF adjacency fails because R1 and R2 are configured in different OSPF areas (R1 area 0, R2 area 1), so they will never become neighbors and R1 will not learn R2's routes.

**Expected fault (answer key)**  
OSPF area mismatch on the shared link -- R1 advertises the network in area 0 while R2 advertises it in area 1, so the OSPF neighbor adjacency never forms and no routes are exchanged.

**Evidence the model cited**  
> R1 run config: 'network 10.0.0.0 0.0.0.3 area 0' ; R2 run config: 'network 10.0.0.0 0.0.0.3 area 1' and 'show ip ospf neighbor' on R1 shows no neighbors.

**Show output it was given**

```
R1# show ip ospf neighbor
(no output)
R1# show run | section router ospf
router ospf 1
 network 10.0.0.0 0.0.0.3 area 0
R2# show run | section router ospf
router ospf 1
 network 10.0.0.0 0.0.0.3 area 1
```

---

## C20 — Routing / High ⚑

- **AI confidence:** medium   
- **Overlap with answer key:** 15%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3/4`  ← differs

**Symptom**  
Traffic from VLAN 10 toward the internet-simulated network (0.0.0.0/0) is being silently dropped; traceroute shows packets reaching R1 and then disappearing.

**Model's root cause**  
The default route is present, but traffic from internal VLANs likely never gets NATed before exiting the serial interface, so the ISP-simulated router drops the packets with no reply, causing the silent drop.

**Expected fault (answer key)**  
The default route's next-hop (10.0.0.10) is not a valid address on R1's connected /30 (10.0.0.0/30, valid host is 10.0.0.2), so the route resolves to a black hole.

**Evidence the model cited**  
> Static default route exists: 'S*   0.0.0.0/0 [1/0] via 10.0.0.10', and the serial interface is up, yet traceroute stops at R1 with no further hops.

**Show output it was given**

```
R1# show ip route static
S*   0.0.0.0/0 [1/0] via 10.0.0.10
R1# show ip interface brief | include Serial
Serial0/1/0  10.0.0.1   YES manual up   up
```

---

## C21 — ACL / High ⚑

- **AI confidence:** high   
- **Overlap with answer key:** 23%
- **Evidence:** DERIVED — identifiers computed from shown values (masks, ports, abbreviations)
- **OSI:** expected `Layer 3/4`, model said `Layer 3/4`

**Symptom**  
PC gets an IP but cannot reach the web server in VLAN 30; gateway ping works fine. HTTP and HTTPS both fail; ICMP to the server also fails.

**Model's root cause**  
The inbound ACL on the VLAN 10 subinterface only permits SSH (port 22) to the server and then denies all other IP traffic, so HTTP/HTTPS and ICMP are being blocked.

**Expected fault (answer key)**  
ACL 101 only permits SSH (tcp/22) to the server and implicitly denies everything else, including ICMP and HTTP/HTTPS -- likely inter-VLAN routing/ACL issue at Layer 3/4 as expected, confirmed by the 124 matches on the deny-all line.

**Evidence the model cited**  
> ACL 101 shows '10 permit tcp any host 192.168.30.20 eq 22' and '20 deny ip any any (124 matches)'; no permit entries for ports 80/443 or ICMP.

**Show output it was given**

```
R1# show access-lists 101
Extended IP access list 101
    10 permit tcp any host 192.168.30.20 eq 22
    20 deny ip any any (124 matches)
R1# show ip route
C    192.168.30.0/24 is directly connected, GigabitEthernet0/0/1.30
```

---

## C22 — ACL / Medium

- **AI confidence:** medium   
- **Overlap with answer key:** 36%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3/4`, model said `Layer 3/4`

**Symptom**  
Server1 in VLAN 30 can send requests out to PC11 in VLAN 10, but replies never make it back to Server1 -- the session times out.

**Model's root cause**  
The outbound ACL 102 on the VLAN 30 subinterface permits only new TCP connections to 192.168.30.20 port 80 and then denies everything else, so return traffic (e.g., TCP ACK/FIN or other protocols) from PC11 is being dropped, causing the one‑way communication.

**Expected fault (answer key)**  
ACL 102 is applied 'out' on Gi0/0/1.30 instead of 'in', so it filters traffic leaving toward VLAN 30 (including return traffic) rather than traffic entering from VLAN 10 as intended.

**Evidence the model cited**  
> Interface gi0/0/1.30 shows 'ip access-group 102 out' and ACL 102 contains '10 permit tcp any host 192.168.30.20 eq 80' followed by '20 deny ip any any', which matches all other traffic.

**Show output it was given**

```
R1# show run interface gi0/0/1.30
interface GigabitEthernet0/0/1.30
 ip address 192.168.30.1 255.255.255.0
 ip access-group 102 out
R1# show access-lists 102
Extended IP access list 102
    10 permit tcp any host 192.168.30.20 eq 80
    20 deny ip any any
```

---

## C23 — ACL / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 35%
- **Evidence:** DERIVED — identifiers computed from shown values (masks, ports, abbreviations)
- **OSI:** expected `Layer 3/4`, model said `Layer 3/4`

**Symptom**  
Host 192.168.10.50 should be explicitly permitted HTTPS to the server, but it is being blocked along with the rest of the subnet.

**Model's root cause**  
The ACL denies the entire 192.168.10.0/24 subnet before the specific permit for 192.168.10.50, so traffic from .50 matches line 10 and is dropped.

**Expected fault (answer key)**  
The broad deny statement (line 10) is evaluated before the specific permit for 192.168.10.50 (line 20); since ACL processing stops at first match, the host is denied before the permit is ever reached. The permit and deny need to be reordered.

**Evidence the model cited**  
> Line 10: 'deny ip 192.168.10.0 0.0.0.255 host 192.168.30.20' appears before line 20, which permits only host 192.168.10.50 TCP/443.

**Show output it was given**

```
R1# show access-lists 103
Extended IP access list 103
    10 deny ip 192.168.10.0 0.0.0.255 host 192.168.30.20
    20 permit tcp host 192.168.10.50 host 192.168.30.20 eq 443
```

---

## C24 — ACL / Low

- **AI confidence:** high   
- **Overlap with answer key:** 43%
- **Evidence:** FROM_CONTEXT — some identifiers came from the symptom/topology, not the show output
- **OSI:** expected `Layer 3/4`, model said `Layer 3/4`

**Symptom**  
Hosts in 192.168.11.0/24 (a newly added subnet in the same building) are unexpectedly being blocked by a rule meant only for 192.168.10.0/24.

**Model's root cause**  
The ACL mask is too broad – 0.0.1.255 matches both 192.168.10.0/24 and 192.168.11.0/24, so traffic from the new subnet is also denied.

**Expected fault (answer key)**  
Wildcard mask 0.0.1.255 on line 10 covers both 192.168.10.0/24 and 192.168.11.0/24 (a /23-sized block), unintentionally denying the new subnet too. The wildcard mask should be 0.0.0.255.

**Evidence the model cited**  
> Line 10: 'deny ip 192.168.10.0 0.0.1.255 host 192.168.30.30' – the wildcard 0.0.1.255 includes the .11.0 network.

**Show output it was given**

```
R1# show access-lists 104
Extended IP access list 104
    10 deny ip 192.168.10.0 0.0.1.255 host 192.168.30.30
    20 permit ip any any
```

---

## C25 — NAT / High

- **AI confidence:** medium   
- **Overlap with answer key:** 50%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
All internal PCs can ping each other and their gateway but cannot reach the simulated internet (ISP router) at all.

**Model's root cause**  
NAT is defined but the interfaces lack the required 'ip nat inside' / 'ip nat outside' statements, so no traffic is being translated and the ISP router never sees internal packets.

**Expected fault (answer key)**  
No interfaces are marked 'ip nat inside' or 'ip nat outside' -- NAT is configured but never applied to any interface, so no translations occur.

**Evidence the model cited**  
> The NAT pool and overload rule are present ('ip nat pool INSIDE-POOL …' and 'ip nat inside source list 1 pool INSIDE-POOL overload'), yet 'show ip nat translations' is empty, indicating no traffic is being NATed.

**Show output it was given**

```
R1# show ip nat translations
(empty)
R1# show run | include ip nat
ip nat pool INSIDE-POOL 203.0.113.10 203.0.113.20 netmask 255.255.255.0
ip nat inside source list 1 pool INSIDE-POOL overload
```

---

## C26 — NAT / Medium ⚑

- **AI confidence:** medium   
- **Overlap with answer key:** 42%
- **Evidence:** HALLUCINATED — CITES SOMETHING THE MODEL WAS NEVER GIVEN
- **Not in any input:** `192.168.20.0/24`
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
PCs in VLAN 10 can reach the internet fine, but PCs in VLAN 20 cannot, even though both are routed through the same R1/NAT setup.

**Model's root cause**  
NAT overload ACL 1 only includes the 192.168.10.0/24 network, so traffic from VLAN 20 is not matched for NAT and therefore cannot reach the internet.

**Expected fault (answer key)**  
NAT access-list 1 only permits the VLAN 10 subnet (192.168.10.0/24); VLAN 20 (192.168.20.0/24) is missing from the list, so it is never translated.

**Evidence the model cited**  
> show access-lists 1 displays only '10 permit 192.168.10.0 0.0.0.255' and no entry for 192.168.20.0/24.

**Show output it was given**

```
R1# show access-lists 1
Standard IP access list 1
    10 permit 192.168.10.0 0.0.0.255
```

---

## C27 — NAT / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 90%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3`

**Symptom**  
External test host cannot reach the internal web server via its public address 203.0.113.5; internal clients can still reach the server fine.

**Model's root cause**  
The static NAT entry maps the wrong inside address (192.168.30.200) to the public IP, so external traffic is being translated to a non‑existent server.

**Expected fault (answer key)**  
The static NAT entry maps the public address to the wrong inside local address (192.168.30.200 instead of the server's real address, 192.168.30.20).

**Evidence the model cited**  
> show run | include ip nat inside source static → 'ip nat inside source static 192.168.30.200 203.0.113.5'

**Show output it was given**

```
R1# show run | include ip nat inside source static
ip nat inside source static 192.168.30.200 203.0.113.5
```

---

## C28 — NAT / Low ⚑

- **AI confidence:** high   
- **Overlap with answer key:** 25%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3/4`  ← differs

**Symptom**  
Internet access works for most PCs most of the time, but during busy periods some PCs suddenly lose the ability to reach external hosts until traffic dies down.

**Model's root cause**  
The NAT pool is fully allocated (10/10 addresses) and additional outbound connections are being dropped, causing intermittent loss of Internet access during high traffic periods.

**Expected fault (answer key)**  
The NAT pool has only 10 public addresses and one-to-one (non-overload) translation is used; the pool is fully allocated (100%) with 37 misses, so new translation requests fail once the pool is exhausted.

**Evidence the model cited**  
> show ip nat statistics reports 'total addresses 10, allocated 10 (100%)' and 'misses 37', indicating the pool is exhausted and translation attempts are missing.

**Show output it was given**

```
R1# show ip nat statistics
Total active translations: 10 (0 static, 10 dynamic)
Pool INSIDE-POOL: netmask 255.255.255.0
        start 203.0.113.10 end 203.0.113.19
        total addresses 10, allocated 10 (100%), misses 37
```

---

## C29 — Wireless / High ⚑

- **AI confidence:** medium   
- **Overlap with answer key:** 22%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 3`, model said `Layer 3/4`  ← differs

**Symptom**  
Guest Wi-Fi clients can reach the internal file server (192.168.30.20), which should never be accessible from the guest network.

**Model's root cause**  
Guest VLAN traffic is not being filtered because no ACL is applied to the guest subinterface, allowing unrestricted routing to VLAN 30.

**Expected fault (answer key)**  
Likely guest isolation failure -- a security issue. No ACL is applied to the guest VLAN's router subinterface (Gi0/0/1.90), so guest traffic is fully routed to the internal server VLAN with no restriction. Inspect VLAN mapping and ACL rules.

**Evidence the model cited**  
> The interface configuration for gi0/0/1.90 shows '(no ip access-group configured)', meaning the intended isolation ACL is absent.

**Show output it was given**

```
WLC# show wlan 2
WLAN Identifier.................................. 2
Profile Name...................................... Guest
Interface......................................... VLAN90
R1# show run interface gi0/0/1.90
interface GigabitEthernet0/0/1.90
 ip address 192.168.90.1 255.255.255.0
 (no ip access-group configured)
```

---

## C30 — Wireless / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 40%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 2`, model said `Layer 2`

**Symptom**  
Laptop cannot associate to the 'NetSage-Corp' SSID; it prompts for a password repeatedly and fails authentication every time despite the correct passphrase being entered.

**Model's root cause**  
The pre‑shared key configured on the AP ('CorpWifi2023') does not match the passphrase entered by the client ('CorpWiFi2023'), causing WPA2‑PSK authentication to fail.

**Expected fault (answer key)**  
Passphrase mismatch -- the AP's configured PSK ('CorpWifi2023') differs in case from what the client is using ('CorpWiFi2023'); WPA2-PSK passphrases are case-sensitive.

**Evidence the model cited**  
> AP config shows 'security wpa2 psk set-key ascii 0 CorpWifi2023' while the client is using passphrase 'CorpWiFi2023' (difference in the letter 'f' vs 'F').

**Show output it was given**

```
AP1# show running-config | section wlan
wlan NetSage-Corp
 security wpa2 psk set-key ascii 0 CorpWifi2023
(Client is configured with passphrase: CorpWiFi2023)
```

---

## C31 — Wireless / Medium

- **AI confidence:** high   
- **Overlap with answer key:** 57%
- **Evidence:** ASSERTED_ABSENT — claims something is missing -- check that it really is
- **OSI:** expected `Layer 2/3`, model said `Layer 2`  ← differs

**Symptom**  
Wireless clients associate to the 'NetSage-Staff' SSID successfully and get an IP address, but the address is from the guest subnet instead of the staff subnet.

**Model's root cause**  
The Staff WLAN is incorrectly mapped to VLAN90, so clients receive an address from the guest subnet instead of the intended staff subnet.

**Expected fault (answer key)**  
The 'NetSage-Staff' WLAN profile is mapped to the wrong interface (VLAN90, the guest VLAN) instead of VLAN20, so staff clients are dropped into the guest subnet.

**Evidence the model cited**  
> WLAN summary shows 'NetSage-Staff' SSID (WLAN ID 1) is assigned to 'VLAN90' instead of VLAN20.

**Show output it was given**

```
WLC# show wlan summary
WLAN ID  Profile Name     SSID              Interface
1        Staff            NetSage-Staff     VLAN90
2        Guest            Guest             VLAN90
```

---

## C32 — Wireless / Low

- **AI confidence:** high   
- **Overlap with answer key:** 50%
- **Evidence:** LITERAL — every identifier quoted from the show output
- **OSI:** expected `Layer 1/2`, model said `Layer 1/2`

**Symptom**  
Wireless clients near the far end of the building report frequent disconnects and very slow speeds, while clients near the AP have no issues; wired clients are unaffected.

**Model's root cause**  
Co‑channel interference from two APs using the same channel (6) in overlapping coverage, causing degraded SNR and client disconnects at the edge of the radio cells.

**Expected fault (answer key)**  
Co-channel interference -- AP1 and AP2 are both configured on channel 6 with overlapping coverage, causing contention and degraded performance; not a security issue.

**Evidence the model cited**  
> AP1 and AP2 both report 'Channel: 6 (2437 MHz)' and the note states 'Signal-to-noise ratio degraded in overlapping coverage zone'.

**Show output it was given**

```
AP1# show controllers dot11Radio0 | include Channel
Channel: 6 (2437 MHz)
AP2# show controllers dot11Radio0 | include Channel
Channel: 6 (2437 MHz)
Signal-to-noise ratio degraded in overlapping coverage zone
```

---

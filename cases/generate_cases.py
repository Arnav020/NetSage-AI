"""
Generates cases.csv: the NetSage AI troubleshooting case dataset.

Each case bundles a symptom report, a one-line topology note, real-style
show-command output, the expected (ground-truth) fault, the OSI layer the
fault lives at, a concept tag for filtering/dashboarding, and a severity
rating. Run this script to regenerate cases.csv deterministically.
"""

import csv
import os

CASES = [
    # ---------------- VLAN (4) ----------------
    {
        "case_id": "C01",
        "concept_tag": "VLAN",
        "severity": "High",
        "symptom": "PC1 (VLAN 20, SW1) cannot reach Server1 (VLAN 20, SW2). PC1 can ping its own gateway and other hosts in VLAN 20 on SW1.",
        "topology_note": "SW1---trunk(Gi0/1)---SW2. PC1 on SW1 Fa0/5 (VLAN20). Server1 on SW2 Fa0/10 (VLAN20).",
        "show_output": (
            "SW1# show interfaces trunk\n"
            "Port      Mode    Encapsulation  Status     Native vlan\n"
            "Gi0/1     on      802.1q         trunking   1\n"
            "Port      Vlans allowed on trunk\n"
            "Gi0/1     1,10,30\n"
            "SW2# show interfaces trunk\n"
            "Port      Mode    Encapsulation  Status     Native vlan\n"
            "Gi0/1     on      802.1q         trunking   1\n"
            "Port      Vlans allowed on trunk\n"
            "Gi0/1     1,10,20,30"
        ),
        "expected_fault": "Trunk on SW1 (Gi0/1) has 'switchport trunk allowed vlan' set to 1,10,30 -- VLAN 20 is not permitted across the trunk, so VLAN 20 traffic from SW1 never reaches SW2.",
        "osi_layer": "Layer 2",
    },
    {
        "case_id": "C02",
        "concept_tag": "VLAN",
        "severity": "Medium",
        "symptom": "PC2 plugged into SW1 Fa0/8 gets no link-layer connectivity at all; port LED is amber and interface never comes up in 'connected' state.",
        "topology_note": "SW1 Fa0/8 configured as access port for VLAN 50.",
        "show_output": (
            "SW1# show vlan brief\n"
            "VLAN Name                             Status    Ports\n"
            "1    default                          active    Gi0/1, Gi0/2\n"
            "10   Sales                             active    Fa0/1-4\n"
            "30   Servers                           active    Fa0/9-12\n"
            "SW1# show interfaces Fa0/8 switchport\n"
            "Name: Fa0/8\n"
            "Administrative Mode: static access\n"
            "Access Mode VLAN: 50 (Inactive)"
        ),
        "expected_fault": "VLAN 50 does not exist in the switch's VLAN database (only 1, 10, 30 are defined), so Fa0/8's access VLAN is inactive and the port cannot forward traffic.",
        "osi_layer": "Layer 2",
    },
    {
        "case_id": "C03",
        "concept_tag": "VLAN",
        "severity": "Medium",
        "symptom": "PC3 was moved to the Finance VLAN by IT but is still receiving an IP address and connectivity consistent with the old Sales VLAN.",
        "topology_note": "SW1 Fa0/6 should be reassigned from VLAN 10 (Sales) to VLAN 40 (Finance).",
        "show_output": (
            "SW1# show running-config interface fa0/6\n"
            "interface FastEthernet0/6\n"
            " switchport mode access\n"
            " switchport access vlan 10\n"
            " no shutdown"
        ),
        "expected_fault": "Fa0/6 access VLAN was never changed from 10 to 40; the port config still assigns PC3 to the old Sales VLAN.",
        "osi_layer": "Layer 2",
    },
    {
        "case_id": "C04",
        "concept_tag": "VLAN",
        "severity": "Low",
        "symptom": "Intermittent connectivity and CDP native VLAN mismatch warnings logged between SW1 and SW2; some untagged traffic seems to land in the wrong VLAN.",
        "topology_note": "SW1---trunk(Gi0/2)---SW2, both carrying VLANs 1,10,20.",
        "show_output": (
            "SW1# show interfaces gi0/2 trunk\n"
            "Port      Mode    Encapsulation  Status     Native vlan\n"
            "Gi0/2     on      802.1q         trunking   1\n"
            "SW2# show interfaces gi0/2 trunk\n"
            "Port      Mode    Encapsulation  Status     Native vlan\n"
            "Gi0/2     on      802.1q         trunking   99\n"
            "%CDP-4-NATIVE_VLAN_MISMATCH: Native VLAN mismatch discovered on GigabitEthernet0/2"
        ),
        "expected_fault": "Native VLAN mismatch on the trunk (SW1 = VLAN 1, SW2 = VLAN 99) causes untagged frames to be misdelivered between VLANs.",
        "osi_layer": "Layer 2",
    },

    # ---------------- Gateway (4) ----------------
    {
        "case_id": "C05",
        "concept_tag": "Gateway",
        "severity": "High",
        "symptom": "PC4 (192.168.30.10/24) can ping other hosts on its own subnet but cannot reach anything outside VLAN 30, including the router.",
        "topology_note": "R1 Gi0/0/1.30 is configured as 192.168.30.1/24 for VLAN 30.",
        "show_output": (
            "PC4> ipconfig\n"
            "IP Address.....: 192.168.30.10\n"
            "Subnet Mask.....: 255.255.255.0\n"
            "Default Gateway.: 192.168.30.100\n"
            "PC4> ping 192.168.30.1\n"
            "Request timed out. (4/4)"
        ),
        "expected_fault": "PC4's default gateway (192.168.30.100) does not match the router subinterface IP (192.168.30.1); the gateway field is misconfigured.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C06",
        "concept_tag": "Gateway",
        "severity": "Medium",
        "symptom": "PC5 can communicate with every device on its local subnet but 'ping 8.8.8.8' and any off-subnet destination fail with 'Destination host unreachable' generated locally.",
        "topology_note": "PC5 statically addressed on VLAN 10.",
        "show_output": (
            "PC5> ipconfig\n"
            "IP Address.....: 192.168.10.55\n"
            "Subnet Mask.....: 255.255.255.0\n"
            "Default Gateway.: 0.0.0.0"
        ),
        "expected_fault": "No default gateway is configured on PC5, so the PC has no route off its local subnet.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C07",
        "concept_tag": "Gateway",
        "severity": "High",
        "symptom": "All hosts in VLAN 40 lost connectivity to everything, including their own gateway, at the same time.",
        "topology_note": "R1 Gi0/0/1.40 is the gateway for VLAN 40.",
        "show_output": (
            "R1# show ip interface brief\n"
            "Interface              IP-Address      OK? Method Status                Protocol\n"
            "GigabitEthernet0/0/1.10 192.168.10.1   YES manual up                    up\n"
            "GigabitEthernet0/0/1.40 192.168.40.1   YES manual administratively down down"
        ),
        "expected_fault": "The router subinterface for VLAN 40 (Gi0/0/1.40) is administratively down, taking the entire VLAN's gateway offline.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C08",
        "concept_tag": "Gateway",
        "severity": "Medium",
        "symptom": "PC6 has intermittent connectivity to the gateway -- pings alternate between success and 'Reply from 192.168.20.1: Destination host unreachable', and MAC table for the gateway IP keeps flapping.",
        "topology_note": "VLAN 20 gateway should only be R1 Gi0/0/1.20.",
        "show_output": (
            "R1# show ip interface brief | include 20\n"
            "GigabitEthernet0/0/1.20 192.168.20.1   YES manual up   up\n"
            "SW1# show ip arp | include 192.168.20.1\n"
            "Internet  192.168.20.1   -   0050.0000.AAAA  ARPA  Vlan20\n"
            "Internet  192.168.20.1   -   0050.0000.BBBB  ARPA  Vlan20"
        ),
        "expected_fault": "Duplicate IP address 192.168.20.1 -- a second device (likely a misconfigured PC or rogue router) is also using the gateway address, causing ARP flapping.",
        "osi_layer": "Layer 3",
    },

    # ---------------- DHCP (4) ----------------
    {
        "case_id": "C09",
        "concept_tag": "DHCP",
        "severity": "Medium",
        "symptom": "New PCs added to VLAN 10 get 'Automatic Private IP Addressing failed' / APIPA 169.254.x.x address instead of a DHCP lease, while existing PCs still work.",
        "topology_note": "R1 is the DHCP server for VLAN 10 (192.168.10.0/24).",
        "show_output": (
            "R1# show ip dhcp pool SALES\n"
            "Pool SALES :\n"
            " Network         : 192.168.10.0    mask 255.255.255.0\n"
            " Leased addresses : 254\n"
            " Excluded addresses : 192.168.10.1 - 192.168.10.1"
        ),
        "expected_fault": "The DHCP pool for VLAN 10 has 254 leases active out of a possible 254 usable addresses -- the pool is exhausted, so new clients cannot obtain a lease.",
        "osi_layer": "Layer 7",
    },
    {
        "case_id": "C10",
        "concept_tag": "DHCP",
        "severity": "Medium",
        "symptom": "PCs in VLAN 30 receive an IP address via DHCP, but the assigned default gateway is unreachable and doesn't match the router's actual interface address.",
        "topology_note": "Router Gi0/0/1.30 is 192.168.30.1/24.",
        "show_output": (
            "R1# show run | section ip dhcp pool SERVERS\n"
            "ip dhcp pool SERVERS\n"
            " network 192.168.30.0 255.255.255.0\n"
            " default-router 192.168.30.254\n"
            " dns-server 8.8.8.8"
        ),
        "expected_fault": "The DHCP pool's default-router option (192.168.30.254) does not match the router's real interface IP (192.168.30.1), so clients get a gateway that doesn't exist.",
        "osi_layer": "Layer 7",
    },
    {
        "case_id": "C11",
        "concept_tag": "DHCP",
        "severity": "High",
        "symptom": "PCs in VLAN 40, a remote subnet reached only through R1, never receive a DHCP-assigned address at all; DHCP works fine for VLANs directly attached to the DHCP server's own subnet.",
        "topology_note": "DHCP server is a dedicated host at 192.168.99.10; VLAN 40 clients sit behind router R1.",
        "show_output": (
            "R1# show run interface gi0/0/1.40\n"
            "interface GigabitEthernet0/0/1.40\n"
            " encapsulation dot1Q 40\n"
            " ip address 192.168.40.1 255.255.255.0"
        ),
        "expected_fault": "No 'ip helper-address 192.168.99.10' is configured on Gi0/0/1.40, so DHCP broadcast requests from VLAN 40 are never relayed to the remote DHCP server.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C12",
        "concept_tag": "DHCP",
        "severity": "Medium",
        "symptom": "PC7 in VLAN 50 receives an IP address from DHCP, but it is on a completely different subnet than the router's VLAN 50 interface, so the PC cannot reach its gateway.",
        "topology_note": "R1 Gi0/0/1.50 is 192.168.50.1/24.",
        "show_output": (
            "R1# show run | section ip dhcp pool GUEST\n"
            "ip dhcp pool GUEST\n"
            " network 192.168.5.0 255.255.255.0\n"
            " default-router 192.168.50.1"
        ),
        "expected_fault": "The DHCP pool network statement (192.168.5.0/24) does not match the actual VLAN 50 subnet (192.168.50.0/24), so leased addresses are unusable on that segment.",
        "osi_layer": "Layer 3",
    },

    # ---------------- DNS (4) ----------------
    {
        "case_id": "C13",
        "concept_tag": "DNS",
        "severity": "Low",
        "symptom": "PC8 can successfully 'ping 192.168.30.20' (Server1) but 'ping server1.netsage.local' fails with 'Ping request could not find host'.",
        "topology_note": "Internal DNS server at 192.168.30.5 serves the netsage.local zone.",
        "show_output": (
            "PC8> ipconfig /all\n"
            "IP Address.....: 192.168.10.40\n"
            "Default Gateway.: 192.168.10.1\n"
            "DNS Servers.....: 0.0.0.0"
        ),
        "expected_fault": "PC8 has no DNS server configured (0.0.0.0), so it cannot resolve any hostnames even though IP connectivity works.",
        "osi_layer": "Layer 7",
    },
    {
        "case_id": "C14",
        "concept_tag": "DNS",
        "severity": "Medium",
        "symptom": "Every PC behind R1 can ping the DNS server directly but name resolution fails for all of them, and R1's own 'ping server1.netsage.local' also fails.",
        "topology_note": "R1 is configured to do DNS lookups for CLI convenience and clients point at R1's relay.",
        "show_output": (
            "R1# show run | include name-server|domain lookup\n"
            "ip domain lookup\n"
            "ip name-server 192.168.30.50"
        ),
        "expected_fault": "The configured name-server address (192.168.30.50) is not the real DNS server (192.168.30.5) -- a typo/wrong IP means lookups are sent nowhere useful.",
        "osi_layer": "Layer 7",
    },
    {
        "case_id": "C15",
        "concept_tag": "DNS",
        "severity": "Low",
        "symptom": "'ping server1.netsage.local' works, but 'ping printer1.netsage.local' fails with unknown host, even though the printer itself is reachable by IP.",
        "topology_note": "Internal DNS server 192.168.30.5 hosts the netsage.local zone with A records for lab devices.",
        "show_output": (
            "DNS1# show host-records netsage.local\n"
            "server1     A   192.168.30.20\n"
            "switch1     A   192.168.30.2"
        ),
        "expected_fault": "No A record exists for printer1 in the netsage.local zone; the missing DNS entry causes resolution failure for that host specifically.",
        "osi_layer": "Layer 7",
    },
    {
        "case_id": "C16",
        "concept_tag": "DNS",
        "severity": "Medium",
        "symptom": "PC9 can resolve internet names like google.com but cannot resolve internal names such as server1.netsage.local.",
        "topology_note": "Internal DNS server 192.168.30.5 hosts netsage.local; public DNS is 8.8.8.8.",
        "show_output": (
            "PC9> ipconfig /all\n"
            "IP Address.....: 192.168.10.42\n"
            "Default Gateway.: 192.168.10.1\n"
            "DNS Servers.....: 8.8.8.8"
        ),
        "expected_fault": "PC9 is configured only with the public DNS server (8.8.8.8), which has no record of the internal netsage.local zone; it needs the internal DNS server (192.168.30.5).",
        "osi_layer": "Layer 7",
    },

    # ---------------- Routing (4) ----------------
    {
        "case_id": "C17",
        "concept_tag": "Routing",
        "severity": "High",
        "symptom": "PC10 in VLAN 10 (behind R1) cannot reach Server2 in VLAN 60 (behind R2). Traceroute from PC10 dies at R1's own interface.",
        "topology_note": "R1---R2 via a /30 link 10.0.0.0/30; VLAN 60 (192.168.60.0/24) sits behind R2.",
        "show_output": (
            "R1# show ip route\n"
            "C    192.168.10.0/24 is directly connected, GigabitEthernet0/0/1.10\n"
            "C    10.0.0.0/30 is directly connected, Serial0/1/0\n"
            "     192.168.60.0/24 is not in the routing table"
        ),
        "expected_fault": "R1 has no route (static or via a routing protocol) to 192.168.60.0/24, so traffic destined for VLAN 60 is dropped at R1.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C18",
        "concept_tag": "Routing",
        "severity": "Medium",
        "symptom": "Two directly connected routers, R1 and R2, cannot ping each other across their shared link even though both interfaces show 'up/up'.",
        "topology_note": "R1 Se0/1/0 and R2 Se0/1/0 share a point-to-point link intended to be 10.0.0.0/30.",
        "show_output": (
            "R1# show ip interface brief | include Serial\n"
            "Serial0/1/0  10.0.0.1   YES manual up   up\n"
            "R2# show ip interface brief | include Serial\n"
            "Serial0/1/0  10.0.0.5   YES manual up   up"
        ),
        "expected_fault": "R1 (10.0.0.1) and R2 (10.0.0.5) are configured with masks/addressing that put them in different /30 subnets, so they cannot reach each other at Layer 3 despite the link being physically up.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C19",
        "concept_tag": "Routing",
        "severity": "Medium",
        "symptom": "R1 and R2 run OSPF but R1's routing table never learns any routes from R2, despite the link between them being up.",
        "topology_note": "R1 and R2 connected via Se0/1/0, both intended to run OSPF area 0.",
        "show_output": (
            "R1# show ip ospf neighbor\n"
            "(no output)\n"
            "R1# show run | section router ospf\n"
            "router ospf 1\n"
            " network 10.0.0.0 0.0.0.3 area 0\n"
            "R2# show run | section router ospf\n"
            "router ospf 1\n"
            " network 10.0.0.0 0.0.0.3 area 1"
        ),
        "expected_fault": "OSPF area mismatch on the shared link -- R1 advertises the network in area 0 while R2 advertises it in area 1, so the OSPF neighbor adjacency never forms and no routes are exchanged.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C20",
        "concept_tag": "Routing",
        "severity": "High",
        "symptom": "Traffic from VLAN 10 toward the internet-simulated network (0.0.0.0/0) is being silently dropped; traceroute shows packets reaching R1 and then disappearing.",
        "topology_note": "R1 should forward default-routed traffic out Se0/1/0 toward the ISP-simulated router.",
        "show_output": (
            "R1# show ip route static\n"
            "S*   0.0.0.0/0 [1/0] via 10.0.0.10\n"
            "R1# show ip interface brief | include Serial\n"
            "Serial0/1/0  10.0.0.1   YES manual up   up"
        ),
        "expected_fault": "The default route's next-hop (10.0.0.10) is not a valid address on R1's connected /30 (10.0.0.0/30, valid host is 10.0.0.2), so the route resolves to a black hole.",
        "osi_layer": "Layer 3",
    },

    # ---------------- ACL (4) ----------------
    {
        "case_id": "C21",
        "concept_tag": "ACL",
        "severity": "High",
        "symptom": "PC gets an IP but cannot reach the web server in VLAN 30; gateway ping works fine. HTTP and HTTPS both fail; ICMP to the server also fails.",
        "topology_note": "R1 applies an inbound ACL on the VLAN 10 subinterface intended to permit only specific traffic toward VLAN 30.",
        "show_output": (
            "R1# show access-lists 101\n"
            "Extended IP access list 101\n"
            "    10 permit tcp any host 192.168.30.20 eq 22\n"
            "    20 deny ip any any (124 matches)\n"
            "R1# show ip route\n"
            "C    192.168.30.0/24 is directly connected, GigabitEthernet0/0/1.30"
        ),
        "expected_fault": "ACL 101 only permits SSH (tcp/22) to the server and implicitly denies everything else, including ICMP and HTTP/HTTPS -- likely inter-VLAN routing/ACL issue at Layer 3/4 as expected, confirmed by the 124 matches on the deny-all line.",
        "osi_layer": "Layer 3/4",
    },
    {
        "case_id": "C22",
        "concept_tag": "ACL",
        "severity": "Medium",
        "symptom": "Server1 in VLAN 30 can send requests out to PC11 in VLAN 10, but replies never make it back to Server1 -- the session times out.",
        "topology_note": "ACL 102 is intended to filter traffic entering VLAN 30 from VLAN 10.",
        "show_output": (
            "R1# show run interface gi0/0/1.30\n"
            "interface GigabitEthernet0/0/1.30\n"
            " ip address 192.168.30.1 255.255.255.0\n"
            " ip access-group 102 out\n"
            "R1# show access-lists 102\n"
            "Extended IP access list 102\n"
            "    10 permit tcp any host 192.168.30.20 eq 80\n"
            "    20 deny ip any any"
        ),
        "expected_fault": "ACL 102 is applied 'out' on Gi0/0/1.30 instead of 'in', so it filters traffic leaving toward VLAN 30 (including return traffic) rather than traffic entering from VLAN 10 as intended.",
        "osi_layer": "Layer 3/4",
    },
    {
        "case_id": "C23",
        "concept_tag": "ACL",
        "severity": "Medium",
        "symptom": "Host 192.168.10.50 should be explicitly permitted HTTPS to the server, but it is being blocked along with the rest of the subnet.",
        "topology_note": "ACL 103 is meant to deny most of 192.168.10.0/24 except 192.168.10.50.",
        "show_output": (
            "R1# show access-lists 103\n"
            "Extended IP access list 103\n"
            "    10 deny ip 192.168.10.0 0.0.0.255 host 192.168.30.20\n"
            "    20 permit tcp host 192.168.10.50 host 192.168.30.20 eq 443"
        ),
        "expected_fault": "The broad deny statement (line 10) is evaluated before the specific permit for 192.168.10.50 (line 20); since ACL processing stops at first match, the host is denied before the permit is ever reached. The permit and deny need to be reordered.",
        "osi_layer": "Layer 3/4",
    },
    {
        "case_id": "C24",
        "concept_tag": "ACL",
        "severity": "Low",
        "symptom": "Hosts in 192.168.11.0/24 (a newly added subnet in the same building) are unexpectedly being blocked by a rule meant only for 192.168.10.0/24.",
        "topology_note": "ACL 104 filters access to a finance server at 192.168.30.30.",
        "show_output": (
            "R1# show access-lists 104\n"
            "Extended IP access list 104\n"
            "    10 deny ip 192.168.10.0 0.0.1.255 host 192.168.30.30\n"
            "    20 permit ip any any"
        ),
        "expected_fault": "Wildcard mask 0.0.1.255 on line 10 covers both 192.168.10.0/24 and 192.168.11.0/24 (a /23-sized block), unintentionally denying the new subnet too. The wildcard mask should be 0.0.0.255.",
        "osi_layer": "Layer 3/4",
    },

    # ---------------- NAT (4) ----------------
    {
        "case_id": "C25",
        "concept_tag": "NAT",
        "severity": "High",
        "symptom": "All internal PCs can ping each other and their gateway but cannot reach the simulated internet (ISP router) at all.",
        "topology_note": "R1 connects the internal network to an ISP-simulated router via Se0/1/0.",
        "show_output": (
            "R1# show ip nat translations\n"
            "(empty)\n"
            "R1# show run | include ip nat\n"
            "ip nat pool INSIDE-POOL 203.0.113.10 203.0.113.20 netmask 255.255.255.0\n"
            "ip nat inside source list 1 pool INSIDE-POOL overload"
        ),
        "expected_fault": "No interfaces are marked 'ip nat inside' or 'ip nat outside' -- NAT is configured but never applied to any interface, so no translations occur.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C26",
        "concept_tag": "NAT",
        "severity": "Medium",
        "symptom": "PCs in VLAN 10 can reach the internet fine, but PCs in VLAN 20 cannot, even though both are routed through the same R1/NAT setup.",
        "topology_note": "NAT overload is configured on R1 using access-list 1 to define the inside networks.",
        "show_output": (
            "R1# show access-lists 1\n"
            "Standard IP access list 1\n"
            "    10 permit 192.168.10.0 0.0.0.255"
        ),
        "expected_fault": "NAT access-list 1 only permits the VLAN 10 subnet (192.168.10.0/24); VLAN 20 (192.168.20.0/24) is missing from the list, so it is never translated.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C27",
        "concept_tag": "NAT",
        "severity": "Medium",
        "symptom": "External test host cannot reach the internal web server via its public address 203.0.113.5; internal clients can still reach the server fine.",
        "topology_note": "Static NAT is intended to map 203.0.113.5 (outside) to Server1 at 192.168.30.20 (inside).",
        "show_output": (
            "R1# show run | include ip nat inside source static\n"
            "ip nat inside source static 192.168.30.200 203.0.113.5"
        ),
        "expected_fault": "The static NAT entry maps the public address to the wrong inside local address (192.168.30.200 instead of the server's real address, 192.168.30.20).",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C28",
        "concept_tag": "NAT",
        "severity": "Low",
        "symptom": "Internet access works for most PCs most of the time, but during busy periods some PCs suddenly lose the ability to reach external hosts until traffic dies down.",
        "topology_note": "NAT is configured with a fixed pool (not overload/PAT), so each translation consumes one public IP.",
        "show_output": (
            "R1# show ip nat statistics\n"
            "Total active translations: 10 (0 static, 10 dynamic)\n"
            "Pool INSIDE-POOL: netmask 255.255.255.0\n"
            "        start 203.0.113.10 end 203.0.113.19\n"
            "        total addresses 10, allocated 10 (100%), misses 37"
        ),
        "expected_fault": "The NAT pool has only 10 public addresses and one-to-one (non-overload) translation is used; the pool is fully allocated (100%) with 37 misses, so new translation requests fail once the pool is exhausted.",
        "osi_layer": "Layer 3",
    },

    # ---------------- Wireless (4) ----------------
    {
        "case_id": "C29",
        "concept_tag": "Wireless",
        "severity": "High",
        "symptom": "Guest Wi-Fi clients can reach the internal file server (192.168.30.20), which should never be accessible from the guest network.",
        "topology_note": "Guest SSID maps to VLAN 90; internal server sits in VLAN 30. An ACL was supposed to isolate guest traffic.",
        "show_output": (
            "WLC# show wlan 2\n"
            "WLAN Identifier.................................. 2\n"
            "Profile Name...................................... Guest\n"
            "Interface......................................... VLAN90\n"
            "R1# show run interface gi0/0/1.90\n"
            "interface GigabitEthernet0/0/1.90\n"
            " ip address 192.168.90.1 255.255.255.0\n"
            " (no ip access-group configured)"
        ),
        "expected_fault": "Likely guest isolation failure -- a security issue. No ACL is applied to the guest VLAN's router subinterface (Gi0/0/1.90), so guest traffic is fully routed to the internal server VLAN with no restriction. Inspect VLAN mapping and ACL rules.",
        "osi_layer": "Layer 3",
    },
    {
        "case_id": "C30",
        "concept_tag": "Wireless",
        "severity": "Medium",
        "symptom": "Laptop cannot associate to the 'NetSage-Corp' SSID; it prompts for a password repeatedly and fails authentication every time despite the correct passphrase being entered.",
        "topology_note": "AP1 broadcasts 'NetSage-Corp' with WPA2-PSK security.",
        "show_output": (
            "AP1# show running-config | section wlan\n"
            "wlan NetSage-Corp\n"
            " security wpa2 psk set-key ascii 0 CorpWifi2023\n"
            "(Client is configured with passphrase: CorpWiFi2023)"
        ),
        "expected_fault": "Passphrase mismatch -- the AP's configured PSK ('CorpWifi2023') differs in case from what the client is using ('CorpWiFi2023'); WPA2-PSK passphrases are case-sensitive.",
        "osi_layer": "Layer 2",
    },
    {
        "case_id": "C31",
        "concept_tag": "Wireless",
        "severity": "Medium",
        "symptom": "Wireless clients associate to the 'NetSage-Staff' SSID successfully and get an IP address, but the address is from the guest subnet instead of the staff subnet.",
        "topology_note": "'NetSage-Staff' SSID should map to VLAN 20 (staff); 'Guest' SSID maps to VLAN 90.",
        "show_output": (
            "WLC# show wlan summary\n"
            "WLAN ID  Profile Name     SSID              Interface\n"
            "1        Staff            NetSage-Staff     VLAN90\n"
            "2        Guest            Guest             VLAN90"
        ),
        "expected_fault": "The 'NetSage-Staff' WLAN profile is mapped to the wrong interface (VLAN90, the guest VLAN) instead of VLAN20, so staff clients are dropped into the guest subnet.",
        "osi_layer": "Layer 2/3",
    },
    {
        "case_id": "C32",
        "concept_tag": "Wireless",
        "severity": "Low",
        "symptom": "Wireless clients near the far end of the building report frequent disconnects and very slow speeds, while clients near the AP have no issues; wired clients are unaffected.",
        "topology_note": "AP1 and AP2 are both set to channel 6 with overlapping coverage in the same area.",
        "show_output": (
            "AP1# show controllers dot11Radio0 | include Channel\n"
            "Channel: 6 (2437 MHz)\n"
            "AP2# show controllers dot11Radio0 | include Channel\n"
            "Channel: 6 (2437 MHz)\n"
            "Signal-to-noise ratio degraded in overlapping coverage zone"
        ),
        "expected_fault": "Co-channel interference -- AP1 and AP2 are both configured on channel 6 with overlapping coverage, causing contention and degraded performance; not a security issue.",
        "osi_layer": "Layer 1/2",
    },
]


def main():
    out_path = os.path.join(os.path.dirname(__file__), "cases.csv")
    fieldnames = [
        "case_id",
        "concept_tag",
        "severity",
        "symptom",
        "topology_note",
        "show_output",
        "expected_fault",
        "osi_layer",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for case in CASES:
            writer.writerow({k: case[k] for k in fieldnames})
    print(f"Wrote {len(CASES)} cases to {out_path}")


if __name__ == "__main__":
    main()

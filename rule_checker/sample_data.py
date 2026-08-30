"""
Curated LabState fixtures, one per rule-checker category (plus one clean
lab with no issues, to prove the checker doesn't false-positive). These
mirror the scenarios in cases/cases.csv (case IDs noted in each label) so
the checker's output can be cross-referenced against the case dataset's
expected_fault column.
"""

from lab_state import LabState, Interface, Route, Host

# Maps to case C08: duplicate gateway IP conflict in VLAN 20.
DUPLICATE_IP = LabState(
    label="duplicate_ip (ref: C08)",
    vlans_defined=[1, 10, 20, 30],
    interfaces=[
        Interface(device="R1", name="Gi0/0/1.20", ip="192.168.20.1", mask="255.255.255.0"),
        Interface(device="RogueDevice", name="eth0", ip="192.168.20.1", mask="255.255.255.0"),
    ],
    hosts=[
        Host(name="PC6", ip="192.168.20.50", mask="255.255.255.0", gateway="192.168.20.1"),
    ],
)

# Maps to case C18: R1/R2 serial link addressed into two different /30s.
MASK_MISMATCH = LabState(
    label="mask_mismatch (ref: C18)",
    vlans_defined=[1],
    interfaces=[
        Interface(device="R1", name="Se0/1/0", ip="10.0.0.1", mask="255.255.255.252", status="up", protocol="up"),
        Interface(device="R2", name="Se0/1/0", ip="10.0.0.5", mask="255.255.255.252", status="up", protocol="up"),
    ],
)

# Maps to case C05: PC's gateway field doesn't match the router interface.
GATEWAY_MISMATCH = LabState(
    label="gateway_mismatch (ref: C05)",
    vlans_defined=[1, 30],
    interfaces=[
        Interface(device="R1", name="Gi0/0/1.30", ip="192.168.30.1", mask="255.255.255.0"),
    ],
    hosts=[
        Host(name="PC4", ip="192.168.30.10", mask="255.255.255.0", gateway="192.168.30.100"),
    ],
)

# Maps to case C07: VLAN 40 gateway subinterface administratively down.
INTERFACE_DOWN = LabState(
    label="interface_down (ref: C07)",
    vlans_defined=[1, 10, 40],
    interfaces=[
        Interface(device="R1", name="Gi0/0/1.10", ip="192.168.10.1", mask="255.255.255.0", status="up", protocol="up"),
        Interface(device="R1", name="Gi0/0/1.40", ip="192.168.40.1", mask="255.255.255.0",
                  status="administratively down", protocol="down"),
    ],
)

# Maps to case C02: switchport assigned to a VLAN that was never created.
MISSING_VLAN = LabState(
    label="missing_vlan (ref: C02)",
    vlans_defined=[1, 10, 30],
    interfaces=[
        Interface(device="SW1", name="Fa0/8", vlan=50, status="up", protocol="down"),
    ],
)

# Maps to case C17: R1 has no route to VLAN 60 behind R2.
MISSING_ROUTE = LabState(
    label="missing_route (ref: C17)",
    vlans_defined=[1, 10],
    interfaces=[
        Interface(device="R1", name="Gi0/0/1.10", ip="192.168.10.1", mask="255.255.255.0", status="up", protocol="up"),
        Interface(device="R1", name="Se0/1/0", ip="10.0.0.1", mask="255.255.255.252", status="up", protocol="up"),
    ],
    routes=[
        Route(device="R1", network="192.168.10.0", mask="255.255.255.0", exit_interface="Gi0/0/1.10"),
        Route(device="R1", network="10.0.0.0", mask="255.255.255.252", exit_interface="Se0/1/0"),
    ],
    required_reachable=[("R1", "192.168.60.0/24")],
)

# Maps to case C20: R1's default route points at 10.0.0.10, but the serial link
# is 10.0.0.1/30 -- the only other usable host is 10.0.0.2. The route is
# accepted, the interface is up, and traffic is silently discarded.
NEXT_HOP_BLACK_HOLE = LabState(
    label="invalid_next_hop (ref: C20, before fix)",
    vlans_defined=[1, 10],
    interfaces=[
        Interface(device="R1", name="Gi0/0/1.10", ip="192.168.10.1", mask="255.255.255.0", status="up", protocol="up"),
        Interface(device="R1", name="Se0/1/0", ip="10.0.0.1", mask="255.255.255.252", status="up", protocol="up"),
    ],
    routes=[
        Route(device="R1", network="192.168.10.0", mask="255.255.255.0", exit_interface="Gi0/0/1.10"),
        Route(device="R1", network="10.0.0.0", mask="255.255.255.252", exit_interface="Se0/1/0"),
        Route(device="R1", network="0.0.0.0", mask="0.0.0.0", next_hop="10.0.0.10"),
    ],
)

# The same lab after the reviewer's fix: next hop corrected to 10.0.0.2, the
# valid host on R1's own /30. The checker should now find nothing.
NEXT_HOP_FIXED = LabState(
    label="invalid_next_hop (ref: C20, after fix)",
    vlans_defined=[1, 10],
    interfaces=[
        Interface(device="R1", name="Gi0/0/1.10", ip="192.168.10.1", mask="255.255.255.0", status="up", protocol="up"),
        Interface(device="R1", name="Se0/1/0", ip="10.0.0.1", mask="255.255.255.252", status="up", protocol="up"),
    ],
    routes=[
        Route(device="R1", network="192.168.10.0", mask="255.255.255.0", exit_interface="Gi0/0/1.10"),
        Route(device="R1", network="10.0.0.0", mask="255.255.255.252", exit_interface="Se0/1/0"),
        Route(device="R1", network="0.0.0.0", mask="0.0.0.0", next_hop="10.0.0.2"),
    ],
)

# A fully healthy lab -- the checker should return zero findings.
CLEAN_LAB = LabState(
    label="clean_lab (no injected faults)",
    vlans_defined=[1, 10, 30],
    interfaces=[
        Interface(device="R1", name="Gi0/0/1.10", ip="192.168.10.1", mask="255.255.255.0", status="up", protocol="up"),
        Interface(device="R1", name="Gi0/0/1.30", ip="192.168.30.1", mask="255.255.255.0", status="up", protocol="up"),
        Interface(device="SW1", name="Fa0/6", vlan=10, status="up", protocol="up"),
    ],
    routes=[
        Route(device="R1", network="192.168.10.0", mask="255.255.255.0", exit_interface="Gi0/0/1.10"),
        Route(device="R1", network="192.168.30.0", mask="255.255.255.0", exit_interface="Gi0/0/1.30"),
    ],
    hosts=[
        Host(name="PC-Clean", ip="192.168.10.20", mask="255.255.255.0", gateway="192.168.10.1"),
    ],
    required_reachable=[("R1", "192.168.30.0/24")],
)

ALL_SAMPLES = [
    DUPLICATE_IP,
    MASK_MISMATCH,
    GATEWAY_MISMATCH,
    INTERFACE_DOWN,
    MISSING_VLAN,
    MISSING_ROUTE,
    NEXT_HOP_BLACK_HOLE,
    NEXT_HOP_FIXED,
    CLEAN_LAB,
]

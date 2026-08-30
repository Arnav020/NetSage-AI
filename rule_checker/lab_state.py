"""
Structured representation of a lab "snapshot": the parsed, decoded state of
a small Cisco-style lab (devices, interfaces, VLANs, routes, PCs). The rule
checker operates on this structure rather than raw CLI text, so the checks
stay simple and deterministic. `parse_show.py` builds this structure from
real show-command output where possible.
"""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Interface:
    device: str
    name: str
    ip: Optional[str] = None
    mask: Optional[str] = None
    status: str = "up"          # up | down | administratively down
    protocol: str = "up"        # up | down
    vlan: Optional[int] = None  # access VLAN, if this is a switchport


@dataclass
class Route:
    device: str
    network: str
    mask: str
    next_hop: Optional[str] = None
    exit_interface: Optional[str] = None


@dataclass
class Host:
    name: str
    ip: str
    mask: str
    gateway: str


@dataclass
class LabState:
    label: str
    vlans_defined: List[int] = field(default_factory=list)   # VLAN IDs that exist in the VLAN database
    interfaces: List[Interface] = field(default_factory=list)
    routes: List[Route] = field(default_factory=list)
    hosts: List[Host] = field(default_factory=list)
    # networks a host/interface is expected to be able to reach, used by the
    # missing-route check, e.g. [("R1", "192.168.60.0/24")]
    required_reachable: List[tuple] = field(default_factory=list)

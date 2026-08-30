"""
Deterministic rule-based checks for common Cisco lab config mistakes.

Each check takes a LabState and returns a list of Finding objects. These
run BEFORE and/or AFTER the AI diagnosis step (see ai_diagnosis/diagnose.py)
to give the AI a ground-truth signal it can cite as evidence, and to give
the human reviewer an independent, non-AI cross-check.
"""

from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, AddressValueError
from typing import List

from lab_state import LabState


@dataclass
class Finding:
    check: str
    severity: str  # High | Medium | Low
    device: str
    message: str


def _mask_to_prefixlen(mask: str) -> int:
    return IPv4Network(f"0.0.0.0/{mask}").prefixlen


def check_duplicate_ip(state: LabState) -> List[Finding]:
    findings = []
    seen = {}
    entries = [(i.device, i.name, i.ip) for i in state.interfaces if i.ip]
    entries += [(h.name, "host", h.ip) for h in state.hosts if h.ip]
    for owner, iface, ip in entries:
        if ip in seen:
            prev_owner, prev_iface = seen[ip]
            findings.append(Finding(
                check="duplicate_ip",
                severity="High",
                device=f"{prev_owner}/{owner}",
                message=(
                    f"IP address {ip} is assigned to both "
                    f"{prev_owner} ({prev_iface}) and {owner} ({iface})."
                ),
            ))
        else:
            seen[ip] = (owner, iface)
    return findings


def check_mask_mismatch(state: LabState) -> List[Finding]:
    """Flags directly-linked interfaces (same device pair, both with IPs)
    whose subnets don't actually overlap -- a classic 'both show up/up but
    can't ping' cause."""
    findings = []
    ifaces = [i for i in state.interfaces if i.ip and i.mask]
    for a in range(len(ifaces)):
        for b in range(a + 1, len(ifaces)):
            i1, i2 = ifaces[a], ifaces[b]
            if i1.device == i2.device:
                continue
            try:
                net1 = IPv4Network(f"{i1.ip}/{i1.mask}", strict=False)
                net2 = IPv4Network(f"{i2.ip}/{i2.mask}", strict=False)
            except (AddressValueError, ValueError):
                continue
            # Only compare interfaces that look like they're meant to be
            # on the same point-to-point/shared link: same /30 or /24-ish
            # numbering intent isn't known ahead of time, so we compare any
            # pair whose masks match but whose network addresses differ,
            # which is the actual symptom of a mask/addressing mistake.
            if i1.mask == i2.mask and net1 != net2:
                # Only flag when the two addresses are "close" (same /16),
                # to avoid flagging unrelated interfaces across the lab.
                if int(IPv4Address(i1.ip)) >> 16 == int(IPv4Address(i2.ip)) >> 16:
                    findings.append(Finding(
                        check="mask_mismatch",
                        severity="Medium",
                        device=f"{i1.device}/{i2.device}",
                        message=(
                            f"{i1.device} {i1.name} ({i1.ip}/{i1.mask}) and "
                            f"{i2.device} {i2.name} ({i2.ip}/{i2.mask}) appear to "
                            f"share a link but are on different subnets "
                            f"({net1} vs {net2})."
                        ),
                    ))
    return findings


def check_gateway_mismatch(state: LabState) -> List[Finding]:
    findings = []
    router_ips = {i.ip for i in state.interfaces if i.ip}
    for host in state.hosts:
        if not host.gateway or host.gateway in ("0.0.0.0",):
            findings.append(Finding(
                check="gateway_mismatch",
                severity="High",
                device=host.name,
                message=f"{host.name} has no default gateway configured ({host.gateway or 'unset'}).",
            ))
            continue
        try:
            host_net = IPv4Network(f"{host.ip}/{host.mask}", strict=False)
            gw_in_subnet = IPv4Address(host.gateway) in host_net
        except (AddressValueError, ValueError):
            gw_in_subnet = False
        if not gw_in_subnet:
            findings.append(Finding(
                check="gateway_mismatch",
                severity="High",
                device=host.name,
                message=(
                    f"{host.name}'s gateway {host.gateway} is not within its own "
                    f"subnet {host_net}."
                ),
            ))
        elif host.gateway not in router_ips:
            findings.append(Finding(
                check="gateway_mismatch",
                severity="High",
                device=host.name,
                message=(
                    f"{host.name}'s gateway {host.gateway} is in-subnet but does not "
                    f"match any configured router interface IP."
                ),
            ))
    return findings


def check_interface_down(state: LabState) -> List[Finding]:
    findings = []
    for i in state.interfaces:
        if i.status != "up" or i.protocol != "up":
            findings.append(Finding(
                check="interface_down",
                severity="High",
                device=i.device,
                message=f"{i.device} {i.name} is {i.status}/{i.protocol}.",
            ))
    return findings


def check_missing_vlan(state: LabState) -> List[Finding]:
    findings = []
    for i in state.interfaces:
        if i.vlan is not None and i.vlan not in state.vlans_defined:
            findings.append(Finding(
                check="missing_vlan",
                severity="Medium",
                device=i.device,
                message=(
                    f"{i.device} {i.name} is assigned to VLAN {i.vlan}, which is "
                    f"not present in the VLAN database {state.vlans_defined}."
                ),
            ))
    return findings


def check_missing_route(state: LabState) -> List[Finding]:
    findings = []
    for device, target_cidr in state.required_reachable:
        target = IPv4Network(target_cidr)
        device_routes = [
            IPv4Network(f"{r.network}/{r.mask}", strict=False)
            for r in state.routes
            if r.device == device
        ]
        covered = any(
            target.subnet_of(net) or target == net for net in device_routes
        )
        if not covered:
            findings.append(Finding(
                check="missing_route",
                severity="High",
                device=device,
                message=f"{device} has no route covering {target}; traffic to it will be dropped.",
            ))
    return findings


def check_invalid_next_hop(state: LabState) -> List[Finding]:
    """A static route whose next hop is not reachable over any connected subnet.

    The router accepts the configuration, the interface stays up, and the route
    appears in `show ip route` -- but nothing can resolve the next hop, so
    traffic is silently discarded. This is case C20: a default route via
    10.0.0.10 on a router whose serial link is 10.0.0.1/30, where the only
    other usable host is 10.0.0.2.
    """
    findings = []
    for route in state.routes:
        if not route.next_hop:
            continue
        try:
            hop = IPv4Address(route.next_hop)
        except ValueError:
            continue

        connected = [
            IPv4Network(f"{i.ip}/{i.mask}", strict=False)
            for i in state.interfaces
            if i.device == route.device and i.ip and i.mask
        ]
        if not connected:
            continue
        if any(hop in net for net in connected):
            continue

        subnets = ", ".join(str(n) for n in connected)
        findings.append(Finding(
            check="invalid_next_hop",
            severity="High",
            device=route.device,
            message=(
                f"{route.device} route to {route.network}/{route.mask} uses next hop "
                f"{route.next_hop}, which is not on any connected subnet ({subnets}); "
                f"the route resolves to a black hole."
            ),
        ))
    return findings


ALL_CHECKS = [
    check_duplicate_ip,
    check_mask_mismatch,
    check_gateway_mismatch,
    check_interface_down,
    check_missing_vlan,
    check_missing_route,
    check_invalid_next_hop,
]


def run_all_checks(state: LabState) -> List[Finding]:
    findings: List[Finding] = []
    for check in ALL_CHECKS:
        findings.extend(check(state))
    return findings

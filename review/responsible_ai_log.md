# Responsible AI Log

_Generated from `review/review_log.csv` on 2026-08-30._

NetSage AI is a decision-support tool, not an autonomous fixer. Every
diagnosis it produces is reviewed by a human before any change is applied to
a device. This log records the cases where that review changed the outcome.

## Summary

- **Cases reviewed:** 32
- **Accepted as-is:** 27
- **Edited:** 4
- **Rejected:** 1
- **Corrected by a human (5 total — the brief requires at least 5):** C01, C14, C20, C26, C28
- **Reviewer(s):** Aryan Bansal

Decision meanings: **Accepted** — the root cause matched the expected fault and
the cited evidence supported it. **Edited** — partially right, or right for the
wrong reason; the reviewer rewrote the root cause. **Rejected** — not supported
by the evidence shown; discarded and re-diagnosed.

---

## Corrected cases

### C01 — VLAN (High severity) — **Edited**

**Symptom.** PC1 (VLAN 20, SW1) cannot reach Server1 (VLAN 20, SW2). PC1 can ping its own gateway and other hosts in VLAN 20 on SW1.

**What the AI said** (confidence: _high_):

> VLAN 20 is not permitted on the trunk between SW1 and SW2, so traffic for that VLAN is dropped at Layer 2.

**Evidence it cited:**

> SW1 trunk shows 'Vlans allowed on trunk ... 1,10,30' while SW2 trunk shows '1,10,20,30'. VLAN 20 is missing on SW1.

**Reviewer's corrected root cause:**

> The inbound ACL 101 on the VLAN 10 interface permits only SSH (TCP/22) to the server and then denies other traffic, including HTTP/HTTPS and ICMP, so the intended non-SSH traffic is blocked.

**Why the AI was wrong.**

The AI attributed the issue to no ACL being applied to the guest VLAN/subinterface and unrestricted routing to VLAN 30. That is a different fault from the evidence; the actual problem is ACL 101 on VLAN 10 restricting traffic to SSH.

_Reviewed by Aryan Bansal._

---

### C14 — DNS (Medium severity) — **Edited**

**Symptom.** Every PC behind R1 can ping the DNS server directly but name resolution fails for all of them, and R1's own 'ping server1.netsage.local' also fails.

**What the AI said** (confidence: _low_):

> The router can reach the DNS server at layer‑3 (ping works) but DNS queries are not getting a response, most likely because UDP/TCP port 53 traffic is being blocked (e.g., by an ACL on the interface toward the DNS server) or the DNS server is not listening on the address the router is using.

**Evidence it cited:**

> R1 can ping the DNS server (implied by 'Every PC behind R1 can ping the DNS server directly') yet 'ping server1.netsage.local' fails, indicating name resolution queries are not succeeding despite layer‑3 connectivity.

**Reviewer's corrected root cause:**

> The PC is configured with the wrong DNS server address: 192.168.30.50 instead of the actual DNS server 192.168.30.5, so DNS queries are sent to the wrong host despite Layer-3 connectivity.

**Why the AI was wrong.**

AI correctly identified a DNS-specific failure, but speculated about port 53 filtering or the DNS service being down. The actual fault is the misconfigured DNS server IP.

_Reviewed by Aryan Bansal._

---

### C20 — Routing (High severity) — **Edited**

**Symptom.** Traffic from VLAN 10 toward the internet-simulated network (0.0.0.0/0) is being silently dropped; traceroute shows packets reaching R1 and then disappearing.

**What the AI said** (confidence: _medium_):

> The default route is present, but traffic from internal VLANs likely never gets NATed before exiting the serial interface, so the ISP-simulated router drops the packets with no reply, causing the silent drop.

**Evidence it cited:**

> Static default route exists: 'S*   0.0.0.0/0 [1/0] via 10.0.0.10', and the serial interface is up, yet traceroute stops at R1 with no further hops.

**Reviewer's corrected root cause:**

> R1 has a default route using next-hop 10.0.0.10, which is not a valid reachable next hop on R1's connected 10.0.0.0/30 network, so the route resolves to a black hole.

**Why the AI was wrong.**

AI attributed the failure to the ISP-simulated router dropping traffic because of NAT. The actual fault occurs on R1: its configured next hop is invalid.

_Reviewed by Aryan Bansal._

---

### C26 — NAT (Medium severity) — **Rejected**

**Symptom.** PCs in VLAN 10 can reach the internet fine, but PCs in VLAN 20 cannot, even though both are routed through the same R1/NAT setup.

**What the AI said** (confidence: _medium_):

> NAT overload ACL 1 only includes the 192.168.10.0/24 network, so traffic from VLAN 20 is not matched for NAT and therefore cannot reach the internet.

**Evidence it cited:**

> show access-lists 1 displays only '10 permit 192.168.10.0 0.0.0.255' and no entry for 192.168.20.0/24.

**Automated evidence check:** FAILED — cited `192.168.20.0/24`, which does not
appear in the symptom, topology note, or show output the model was given.

**Reviewer's corrected root cause:**

> The NAT configuration uses a 10-address public NAT pool in one-to-one/non-overload mode. The pool is fully allocated, so additional translation requests fail.

**Why the AI was wrong.**

AI invented a 192.168.10.0/24 NAT-match subnet that was not provided by the evidence. The actual issue is exhaustion of the 10-address NAT pool, not a missing VLAN 20 NAT match.

_Reviewed by Aryan Bansal._

---

### C28 — NAT (Low severity) — **Edited**

**Symptom.** Internet access works for most PCs most of the time, but during busy periods some PCs suddenly lose the ability to reach external hosts until traffic dies down.

**What the AI said** (confidence: _high_):

> The NAT pool is fully allocated (10/10 addresses) and additional outbound connections are being dropped, causing intermittent loss of Internet access during high traffic periods.

**Evidence it cited:**

> show ip nat statistics reports 'total addresses 10, allocated 10 (100%)' and 'misses 37', indicating the pool is exhausted and translation attempts are missing.

**Reviewer's corrected root cause:**

> The NAT pool contains only 10 public addresses and is configured for one-to-one, non-overload translation. The pool is fully allocated, so new outbound translation attempts fail.

**Why the AI was wrong.**

AI identified pool exhaustion correctly, but the root cause is incomplete: it should explicitly identify the 10-address one-to-one pool and lack of PAT/overload rather than simply describing connections being dropped.

_Reviewed by Aryan Bansal._

---

## What this shows

The corrections above are not all the same kind of failure, and that
distinction is the point of keeping this log:

- Some diagnoses were **plausible but unsupported** — the reasoning was sound
  in general terms, but the specific evidence did not back it.
- Some were **right in outline and wrong in mechanism** — the correct subsystem
  identified, the actual cause missed.
- At least one cited a value the model was **never given**, which reads as
  authoritative and is the hardest kind for a busy engineer to catch.

This is why the human review step is mandatory rather than advisory. An
unreviewed diagnosis that is confident, well-written, and wrong is more
dangerous than one that is obviously uncertain.

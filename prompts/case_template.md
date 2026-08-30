# Case Template

The helper template that turns one row of `cases/cases.csv` into the **user
message** sent to the model. The system prompt and few-shot examples come from
`diagnose_prompt.md`; this file defines the per-case payload.

`ai_diagnosis/diagnose.py` loads this file, extracts the block below, and
substitutes `{case_id}`, `{symptom}`, `{topology_note}` and `{show_output}`
from the CSV row. Editing the block changes what the model receives — the
format is not duplicated in Python.

## What is deliberately NOT sent

- `expected_fault` — the answer key. Sending it would make the diagnosis
  worthless as a measurement.
- `severity` — a human triage judgement, not evidence.
- `osi_layer` — the model is asked to derive this itself, so it can be scored
  as an exact-match prediction by `ai_diagnosis/score_results.py`.

Only the three evidence fields a real engineer would have at the console are
sent: what was reported, what the topology looks like, and what the device
actually printed.

## Template

```
case_id: {case_id}
symptom: {symptom}
topology_note: {topology_note}
show_output:
{show_output}
```

## Worked substitution (case C05)

```
case_id: C05
symptom: PC4 in VLAN 30 can ping other hosts in VLAN 30 but cannot reach anything outside its own subnet.
topology_note: R1 does inter-VLAN routing on Gi0/0/1 subinterfaces. PC4 is on SW2 Fa0/3 (VLAN 30).
show_output:
PC4> ipconfig
   IP Address......................: 192.168.30.15
   Subnet Mask.....................: 255.255.255.0
   Default Gateway.................: 192.168.30.100

R1# show ip interface brief | include 0/0/1.30
GigabitEthernet0/0/1.30    192.168.30.1    YES manual up    up
```

The model must notice that the gateway the PC is configured with
(`192.168.30.100`) is not the address the router actually holds
(`192.168.30.1`) — a conclusion available entirely from the two outputs above.

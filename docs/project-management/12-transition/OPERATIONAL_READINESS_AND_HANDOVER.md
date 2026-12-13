# Operational Readiness, Service Transition and Handover — IQ-AgEWS

**Document ID:** IQ-PM-016 | **Version:** 0.1 | **Status:** Draft transition framework

## 1. Purpose

Define the evidence needed before IQ-AgEWS moves from development/research and shadow trial into an institutional pilot or authorized operational service.

## 2. Current operational position

Repository documentation describes a daily 06:00 scheduled process using launchd on the current development machine, local logs and backups, and GitHub Pages publishing after successful build when enabled. Email bulletin delivery is disabled by default; CAP outputs are Test and require an activation gate. An operations runbook and restoration drill exist.

The reviewed project records do not evidence a named national operating entity, named duty roster, institutional production hosting, separate recovery environment, off-device backup, formal user support roster or independent security audit.

The phase-F readiness report records two restore-drill failures on the development device at the time of that report: `cap_state.json` absent from the relevant backup and no backup copy yet of the shadow-trial log. These are dated findings. Re-test after later repository changes is required before stating the current status.

## 3. Readiness checklist

| Domain | Required evidence | Current evidence status |
|---|---|---|
| Operating authority | Written designation, remit and authority | Not evidenced |
| Named staffing | Operations lead, duty roster, deputies and contact tree | Not evidenced |
| Hosting | Approved production and recovery environment | Not evidenced |
| Security | Threat review, access model, audit and remediation | Partial; independent audit pending |
| Data agreements | Signed agreements/licences and authorized feeds | Not evidenced for institutional feeds |
| Scientific approval | Hazard-specific method approval and limitations | Partial / pending |
| Warning authority | Signed protocol, activation and cancellation authority | Draft only; not approved |
| Service monitoring | Monitoring, alerting and incident records | Partial; local tools documented |
| Backup and recovery | Off-device backup, RPO/RTO, successful restore | Partial; local backup and dated failure recorded |
| Support | User support channel, incident SLA and escalation | Not evidenced as institutional service |
| Training | Trained operators, field staff and users | Pending |
| Continuity | DR plan, alternate site and crisis procedures | Draft/pending infrastructure |
| Finance | Approved operating budget and contracts | Not evidenced |
| Handover | Signed service acceptance and access/asset transfer | Not evidenced |

## 4. Mandatory transition gates

Do not authorize operational launch until:
1. Legal/administrative mandate and responsible institution are documented.
2. Sponsor, Operating Authority, Warning Authority and service owner are designated.
3. Relevant methods, thresholds and limitations are independently reviewed and approved.
4. Data sources and licences are approved; freshness/quality are monitored.
5. Shadow trial is evaluated against prospectively approved, locked criteria.
6. Independent security assessment is completed and critical findings resolved.
7. Production and recovery environments are commissioned.
8. Off-device backup and restore tests demonstrate approved RPO/RTO.
9. Duty roster, on-call escalation, user support and incident management are active.
10. Funding and procurement for the service period are approved.
11. Operator/stakeholder training is completed.
12. Public communication and CAP authorization channels are approved.
13. Rollback, suspension and decommissioning procedures are tested.
14. Operating Authority signs service acceptance and sponsor records launch decision.

## 5. Service management controls

Define service hours/support coverage; service objectives/exclusions; monitoring; data freshness SLOs; incident severity and response targets; problem/root-cause review; release windows; capacity/provider dependency management; backup, restore, RPO/RTO; access reviews; maintenance and user notification.

Numerical targets remain TBD until sponsor and Operating Authority approval.

## 6. Handover pack

Approved architecture/asset inventory; source code and release tag; build instructions; configuration and secrets ownership (no secrets in repository); data source/licence register and agreements; operating procedures/escalation tree; security audit/remediation; scientific validation and tests; backup/DR evidence; known errors/limitations; training records; support/supplier contracts; signed acceptance and ownership transfer.

## 7. Exit decision

Pilot completion results in a sponsor decision to proceed, extend, remediate or stop. A successful software build alone is not a service-transition decision.

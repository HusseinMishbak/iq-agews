# PMO, Organizational Structure and RACI — IQ-AgEWS

**Document ID:** IQ-PM-004 | **Version:** 0.1 | **Status:** Proposed; no appointments implied

## 1. Organizational design

A lean, federated PMO is recommended for the current prototype/pilot stage. Do not create nominal departments or claim staff appointments before funding and institutional partners are secured.

Proposed reporting line:
1. Project Sponsor / Steering Committee — TBD.
2. Project Owner — Hussein Mishbak is identified in repository material; formal mandate and decision limits to be confirmed.
3. Project Director / Project Manager — TBD.
4. PMO / Project Controls — lead and analyst roles TBD.
5. Functional workstreams:
   - Agricultural Science and Risk Intelligence.
   - Climate, Meteorology and Hydrology.
   - Data Governance and Engineering.
   - Software Engineering and Infrastructure.
   - Quality, Verification and Cybersecurity.
   - Institutional Partnerships and Anticipatory Action.
   - Monitoring, Evaluation, Learning and Communications.
   - Finance, Procurement and Administration.

These are functional workstreams, not proof of separate departments or employees.

## 2. Role descriptions

| Role | Main accountability | Key outputs |
|---|---|---|
| Sponsor | Strategic mandate, funding and benefit ownership | Approved charter, investment and gate decisions |
| Project Owner | Project intent, scope priorities and owner decisions | Priorities and authorized scope decisions |
| Project Director | Integrated leadership and exception escalation | Executive status and delivery decisions |
| Project Manager | Day-to-day planning, coordination and delivery | Integrated plan, action log and status |
| PMO Lead | Baselines, registers, reporting and assurance calendar | WBS, schedule, risk/change/decision registers |
| Scientific Lead | Method and evidence integrity | Method approvals, validation decisions |
| Data Governance Lead | Source authority, licence, quality and retention | Source register, data agreements and quality reports |
| Technical Lead | Architecture, implementation and code quality | Designs, PR review and release evidence |
| QA/Verification Lead | Test strategy and verification coordination | Test reports, defects and acceptance evidence |
| Security Lead | Security controls and incident coordination | Security risk and audit evidence |
| Institutional Lead | Agency relationships and agreements | Stakeholder plan, MoUs and data agreements |
| Operations Lead | Service operation and continuity | Runbook, support, recovery and service reports |
| Finance/Procurement Lead | Budget, forecast and purchasing control | Cost baseline, procurement and finance reporting |
| MEAL Lead | Outcomes, indicators and learning | KPI reports, evaluation and lessons |

## 3. Draft RACI

R = Responsible; A = Accountable; C = Consulted; I = Informed. These assignments are proposals only. “Institution” means the competent authority, not a person already appointed.

| Activity | Sponsor | Project Owner | Project Manager | Scientific Authority | Data Owner / Data Lead | Technical Lead | QA/Security | Institutional Lead | Operating Authority |
|---|---|---|---|---|---|---|---|---|---|
| Approve charter/mandate | A | R | C | C | I | I | I | C | I |
| Maintain integrated plan | I | C | A/R | C | C | C | C | C | C |
| Approve project scope priorities | C | A | R | C | C | C | I | C | I |
| Approve scientific method/threshold | I | I | C | A/R | C | C | C | C | I |
| Approve data source and lawful use | I | I | C | C | A/R | C | C | C | I |
| Implement software changes | I | C | A | C | C | R | C | I | C |
| Verify release quality | I | I | C | C | C | R | A | I | C |
| Obtain inter-agency agreements | C | C | C | C | C | I | C | A/R | I |
| Accept production service | I | I | C | C | C | R | C | C | A |
| Approve budget/procurement | A | C | R | I | I | I | I | C | C |
| Measure benefits | A | C | C | C | C | I | C | C | C |

Official warning activation/cancellation is intentionally not allocated in this delivery RACI. It must be assigned only in a separate signed protocol by the competent warning authority.

## 4. Separation and conflict controls

- The developer implementing a scientific change cannot be the sole scientific approver.
- The system builder cannot be the only independent security auditor.
- A data provider should not be the only reviewer of its data quality.
- No role may approve its own manual observation where project controls prohibit self-approval.
- AI agents may prepare analyses but cannot make reserved decisions.

## 5. Staffing baseline

Named individuals, FTE allocation, employment/contract status, backup/deputy, and training records are TBD. GitHub authorship does not constitute a complete personnel roster.

## 6. Activation conditions

The Sponsor/competent institution must approve the organizational structure, role appointments, delegation limits and RACI before the structure becomes operative.

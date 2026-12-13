# Risk Management Plan and Initial Project Risk Register — IQ-AgEWS

**Document ID:** IQ-PM-010 | **Version:** 0.1 | **Status:** Draft; scoring and ownership require validation

## 1. Method

Manage risks across strategic, institutional, scientific, data, technical, security, financial, delivery, operational and reputational categories. Distinguish threats, opportunities, issues that have already occurred, assumptions and dependencies.

Probability and impact are initially rated 1–5. Score = P × I. Proposed levels: 1–4 Low; 5–9 Moderate; 10–16 High; 17–25 Critical. Impact assessment must consider public safety/trust, science, schedule, finance, scope, institutions, data/security and service continuity. This is a project risk tool, not a scientific hazard score.

## 2. Initial risk register

| ID | Risk event / cause | P | I | Score | Proposed response | Owner role | Status |
|---|---|---:|---:|---:|---|---|---|
| R01 | No appointed sponsor/operating authority may prevent accountability and lawful adoption | 4 | 5 | 20 | Identify competent authority; obtain mandate, terms and delegation before national launch | Sponsor / Institutional Lead | Open |
| R02 | No signed data-sharing agreements may leave key agricultural, hydrological and station variables unavailable | 5 | 4 | 20 | Prioritize agency engagement; record access basis; do not infer missing data | Institutional/Data Lead | Open |
| R03 | Scientific validation gaps may cause inaccurate or misleading risk interpretation | 4 | 5 | 20 | Independent validation, hold-out testing, predefined acceptance criteria and hazard gates | Scientific Lead | Open |
| R04 | Trial criteria and field staffing may not be agreed prospectively, weakening trial validity | 4 | 4 | 16 | Agree and lock criteria before evaluation; appoint observers and record sites | Trial Owner / Agriculture Authority | Open |
| R05 | No budget/funding agreement may prevent pilot, operation and maintenance | 5 | 5 | 25 | Build whole-life estimate and funding plan; no-spend gate until approval | Sponsor / Finance Lead | Open |
| R06 | Key-person dependency may interrupt development, access and continuity | 4 | 4 | 16 | Appoint backup maintainers; document access and handover; establish institutional custody | PM / Technical Lead | Open |
| R07 | Local backup may be lost with device failure or compromise | 4 | 5 | 20 | Encrypted off-device/geographically separate backup; test restore and assign custody | Operating Authority | Open |
| R08 | Developer-machine scheduling/deployment may not meet national service availability and security | 4 | 5 | 20 | Approve production architecture; independent infrastructure/security assessment | Operations/Security Lead | Open |
| R09 | Third-party API limits, tokens or outages may interrupt data refresh | 4 | 4 | 16 | Monitor freshness; provider-specific fallback; review licence and support terms | Data/Operations Lead | Open |
| R10 | Data licensing/redistribution restrictions may limit public derived-data distribution | 3 | 5 | 15 | Source-level licence register; no redistribution where rights unclear | Data Governance Lead | Open |
| R11 | Public users may mistake prototype/test outputs for official warnings | 3 | 5 | 15 | Persistent status labels; publication review; no official distribution without authority | Communications/Warning Authority | Open |
| R12 | Unreviewed threshold/trigger change may degrade scientific validity | 3 | 5 | 15 | Scientific change gate; versioned threshold register; independent review and rollback | Scientific Lead | Open |
| R13 | Cyber incident or exposed credentials may compromise data/deployment/trust | 3 | 5 | 15 | Secret scanning, least privilege, MFA, key rotation, external audit and response plan | Security Lead | Open |
| R14 | Lack of independent scientific/security audit may leave critical defects undiscovered | 4 | 4 | 16 | Commission independent reviews before operational transition | Sponsor / QA Lead | Open |
| R15 | Missing project baselines may prevent reliable schedule/cost/completion forecasting | 5 | 4 | 20 | Approve WBS, resource-loaded schedule and cost baseline | PM / PMO | Open |
| R16 | Procurement/funding rules may be applied incorrectly without legal/financial review | 3 | 4 | 12 | Obtain qualified procurement/legal advice; record applicable regime | Finance/Procurement Lead | Open |

Scores are provisional and must be validated by appointed risk owners. No risk is formally accepted by an authorized committee.

## 3. Risk process

Identify through reviews, workshops, incidents and stakeholder interviews; analyze probability, impact, velocity, proximity and interdependencies; plan avoid/mitigate/transfer/share/accept; assign owner, action, resources and due date; monitor weekly for high/critical and monthly for others; escalate beyond approved tolerance.

## 4. Issue and assumption controls

A realized risk becomes an issue. Record the event, impact, containment, corrective action, owner, due date and closure evidence. Assumptions require a named validator and review date.

## 5. Risk acceptance

Residual high/critical risk requires written acceptance by the authorized owner. No AI agent, developer or contractor may accept institutional, warning, legal or public-safety risk for a ministry or operating authority.

## 6. Review

Review weekly during pilot preparation/trial and monthly during stable development, with immediate review after serious incident, new scientific finding or major dependency change.

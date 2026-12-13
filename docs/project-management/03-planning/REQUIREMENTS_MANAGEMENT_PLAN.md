# Requirements Management Plan — IQ-AgEWS

**Document ID:** IQ-PM-025 | **Version:** 0.1 | **Status:** Draft; requirements baseline not approved

## 1. Purpose

Define how project and product requirements are elicited, analyzed, documented, prioritized, validated, baselined, traced, changed and accepted. This plan complements the Scope/WBS and Requirements Traceability Matrix.

## 2. Requirements categories

- Strategic and benefits requirements.
- Stakeholder and user requirements.
- Functional requirements.
- Non-functional requirements: reliability, availability, usability, performance and maintainability.
- Data requirements: ownership, licence, schema, units, coverage, freshness, provenance and quality.
- Scientific requirements: intended use, methods, uncertainty, calibration and verification.
- Warning-governance requirements: human review, authority, activation, escalation, cancellation and communication.
- Security, privacy and legal requirements.
- Operational requirements: support, monitoring, recovery, training and handover.
- Reporting, auditability and accessibility requirements.

## 3. Requirements lifecycle

1. **Elicit:** collect needs from authorized stakeholders, users, data owners, scientific experts, operators and applicable institutional policies.
2. **Analyze:** clarify the problem, remove ambiguity, identify conflicts, feasibility, dependencies and risk.
3. **Specify:** write a unique, atomic, testable requirement using measurable language.
4. **Prioritize:** use an agreed method such as Must/Should/Could/Won't; record rationale and decision owner.
5. **Validate:** confirm the requirement represents a real stakeholder need and does not conflict with scientific or institutional authority.
6. **Baseline:** approve a versioned requirements baseline with change authority.
7. **Trace:** link requirement to objective, stakeholder source, WBS, deliverable, test, acceptance evidence and release.
8. **Control:** process changes through integrated change control.
9. **Accept:** record acceptance by the authorized owner; unresolved exceptions remain visible.

## 4. Requirement quality

Each requirement should be:
- Necessary and value-linked.
- Clear, singular and unambiguous.
- Feasible and within authority.
- Verifiable/testable.
- Traceable to a source and owner.
- Consistent with other requirements.
- Version-controlled and uniquely identified.

## 5. Requirement record fields

Requirement ID; title; statement; type/category; source stakeholder; rationale/value; priority; owner; acceptance criteria; verification method; WBS link; dependency; risk; status; baseline version; change history; and evidence link.

## 6. Special controls for IQ-AgEWS

- A requirement cannot grant official warning authority; this must come from a competent institution.
- Requirements for scientific thresholds, event definitions, model performance and validation must be agreed by the designated Scientific Authority.
- Data requirements must specify owner, permission, licence, update frequency, quality, coverage and permitted use.
- Missing or stale data handling must be explicitly tested; absence must not silently imply normal conditions.
- Context-only, exploratory and disabled hazards must retain their current status unless separately approved.
- CAP or public messaging requirements must include approval, sender identity, channel control, audit and cancellation.
- User requirements must not imply a ministry partnership or service-level commitment without an executed agreement.

## 7. Prioritization and conflict resolution

Prioritization considers safety, public value, legal obligation, scientific integrity, urgency, effort, dependencies and cost. Conflicts are escalated to the Project Manager and relevant functional authority; reserved scientific, data, warning and financial decisions remain with the competent authority.

## 8. Change control

No baselined requirement may change solely through a code commit. Create a change request, assess impact on scope/schedule/cost/resources/quality/science/security/operations, obtain required approvals, update traceability, and verify implementation.

## 9. Acceptance

A requirement is accepted only when its agreed acceptance criteria are met and evidence is reviewed by the named acceptance authority. “Implemented” does not equal “accepted.”

## 10. Current status

The repository contains technical documentation, tests, and source-level controls, but a complete owner-approved requirements baseline and end-to-end traceability system are not evidenced. The current traceability CSV contains candidate requirements and must be validated by the Project Owner and relevant authorities before being treated as an approved baseline.

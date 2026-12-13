# Quality Management and Scientific Validation Plan — IQ-AgEWS

**Document ID:** IQ-PM-011 | **Version:** 0.1 | **Status:** Draft; scientific authority appointments pending

## 1. Quality objectives

- Preserve scientific integrity and communicate uncertainty honestly.
- Ensure software behavior matches approved requirements.
- Ensure data provenance, freshness, coverage, units and licence are traceable.
- Prevent disabled, contextual or exploratory indicators from being represented as approved warnings.
- Make releases reproducible and reviewed.
- Separate technical test success from scientific validity and operational authorization.

## 2. Quality dimensions and accountability

| Dimension | Evidence/control | Proposed authority |
|---|---|---|
| Functional correctness | Unit, integration, system and regression tests | QA Lead |
| Data quality | Completeness, validity, consistency, timeliness, provenance and coverage | Data Governance Lead |
| Scientific validity | Independent method review, calibration, verification and uncertainty | Scientific Authority |
| User experience | User testing, language review, accessibility and usability | Product Owner/users |
| Security | Threat model, dependency/access review and independent audit | Security Authority |
| Reliability | Availability, monitoring, recovery and failure-mode tests | Operating Authority |
| Documentation | Versioned methods, user/operator guides, decision and release records | PMO / Documentation Lead |

## 3. Existing repository controls

The repository includes a CI workflow testing Python 3.10, 3.11 and 3.12; front-end syntax checks; scientific calibration and verification scripts; threshold-register checks; data quality/source-probe controls; and documented test/operations procedures.

The phase-E report recorded 462 passing tests and simulated governance scenarios. These are dated report figures and must be re-run against the candidate release before acceptance. A test count does not prove forecast skill or scientific validity.

## 4. Scientific validation record — mandatory per hazard/indicator

Maintain intended use; scientific rationale and references; data sources/units/coverage/limitations; algorithm/parameters/code and configuration version; calibration period and leakage assessment; independent validation dataset and sampling design; hazard-appropriate metrics; uncertainty; bias/regional/seasonal analysis; acceptance thresholds agreed before evaluation; reviewer/conflict declaration/date/decision; and revalidation triggers.

A metric computed on calibration data must not be presented as independent validation. The repository's drought evaluation notes overlap between some external comparison years and the calibration set; retain that limitation pending a fully independent hold-out protocol.

## 5. Hazard status gates

- Operational candidate does not equal institutional approval.
- Needs scientific validation: not eligible for operational release until reviewed and accepted.
- Incomplete: no claim of complete validation.
- Context-only: display for context; do not trigger warning/action.
- Disabled: remain disabled until separately approved.
- CAP Test: not an official alert channel.

These categories follow current repository controls. Changes require IQ-PM-014.

## 6. Software quality gates

**Before merge:** linked requirement/change request; code review; tests updated; CI success; security/secrets/licence checks where applicable; documentation updated; scientific impact assessed.

**Before release:** regression/integration checks; source freshness assessment; known defect/limitation list; rollback; release notes; Project Owner acceptance; scientific approval for scientific changes; Operating Authority approval for production release.

## 7. Nonconformity and corrective action

Record defect ID, severity, affected release, evidence, cause, containment, corrective action, owner, due date, verification and closure. Critical scientific, security or warning defects block release.

## 8. Independent assurance

Before national operations, commission independent scientific/forecast verification, security assessment/penetration testing, infrastructure/recovery testing, and operational/warning-governance review. The development team must not be the sole independent assurance body.

## 9. Quality records

Retain test results, CI runs, validation dataset hashes, method versions, approvals, defects, release artifacts, audit reports and corrective-action evidence according to an approved retention policy.

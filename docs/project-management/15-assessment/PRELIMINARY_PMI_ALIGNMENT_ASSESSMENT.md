# Preliminary PMI Alignment Assessment — IQ-AgEWS

**Document ID:** IQ-PM-019 | **Version:** 0.1 | **Assessment date:** 2026-12-13  
**Status:** Preliminary desktop review of public repository evidence — not an audit or certification

## 1. Purpose and limits

This assessment reviews public repository content, GitHub metadata and linked project records. It cannot verify off-repository meetings, contracts, legal status, private financial records, staff appointments, data agreements, actual field work beyond recorded evidence, or infrastructure not represented in the repository.

Lack of repository evidence is classified as **Not evidenced**, not proof that no off-repository practice exists.

## 2. Reference framework

Primary reference: PMI, PMBOK® Guide — Eighth Edition (November 2025), including The Standard for Project Management. PMI identifies six core principles and seven performance domains: Governance, Scope, Schedule, Finance, Stakeholders, Resources and Risk. [Official PMI reference](https://www.pmi.org/standards/pmbok).

This is a tailored alignment diagnostic, not PMI accreditation, certification, or an audit opinion.

## 3. Maturity scale

| Score | Level | Interpretation |
|---:|---|---|
| 0 | No evidence | No demonstrable practice in reviewed evidence |
| 1 | Ad hoc | Informal or person-dependent practice |
| 2 | Partially established | Some controls/artefacts exist; implementation incomplete |
| 3 | Defined | Documented, repeatable practice with accountable owner |
| 4 | Measured and controlled | Performance measured and corrective action managed |
| 5 | Optimized | Demonstrated continuous improvement and institutional integration |

## 4. Initial domain scoring

Equal weighting is used only for this preliminary diagnostic. Scores measure project-management maturity, not technical quality.

| PMI Performance Domain | Score / 5 | Evidence summary | Main gap |
|---|---:|---|---|
| Governance | 2.0 | Draft drought RACI, activation gate and simulated desk exercise | No evidenced sponsor/steering body, formal mandate, signed protocols or designated operating authority |
| Scope | 3.0 | Agricultural scope, hazard boundaries, roadmap and exclusions | No approved charter, formal scope baseline, WBS dictionary or full requirements traceability |
| Schedule | 2.0 | Ten-phase roadmap and dated progress reports | No approved integrated schedule, resource loading, critical path or schedule baseline |
| Finance | 0.5 | Draft action-cost fields and funding needs identified | No approved budget, funding agreement, procurement plan or whole-life cost model evidenced |
| Stakeholders | 1.5 | Agency data needs and proposed roles documented | No signed data-sharing agreements, institutional feed or formal stakeholder baseline evidenced |
| Resources | 1.5 | Technical runbook, local schedule, backups and restoration procedure documented | No named national duty roster, institutional environment, off-device backup or confirmed resource plan evidenced |
| Risk | 3.0 | Technical/scientific safeguards, warning controls and limitations documented | No complete project-wide register with named owners, residual risk and formal acceptance evidenced |

**Unweighted mean:** 1.93 / 5 = 38.6 / 100, rounded to **39 / 100**. This is an indicative score with material evidence limitations, not a PMI rating band.

## 5. Six core principles — qualitative view

| Principle | Preliminary view | Evidence / gap |
|---|---|---|
| Holistic view | Partially demonstrated | Technical chain links source, indicators, triggers, alerts and action tasks; institutional value chain incomplete |
| Focus on value | Partially demonstrated | Agricultural need and intended beneficiaries are clear; benefits baselines/owners not approved |
| Embed quality | Relatively strong in software/scientific process design | Automated tests and scientific controls exist; independent scientific/security assurance pending |
| Lead accountably | Partially demonstrated | Proposed RACI and activation gates exist; formal accountability/delegation unresolved |
| Integrate sustainability | Early | Sustainability is recognized; funding, operating model and service continuity not institutionalized |
| Build empowered teams | Weakly evidenced | Required disciplines identified; named team, staffing, training and succession not evidenced |

## 6. Strengths

1. Clear agricultural scope and explicit separation of human health, animal disease, contextual hazards, exploratory indicators and disabled hazards.
2. Strong emphasis on data provenance, source limitations, TLS, manual observation approval and avoiding false normality when data are absent.
3. Automated software quality checks and substantial test suite.
4. Dated technical roadmap and phase reports.
5. Warning activation gate, draft RACI, simulated desk exercise and cautious CAP Test status.
6. Shadow-trial logging and explicit disclosure that criteria/field roles remained incomplete.
7. Operations runbook and restore procedure, with dated failures disclosed.

## 7. Critical gaps

1. Appointed sponsor, national operating authority and formal project mandate.
2. Approved charter and integrated scope/schedule/cost baselines.
3. Whole-life budget, funding source, procurement route and operating finance.
4. Signed institutional data agreements and actual authorized data feeds.
5. Named human team, duty roster, training and succession.
6. Prospective locked trial criteria and assigned field staff.
7. Independent scientific verification and security audit.
8. Institutional production/recovery environment and tested off-device backup/DR.
9. Formal operational warning authority and approved inter-agency protocols.
10. Benefits owners, baselines, targets and review cycle.

## 8. GitHub governance observations

- PR metadata showed 47 PRs: 45 closed and two open at the time reviewed.
- A CI workflow exists; sampled recent main-branch runs on 2026-12-13 were successful.
- No repository releases were returned by the releases endpoint at the time checked.
- The repository rulesets endpoint returned an empty list.
- Branch protection could not be verified through the assessment connection (permission response 403); no conclusion is made that branch protection is absent.
- PR activity and CI success are positive software-delivery controls but do not replace finance, stakeholder, resource and project governance.

## 9. Recommended improvement sequence

**0–30 days after authorization:** appoint sponsor and accountable PM/PMO lead; approve charter and decision rights; develop integrated WBS/baselines; establish project risk/issue/assumption/dependency/decision logs; confirm scientific authority and trial governance.

**31–60 days:** costed business case and whole-life operating model; data-sharing/pilot agreements or documented blockers; stakeholder and communications plans; prospectively lock trial criteria and appoint field roles; approve security/data acceptance criteria.

**61–90 days:** institutional production/recovery architecture; independent scientific and security reviews; off-device backup/restore demonstration; operator training and support; formal operational readiness review.

These are relative planning windows, not commitments; reset after resource/funding confirmation.

## 10. Conclusion

IQ-AgEWS demonstrates strong technical initiative and thoughtful scientific/operational safeguards for a prototype and shadow-trial stage. It is not yet demonstrated as a fully governed, funded, institutionally authorized national service. The largest maturity constraints lie in sponsorship, finance, institutional data agreements, formal accountability, staffing and operational transition.

## 11. Reassessment triggers

Repeat after charter/governance approval; approved scope/schedule/cost baselines; signed data and pilot agreements; trial completion and independent review; operating authority/funding appointment; and institutional hosting/security/DR acceptance.

A later assessment must score evidence and implementation, not document count alone.

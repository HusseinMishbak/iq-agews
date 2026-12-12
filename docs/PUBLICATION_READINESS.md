# IQ-AgEWS — Publication Readiness Register
Baseline inspected: main at 66dbb0b922e2a91c4b29f224dc74f6cb98d461c3
Working branch: feature/knowledge-publications-center (head e8172cec66fd3a49c2b61c4ea1f44ab742b49ff8)
Date: 2026-12-12
Release status: Draft / review required. No production deployment performed.

## 1. Baseline and scope
- Browser tab inspected: http://localhost:8124/#today.
- Visible page identifies IQ-AgEWS as a prototype and states thresholds are preliminary and alerts are not official.
- Visible navigation: Today, Governorate, Tasks, Reference. Arabic/English language control is present.
- The page includes the illustrative early-warning video and labels its values, map and ground-sensor imagery as illustrative.
- GitHub repository: https://github.com/HusseinMishbak/iq-agews
- Default branch: main; latest inspected commit: 66dbb0b922e2a91c4b29f224dc74f6cb98d461c3.
- Local page and main branch are strongly consistent, including the video section and update timestamp. Exact local process working directory and running checkout SHA could not be independently proven because the development Mac was offline. This branch is a review candidate based on latest main, not a claim that the local server was modified.

## 2. Materials added in this branch
| Material | Path | Status |
|---|---|---|
| Knowledge centre | agews/assets/knowledge.html | Draft integration; search and filters |
| Centre styling | agews/assets/knowledge.css | Draft; reuses existing site CSS variables |
| Catalogue logic | agews/assets/knowledge.js | Client-side filtering; no backend storage |
| Professional user guide | agews/assets/knowledge/manual.html | Technical draft; interface, levels, coverage, confidence, indicators, CAP, FAQ, glossary |
| Anticipatory action guide | agews/assets/knowledge/anticipatory-action.html | Technical draft; triggers, risk/action chain, examples, roles, monitoring |
| Data quality guide | agews/assets/knowledge/data-quality.html | Technical draft; source, time, spatial, units, completeness, validity, uncertainty |
| Introductory brochure | agews/assets/knowledge/brochure.html | Technical draft; scope, use and limitations |
| Reference library | agews/assets/knowledge/references.html | Original FAO/WMO/UNDRR links; external files not re-hosted |
| Daily monitoring checklist | agews/assets/knowledge/tools/daily-checklist.html | Local form, print and CSV export; no server persistence |
| Trigger/action matrix | agews/assets/knowledge/tools/trigger-matrix.html | Editable rows, print and CSV export; no server persistence |
| Readiness register | docs/PUBLICATION_READINESS.md | Draft |

## 3. References consulted
- FAO (2020), Practical guidelines for Early Warning – Early Action plans on agricultural drought. Geographic focus: Central America; adapt rather than claim Iraq-specific validation. https://www.fao.org/family-farming/detail/en/c/1637598/
- UNDRR/CIMA (2024), Handbook on the use of risk knowledge for multi-hazard early warning systems. https://www.undrr.org/publication/handbook-use-risk-knowledge-multi-hazard-early-warning-systems-2024
- WMO/IN-MHEWS (2018), Multi-hazard Early Warning Systems: A Checklist. https://www.preventionweb.net/publication/multi-hazard-early-warning-systems-checklist
- UNDRR (2023), Inclusive early warning early action: checklist and implementation guide. https://www.undrr.org/publication/documents-and-publications/inclusive-early-warning-early-action-checklist-and-0
- UNDRR, Early Warnings for All. https://www.undrr.org/implementing-sendai-framework/sendai-framework-action/early-warnings-for-all
- UNDRR, Words into Action guidelines: Multi-hazard early warning systems. https://www.undrr.org/words-into-action/guide-multi-hazard-early-warning

## 4. Validation status
- [x] Latest main branch and current local browser page inspected.
- [x] Existing visual identity variables and styles inspected.
- [x] Arabic-first and English translation architecture inspected.
- [x] Draft content distinguishes observations, forecasts, reanalysis, reports and derived analysis.
- [x] Draft content labels proposed thresholds/actions as unapproved.
- [x] External references link to publisher pages; no copyrighted PDFs copied into the repository.
- [x] Interactive tools export local CSV and offer browser printing.
- [x] JavaScript syntax parsing passed for the catalogue and both embedded tool scripts.
- [x] Internal relative links checked across all eight HTML pages; no unresolved local targets found.
- [x] The main index header includes a link to the new knowledge centre on this branch.
- [ ] Exact local server process path and running commit SHA verified (device offline).
- [ ] Branch preview served locally and visually checked at desktop/tablet/mobile sizes (not possible while the development Mac is offline).
- [ ] Keyboard and screen-reader testing completed.
- [ ] Arabic/English editorial review completed by subject-matter specialists.
- [ ] Full English versions of the detailed guides and tool instructions produced (the catalogue labels/descriptions are bilingual; the detailed materials are currently Arabic-first).
- [ ] External URLs and licensing statements rechecked at release time.
- [ ] Institutional approval and role/authority review completed.
- [ ] Additional role-specific operator and governorate manuals produced.
- [ ] Additional hazard brochures and field forms produced.
- [ ] Automated browser tests and full repository test suite run against this branch.

## 5. Outstanding risks and approvals
1. The knowledge centre is a candidate branch; it has not been merged into main or deployed.
2. The current local server was not changed. Reconnect the development Mac to verify its working tree and exact SHA before local integration.
3. All newly authored operational guides and tools are drafts, not ministry-approved procedures.
4. Trigger values must be calibrated using Iraqi observations, crop calendars, impact records and independent validation before operational use.
5. Prototype alerts and CAP output must not be represented as official warnings.
6. Detailed guide bodies and tool instructions are currently Arabic-first; complete English editions and specialist terminology review remain outstanding.
7. Additional country-specific references need to be added and checked.
8. Interactive forms are client-side only; no central storage, accounts, access control or audit trail are implied.

## 6. Release recommendation
Keep this branch for review. Do not merge or publish until the local source identity is confirmed, tests are run, and scientific and institutional reviews are recorded.

# Change and Configuration Management — IQ-AgEWS

**Document ID:** IQ-PM-014 | **Version:** 0.1 | **Status:** Draft procedure

## 1. Purpose

Control changes to scope, requirements, software, data sources, methods, thresholds, user-facing content, operational processes and approved baselines.

## 2. Change categories

Administrative/documentation; product/interface; software architecture/code; data source/schema/licence; scientific method/indicator/calibration/threshold/trigger; warning protocol/activation/CAP/communication; security/privacy/access; infrastructure/operations; and scope/schedule/cost/resources/procurement.

## 3. Mandatory change request

Each request records ID, requestor/date, rationale/urgency, category, affected objective/requirement/WBS/configuration, expected benefit, alternatives, impact on scope/schedule/cost/resources/stakeholders/risk/quality/science/security/operations, data/licence implications, reviews, decision authority/date, implementation PR/commit, verification evidence and closure.

## 4. Approval routing

| Change | Required reviews / approvals |
|---|---|
| Editorial non-substantive documentation | Document owner and PMO |
| UI/product behavior without warning implications | Product Owner, Technical Lead and QA |
| Data source/schema | Data Governance Lead, data owner/licensor, Technical Lead and QA |
| Scientific method/threshold/trigger | Scientific Authority, independent reviewer, Technical Lead and QA; warning authority where operational behavior changes |
| Warning protocol/activation/CAP | Scientific Authority and formally designated Warning Authority |
| Security/access/production infrastructure | Security Lead and Operating Authority |
| Scope/schedule/cost baseline | PM recommendation and sponsor/delegated authority |
| Procurement/contract | Authorized procurement and budget holder |
| National launch | Separate sponsor authorization and Operating Authority acceptance |

## 5. GitHub implementation

The repository uses feature branches and Pull Requests; `.github/workflows/ci.yml` defines Python and frontend checks; `.github/PULL_REQUEST_TEMPLATE.md` requests change rationale, source/licence information, tests, TLS/data safeguards and warning-impact declaration.

Recommended controls: require PR reviews; require CI before merge; restrict direct/force pushes; require code-owner review for scientific/security-critical files; protect secrets and environments; tag releases; retain release notes; link each PR to an issue/change request and WBS item.

At assessment time, the rulesets endpoint returned no rulesets. Branch protection could not be verified via the assessment connection (403 permission response); administrator review is required. Do not infer branch protection is absent from that failed read.

## 6. Scientific configuration control

Changes to `config/hazards.json`, threshold configuration, source/indicator registries, protocol definitions and verification criteria require explicit classification and review. Record before/after values, rationale/evidence, calibration/validation, reviewer/authority, effective release and rollback. Keep threshold changes separate from cosmetic changes.

## 7. Emergency changes

Require named authority, documented risk rationale, minimum review, test evidence, rollback, and retrospective review within an approved period. Emergency procedure cannot bypass statutory warning authority or data licensing.

## 8. Configuration items

Control source code/release tags; configuration and thresholds; schema/metadata; provider endpoints/licences; runbooks/environment settings; approved protocols and language/content versions. Secrets must never be stored in Git.

## 9. Closure

A change is closed only when approvals, implementation evidence, tests, release link, updated documentation and baseline updates are recorded. Rejected/deferred changes retain rationale.

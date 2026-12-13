# Data Governance Plan — IQ-AgEWS

**Document ID:** IQ-PM-015 | **Version:** 0.1 | **Status:** Draft; institutional data authority pending

## 1. Purpose and principles

Ensure every dataset used, displayed, stored, transformed or published has clear provenance, lawful access, appropriate licence, quality controls, retention rules and documented limitations.

Principles: data-owner authority and lawful purpose; licence compliance; privacy minimization; reproducibility; separation of observations, forecasts and derived/contextual data; explicit freshness and coverage; secure storage/transfer; and no assumption that public availability means unrestricted reuse.

## 2. Data lifecycle

1. Identify source and owner.
2. Document access mechanism, licence, terms and permitted use.
3. Define schema, units, coordinate/time reference, coverage and update frequency.
4. Validate metadata and sample records.
5. Ingest to staging.
6. Run QC and quarantine failures.
7. Approve promotion into decision-support pipeline.
8. Record transformation, version, timestamps and source record ID.
9. Monitor freshness/provider changes.
10. Retain, archive or delete according to approved rules.

## 3. Source governance

Maintain `config/source_registry.json` and related documentation as the technical source register. Management records should additionally contain data owner/contact; licence/contract and redistribution terms; access credential owner/renewal date (never the secret); intended/prohibited use; source verification date; QC/validation status; service limits/SLA; retention/deletion; approval evidence; and incident contacts.

Current documented sources include Copernicus ERA5-Land, Open-Meteo services, GloFAS, CAMS, ECMWF SEAS5, FAO ASIS, CHIRPS, NASA IMERG/FIRMS, FAO WaPOR, and NOGP catalogue metadata. Their terms, licences, restrictions and intended uses differ and must be checked source-by-source.

## 4. Institutional data

The repository's `docs/INSTITUTIONAL_DATA_NEEDS.md` states that no institutional data-sharing agreement or live institutional feed is currently evidenced. Each proposed agreement should specify owner/custodian; variables/definitions/units/schema; spatial/temporal resolution; quality flags; transmission frequency; purpose/onward sharing; security/access; retention/correction/deletion; incident notice; IP/derived-data rights; continuity and termination.

A source must not enter warning calculations until the data owner or authorized source approves its use and the pipeline passes validation.

## 5. Quality controls

Use staging/quarantine for missing/invalid values, unit mismatch, invalid timestamps/time zones, duplicates, impossible ranges, station/location mismatch, stale records, inconsistent identifiers, incomplete coverage, unknown licence or provenance. Missing data must not silently become normal/low risk. Current implementation controls in `agews/qc.py`, cache metadata and risk logic remain authoritative.

## 6. Privacy and security

Minimize personal/farm-identifying data; aggregate or pseudonymize field observations where possible; restrict reporter identity and credentials; keep secrets/restricted datasets out of GitHub; use encryption, least privilege, audit logs and rotation; define breach notification with the data owner. Applicable Iraqi legal requirements require qualified review.

## 7. Retention and reproducibility

Define retention per dataset class/agreement. Retain hashes, acquisition timestamps, source version, processing code/config version and validation metadata sufficient to reproduce outputs, subject to licence and storage limits.

## 8. Roles

Data Owner; Data Steward; Data Governance Lead; Technical Custodian; Scientific Authority; Operating Authority. Appointments are TBD.

## 9. Approval

This plan grants no access rights. Every source requires source-specific authorization and licence confirmation.

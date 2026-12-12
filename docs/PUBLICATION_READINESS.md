# IQ-AgEWS – Publication Readiness

**Branch:** `feature/knowledge-publications-toolkit`  
**Pull request:** [#29 – Draft](https://github.com/HusseinMishbak/iq-agews/pull/29)  
**Baseline:** `main` at commit `6ff4540549ca44f65a657a00adf7912c4a1f8e50`  
**Draft release:** 0.3 · 12 December 2026  
**Status:** Content and site integration implemented on a review branch; not merged or publicly deployed.

## Verified implementation in this branch

- Adds a fifth top-level navigation entry, Knowledge, to the current IQ-AgEWS application shell while preserving the latest self-hosted Hero film and current Content Security Policy.
- Adds shortcuts from the Knowledge view to the portal, user guide, Toolkit, brochures, training pack, glossary, changelog and references.
- Adds a searchable/filterable portal with filters for resource type, audience, hazard/topic, language, review status and publication/update year; includes a latest additions panel.
- Uses a structured catalogue with unique IDs, Arabic/English titles and descriptions, audience, hazard/topic, language, local path or external publisher URL, publication/update metadata, version, review state, author/publisher, sources and reuse-rights notes.
- Adds **37 catalogue records**: 28 internal materials (including the curated internal reference-library page) and 9 external publisher references.
- Adds **29 HTML pages**: the portal, user/operator/advanced analyst/governorate coordinator/technical/anticipatory action/reporting/CAP/data governance guides, FAQs, glossary, training pack, brochure overview, hazard fact sheets, changelog and English companion documents.
- Includes **seven English companion pages** for core user/operator/technical/anticipatory-action/FAQ/brochure/Toolkit material. Specialist guides, topic fact sheets and all CSV headers remain partly Arabic and require further translation and specialist review.
- Adds **27 downloadable CSV templates** for daily monitoring, data quality, evidence/source logging, alert verification, confidence/uncertainty, exposure and impact assessment, crop/livestock/water-soil-rangeland assessments, vulnerability prioritisation, field observation and post-event verification, trigger design, hazard-warning-action linkage, action selection/planning/follow-up, operator/coordinator readiness checklists, responsibility and decision logs, warning bulletins, situation reports, post-event reports, KPIs and training evaluation.
- The site builder copies the Knowledge assets recursively to `site/knowledge/`.
- The site build generates `site/knowledge/toolkit-templates.zip` from the 27 current CSV templates. The Toolkit page links every individual CSV and the generated ZIP bundle.
- Print styles and browser print support allow HTML materials to be printed or saved to PDF through the user's browser.
- Adds an in-site release/change log. README and this readiness report describe the Knowledge area and the release gates.

## External references checked during preparation

The library links to publishers rather than re-hosting copyrighted files. It includes:

- UNDRR/WMO, *Global Status of Multi-Hazard Early Warning Systems 2026* (published 11 November 2026).
- UNDRR/CIMA Foundation, *Handbook on the Use of Risk Knowledge for Multi-Hazard Early Warning Systems* (2024).
- UNDRR, *Words into Action: Multi-hazard Early Warning Systems* and the UNDRR/WMO *Multi-Hazard Early Warning Systems Checklist*.
- WMO, Common Alerting Protocol resources and implementation guidance.
- FAO, Anticipatory Action resources and the FAO e-learning series on anticipatory action.
- FAO/GIEWS, *Country Brief – Iraq* (the page showed reference date 9 December 2026 when checked; the page is dynamic and should be rechecked whenever cited).
- World Bank Group, *Iraq Country Climate and Development Report* (2022).

Each external item is marked as a publisher reference, not as a partnership or endorsement. The library stores links and descriptions, not copies of third-party reports. Reuse permissions must be checked at the source before copying any file, image or course material.

## Local preview and build

The new Knowledge tab is available only on the review branch until PR #29 is merged. To preview it locally from the project root:

First time:

```bash
git fetch origin
git switch --track origin/feature/knowledge-publications-toolkit
python3 run.py --serve
```

Later runs:

```bash
git switch feature/knowledge-publications-toolkit
git pull --ff-only
python3 run.py --serve
```

Open `http://localhost:8000`, then select **المعرفة / Knowledge**. The portal itself is at `http://localhost:8000/knowledge/`. This is a local preview, not a public deployment. The same commands are documented in the project README.

## Build and verification

Run from the project root:

```bash
python3 -m unittest discover -s tests -v
python3 run.py
```

The test module `tests/test_knowledge_publication.py` validates:
- unique catalogue IDs and required Arabic/English metadata;
- local catalogue paths and HTTPS external references;
- internal links in Knowledge HTML files;
- parseable, non-empty CSV templates with headers;
- equality between Toolkit CSV download links and the actual CSV files;
- the presence of the Toolkit ZIP build rule and its download link;
- required Arabic and English guide assets;
- recursive site-copy configuration;
- presence of all catalogue filter controls and latest-updates controls.

The current GitHub Actions run for branch head `782e61cfa41841315a1348ca5a6950e30c2708dd` is [workflow run #49019351782](https://github.com/HusseinMishbak/iq-agews/actions/runs/49019351782). The frontend JavaScript syntax job has passed; Python unit tests for 3.10, 3.11 and 3.12 were still running at the time this report was updated. Do not mark CI fully green until all three complete successfully.

## Limitations and items still outstanding

- The authored documents are draft learning materials, not official government publications or approved operating procedures.
- No official thresholds, institutional data agreements, ministry feeds, funding arrangements, approval authority or formal issuing authority are implied.
- CAP messages generated by the prototype remain `Test` / `Restricted`; they must not be presented or distributed as official public warnings.
- The 27 CSV templates download locally and retain Arabic-first headers. They do not submit data to a central database or provide authentication, workflow approval, e-signatures or automated notifications.
- A separate A4 handoff package has been generated for the project owner: a 10-page Arabic user/operations guide (DOCX and PDF), an 8-page Arabic awareness/fact-sheet pack (DOCX and PDF), and an editable 28-sheet Excel workbook (one start/index sheet plus 27 template sheets). The DOCX/PDF files were rendered page-by-page for visual QA; PDF preflight reported no warnings; the workbook was re-imported and confirmed to contain 28 sheets with no formula errors. The files are available in the current ChatGPT conversation but are **not committed as binary repository assets or linked as website downloads**. The repository site's current downloadable formats are HTML and CSV/ZIP.
- Authentic screenshots from the actual Knowledge Centre have not yet been embedded. No mock screenshots were substituted.
- The connected browser previously showed the pre-PR baseline with four navigation tabs. It has not yet been rebuilt from this feature branch. Desktop Commander devices were offline during this pass, so live browser QA and screenshot capture from the project owner's machine remain outstanding. Use the local preview instructions above to build this branch before checking the new tab.
- The baseline `docs/STATUS.md` identifies an older generation commit. Regenerate it with `python3 status_report.py` from the exact release commit before quoting status numbers in published materials.

## Required review before release

1. Build the site from this branch and verify the Knowledge navigation and all 37 catalogue records in the generated `site/knowledge/` folder.
2. Confirm the current CI run passes on Python 3.10, 3.11 and 3.12, as well as frontend syntax.
3. Test the portal in Arabic and English on desktop and mobile; confirm horizontal navigation, filters, cards and internal links.
4. Open all 27 CSV templates in Excel/LibreOffice and confirm Arabic encoding, usable column widths and field instructions.
5. Capture real screenshots from the actual Knowledge Centre and incorporate them into the final user/operator guides.
6. Review Arabic and English terminology and actual user journeys with representative field users and technical specialists.
7. Regenerate and reconcile system-status figures and source metadata from the same commit/build.
8. Obtain written review/approval from the designated system owner and relevant competent authorities for any material intended to be official.
9. Confirm reuse licences and attribution for every third-party document, graphic, map and training resource.
10. Upload and link the separately generated DOCX/PDF/XLSX handoff files in the website after binary asset upload is arranged and the files are approved; keep the HTML/CSV versions as accessible web alternatives.
11. Merge to `main` and publish only after the above review and approval steps are complete.

## Main files

- `agews/assets/knowledge/index.html` – Knowledge landing page.
- `agews/assets/knowledge/catalog.json` – structured catalogue.
- `agews/assets/knowledge/knowledge.js`, `knowledge.css`, `document.js` – portal, layout and print logic.
- `agews/assets/knowledge/*.html` – guides, English companion documents, fact sheets, training, FAQ, glossary, changelog and external references.
- `agews/assets/knowledge/*.csv` – 27 editable Toolkit templates.
- `tests/test_knowledge_publication.py` – catalogue, link, template and integration tests.

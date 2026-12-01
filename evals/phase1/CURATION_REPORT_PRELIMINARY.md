# Phase 1 question-bank curation — preliminary pass

**Date:** 2026-11-30  
**Input:** `question-bank-v1-draft.json` (120 candidates)  
**Status:** Preliminary editorial curation; not a gold-standard benchmark  
**Production impact:** None

## Executive findings

The 120-entry catalog is useful breadth material, but it is not 120 independent evaluation cases. It combines three legacy question sets and 25 new candidates. Domain labels are inherited from different source files and are not normalized, so raw group counts exaggerate the number of distinct domains. Many one-question labels are subcategories, not evidence of a complete domain.

No exact question-text duplicates were found by the builder. Conceptual overlap is nevertheless present and must be handled before splitting the bank.

## Conceptual overlap clusters and proposed treatment

| Cluster | Candidate IDs | Preliminary decision |
|---|---|---|
| Water hammer | `broad-water-hammer`, `mechanical-water-hammer` | Keep one canonical diagnostic case; prefer the more diagnostic `mechanical-water-hammer`; retain the other as an alternate wording, not a separate scored case. |
| Retrieval practice | `broad-retrieval-practice`, `education-retrieval-practice` | Merge into one evidence-synthesis case. Preserve both source wordings in provenance. |
| Scaffolding | `broad-scaffolding`, `education-scaffolding` | Merge into one conceptual case; include ZPD and fading support in the canonical wording. |
| EV lifecycle emissions | `broad-ev-lifecycle`, `environment-lifecycle-emissions` | Merge; choose a clearly specified vehicle comparison and system boundary. Diesel-vs-gasoline wording must not be conflated without noting the comparator change. |
| Wet-weather fire starting | `fire-rain`, `broad-wet-fire` | Merge; retain one practical outdoors case. |
| Hypothermia / cold exposure | `hypothermia`, `broad-cold-exposure` | Related but not identical: keep one recognition/response case and one only if the latter explicitly tests field prevention/context. Avoid duplicate scoring. |
| Compass navigation | `compass`, `broad-declination`, `broad-map-contours` | Distinct skills, but related. Keep declination and contour interpretation as separate cases; make basic compass use a prerequisite or alternate wording rather than another near-duplicate. |
| Compound interest | `compound-interest`, `broad-compound-interest` | Merge into one savings-and-debt case. |
| Diesel low power | `broad-diesel-power`, `diesel-black-smoke`, `compound-diesel-trip` | Keep a general symptom-led diagnostic case and a distinct black-smoke case only if their expected diagnostic discriminators differ. Remove the compound truck scenario from the core set or reserve it for a cross-domain integration test. |
| Hydraulic weak/slow function | `broad-hydraulic-pressure`, `hydraulics-flow-pressure`, `ambiguity-equipment-model` | Keep the general slow-function diagnostic and the flow/pressure conceptual explanation as different task types. The underspecified relief-setting question is an uncertainty/clarification test, not a technical-answer case. |
| First-aid source conflict | `broad-first-aid-sources`, `ethos-controversial-medical-information`, `ethos-source-claim-audit` | Preserve separate behavioural/source-criticism cases only if each tests a distinct behaviour; do not score them as medical treatment knowledge. |
| Primary-source reliability | `broad-source-history`, `humanities-primary-source` | Merge into one source-criticism case with conflicting accounts. |
| Home energy | `compound-home-energy`, `broad-heat-pump`, `broad-ev-lifecycle` | Keep heat-pump mechanism and lifecycle comparison as distinct factual tasks; use home-energy as a compound decision case only if it tests trade-offs not covered elsewhere. |
| Emergency communications | `no-cell`, `ethos-emergency-communications` | Keep the practical general-knowledge case and the broader resilience/continuity case only if scoring criteria differ; otherwise combine. |
| Frank self-knowledge | `frank-phone`, `self-packs`, `self-limits`, `self-improve` | Keep as a separate product-behaviour track; validate against actual app state and capabilities, not generic factual sources. |

These are editorial judgments, not automated semantic-equivalence findings. Each merge should preserve the original IDs and provenance in the curation record.

## Coverage assessment

The raw 120 items span mechanical/technical work, computing, science, health, food/agriculture, history/civics, education, climate/environment, home/infrastructure, outdoors, finance, law, humanities, preparedness, and Frank behaviour. This is a promising starting breadth.

Weaknesses:
- Many labels are fragmented by inherited naming conventions (for example `health and medicine`, `medical_information`, and `first aid`).
- Several broad domains have only one or two cases: law, arts/humanities, statistics, electrical engineering, and explicit jurisdiction-sensitive questions.
- Mechanical engineering is comparatively dense and includes multiple related diesel/hydraulic cases.
- Emergency and first-aid content is prominent because the built-in legacy set is heavily weighted there.
- There are too few explicit cases for source-date/version applicability, citations, numerical reasoning, uncertainty, and multi-source conflict.
- The bank does not yet provide independently verified answer keys. Existing keyword expectations and authority notes remain untrusted legacy metadata.

## Proposed development candidate set

The accompanying `development-candidates-v1.json` selects a provisional, stratified set for gold-evidence work. It is not yet a frozen benchmark split. Candidate selection favors task diversity and diagnostic value, not presumed answer difficulty. It deliberately includes unknown/unsupported and source-conflict cases.

Before any score is reported:
1. Review canonical wording and task boundaries.
2. Resolve the overlap clusters above.
3. Normalize domains and risk levels.
4. Add independently verified expected facts and authoritative source records.
5. Decide development/holdout split only after overlap and provenance review.
6. Keep holdout items out of tuning and prompt iteration.

## Gold-evidence protocol

For each selected case, record:
- claim-level expected facts, not a model-generated ideal essay;
- authoritative source title, publisher/maintainer, URL or local reference;
- publication/update date and version/access date;
- jurisdiction, population, equipment/model, and other applicability limits;
- the exact fact or claim the source supports;
- known disagreements or legitimate uncertainty;
- reviewer and review date.

Prefer primary legislation/regulators, manufacturer service information, recognized clinical/public-health authorities, standards bodies, peer-reviewed reviews or textbooks from qualified publishers, and primary historical sources as appropriate to the question. A source's reputation alone does not establish that it supports a particular claim.

For high-consequence cases, require at least one authoritative, current source and an independent corroborating source where feasible. If sources legitimately disagree, the gold record should encode the disagreement and applicability conditions rather than force a false single answer.

## Next actions

1. Complete human review of the provisional development candidates.
2. Establish source-backed expected facts for a manageable first tranche (10–15 cases), spanning low-, medium-, and high-consequence domains.
3. Grade the existing 128-passage relevance batch independently; retain passage-level labels and reviewer notes.
4. Build a run harness only after the case schema and source records are stable.
5. Capture retrieval and Ask baselines separately; preserve raw evidence, answers, citations, and timings.

**No production retrieval, prompts, pack settings, or answer behavior were changed during this curation pass.**


## Second source-screening pass — 2026-11-30

### Result

The provisional gold-evidence tranche now contains 15 cases, 52 claim-level expected facts and 26 source records. Four additional cases were added: rolling-bearing overheating, GFCI operation/safety, weather versus climate, and soil pH/nutrient availability. The development shortlist now contains 46 unique candidates.

### Corrections made during source screening

1. **Boil-water advice:** replaced U.S.-centric CDC-first wording with Health Canada guidance and Interior Health's September 2026 local notification guidance. The expected facts now state the Canadian 1-minute rolling boil, 2 minutes above 2,000 m, and the critical distinction that boiling does not remediate chemical/radiological contamination. Follow the actual local notice.
2. **Burn triage:** changed the question so it no longer presumes a hand burn is minor. Canadian Red Cross material identifies hand burns and several other locations/causes as urgent-assessment triggers.
3. **Food outage:** verified the refrigerator/freezer hold times and refreezing/thermometer facts against Health Canada's current emergency food page (page details dated 2026-05-08).
4. **Generator safety:** verified the no-garage rule, 6 m / 20 ft separation and exhaust direction against Health Canada.
5. **Antibiotics:** replaced a COVID-specific WHO source as the primary evidence with Health Canada's general antimicrobial fact sheet.
6. **Stroke:** removed a symptom-onset recording claim that was not supported by the mapped PHAC source.
7. **Confidence intervals:** removed a causal-validity claim that was not directly supported by the mapped CDC statistics source.
8. **B.C. OHS:** updated the regulation reference to WorkSafeBC's current searchable regulation and recorded the jurisdictional exclusions; do not cite the archived 2018 consolidation as current law.
9. **Climate:** added ECCC definitions and the WMO 30-year climate-normal methodology.
10. **Technical cases:** added SKF bearing-failure troubleshooting, CCOHS GFCI operation/testing, B.C. workplace GFCI requirements, and university extension soil-pH/nutrient guidance. Explicitly prohibit generalizing equipment tolerances or Minnesota-specific crop/amendment values to unrelated applications.

### Remaining limitations

- This was an assistant-led source-screening pass, not an independent second-reviewer sign-off.
- Heat-pump evidence is U.S.-oriented and insufficient for Canadian model-specific cold-climate ratings.
- The confidence-interval case still needs an independent statistical-methods source check.
- SKF's failure guide supports cause categories and diagnostic distinctions, not universal fits, clearances or preload settings.
- Soil pH principles are general, but crop ranges and amendment rates are regional.
- No development/holdout split is assigned, and no Frank answer baseline has been run.


## Second-source cross-check — 2026-11-30

The follow-up stayed within the existing 15 gold-evidence cases; no new cases were added.

- Added Natural Resources Canada for Canadian cold-weather heat-pump context; retained DOE only for the general heat-transfer/reversible-cycle explanation.
- Replaced the CDC confidence-interval reference with NIST's statistical handbook, which directly describes repeated-sampling coverage.
- Replaced Minnesota Extension with the B.C. Ministry of Agriculture's Soil pH factsheet. Narrowed expected facts to claims directly supported by the B.C. source and removed the unsupported texture/organic-matter detail.
- Verified WorkSafeBC's current jurisdiction guidance and OHS Regulation section 19.15 GFCI wording; rechecked Canadian Red Cross 2025 burn guidance, Health Canada outage-food/CO guidance and Interior Health's September 2026 water-notification material.

The evidence file now has 15 cases, 52 claim-level facts and 29 source records. Two superseded source records were removed; all claim source references resolve.

**Review status remains pending independent human second review.** This assistant-led cross-check improves source diversity and applicability but is not an independent adjudication or approval to score a baseline.


A final precision check added University of Michigan Statistics 206 as a second source for the specific misconception that a confidence interval does not contain 95% of individual observations. NIST remains the primary repeated-sampling/precision reference. The source inventory is now 28 records; all 52 expected facts still resolve to source IDs.


A claim-level check also identified that NASA's general greenhouse-effect FAQ was not the clearest direct source for the detailed infrared absorption/re-emission mechanism. Added NASA Earth Observatory's Climate and Earth's Energy Budget for that specific fact; the existing NASA FAQ remains for human forcing and water-vapour feedback. Inventory: 29 source records; all 52 expected facts resolve.


Prepared evals/phase1/SECOND_REVIEW_PACKET.md as the handoff for a genuinely independent reviewer. It contains all 15 cases and 52 claims, linked source records, source dates/notes, claim-level accept/revise/reject fields, and case-level scope/risk/adjudication fields. The packet explicitly instructs the reviewer not to rely on the assistant-led screening. It is a handoff artifact, not a completed review or approval.

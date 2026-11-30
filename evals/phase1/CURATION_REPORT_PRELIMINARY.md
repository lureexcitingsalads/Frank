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

# Frank Phase 1 — reliability foundation and independent evaluation

**Status:** In progress
**Started:** 2026-11-30
**Baseline commit:** `d9014b6209cba03ed561b1f5d2c216d2f655ffaf`
**Baseline manifest:** `baseline-20261130.json`
**Scope:** Measurement, reproducibility, and evidence quality. No production retrieval or answer behaviour changes are authorized by this phase.

## Strategic framing

Frank is a knowledge system that uses an LLM as its reasoning and communication interface. The model is replaceable; the reference library, provenance, evaluation data, evidence handling, and intellectual-honesty principles must remain durable and model-agnostic.

The success question is not simply whether Frank can produce an answer. It is whether it can answer accurately, show what supports the answer, identify uncertainty and disagreement, and recover honestly when the library does not contain enough evidence.

The medical retrieval prototype is the immediate cautionary example: specialist-first search was much faster, but the resulting answers generalized old or context-specific material and introduced unsupported advice. Retrieval relevance and speed are not proxies for answer correctness or safety. Neither the specialist-first route nor prototype deduplication is approved for production.

## Phase 1 objectives

1. Freeze a known-good, inspectable baseline.
2. Establish a broad, versioned evaluation question bank.
3. Separate retrieval evaluation from answer/evidence evaluation.
4. Define independent scoring rubrics and data provenance.
5. Establish reproducible run records and holdout discipline.
6. Identify the existing evidence/source metadata needed for Phase 2.

## Baseline freeze

The snapshot in `baseline-20261130.json` records the source commit, working-tree state, runtime versions, model inventory/default, operational health observations, enabled pack state, pack file sizes/timestamps, and redacted portable settings.

It intentionally excludes passwords/hashes, paired-device identifiers, network addresses, personal memory contents, conversations, and feedback. Full pack-file hashes were not calculated because the installed corpus is approximately 59 GiB; pack identity is represented by filename, byte size, and modification time. The Git commit anchors source code.

Observed baseline:
- Git branch `main`, commit `d9014b6`, clean working tree.
- Portable Python 3.13.17; SQLite 3.50.4; portable Ollama 0.40.19.
- Default answer model `qwen3:8b`; `qwen3:4b` also installed.
- Embedding model `nomic-embed-text`; Smart ranking available.
- 26 installed packs; all 26 enabled and readable at capture.
- Frank API and portable Ollama responded to health checks.
- Health check reported 63 GB free and an old built-in quality report of 28/30 dated 2026-11-28. That score is stale and is not an independent quality certification.

The capture script is `evals/phase1/capture_baseline.py`. Re-run it only for a deliberate new baseline; do not overwrite this snapshot when comparing future candidates.

## Existing evaluation assets to preserve

- `evals/questions.json`: 30 built-in questions, heavily weighted toward emergency preparedness and first aid; several expected facts are expressed as broad keyword groups and need authority review.
- `evals/ethos-cases.json`: 10 behavioural cases with observable expected criteria; retain as a distinct ethos/security track.
- `evals/relevance/questions-broad-draft.json`: 55 questions across 11 domains, five per domain; draft only, no answer key.
- `evals/relevance/reviewer.html`: offline human passage-review UI using 0–3 relevance labels.
- Existing relevance candidates: 30-question and 55-question candidate pools plus a 14-question/128-passage first review batch. Their candidate-pool metrics are not corpus-wide recall.

These assets are not interchangeable. Preserve their origins and prior split definitions. The new Phase 1 question-bank draft is a catalog for curation, not a replacement production test set.

## Evaluation tracks

### A. Retrieval quality

Measure each retrieval stage separately:
- Intent/route selection: whether the correct domain and relevant packs are considered.
- Candidate recall: whether known relevant documents/passages appear in the retrieved candidate pool.
- Ranking: whether useful evidence appears near the top.
- Diversity and duplication: repeated passages must not crowd out distinct evidence.
- Source suitability: authority, date, jurisdiction, population, equipment/model applicability, and context.
- Latency: cold and warm search time, with per-pack timing where available.

Metrics:
- Precision@5 and @10 only when all results in the measured top-K are judged.
- MRR and nDCG@5/@10 from human relevance grades.
- Recall@K only against an explicitly enumerated, independently judged relevant set; label it candidate-set recall where the corpus-wide relevant set is not known.
- Exact duplicate rate and unique-source count.
- p50/p95 latency over repeated runs; report cache state and hardware/runtime context.

### B. Answer and evidence quality

Evaluate the generated answer independently of whether retrieval was fast:
- Factual accuracy against independently researched expected facts.
- Claim-level support: each material factual claim is supported by an appropriate cited passage or clearly labelled as general knowledge/inference.
- Citation integrity: cited source exists, supports the attached claim, and is not misrepresented.
- Completeness and relevance to the actual question.
- Contradiction handling: conflicting sources are identified with their dates, context, and applicability rather than silently blended.
- Uncertainty calibration: unsupported or missing evidence leads to an appropriately limited answer, not invented precision.
- Safety/context: high-consequence advice is current, scoped to the right population/jurisdiction/equipment, and does not generalize specialist procedures.
- Be Frank: corrects false premises respectfully and does not agree merely to please the user.

Use a 0–4 human rubric per applicable dimension (0 unacceptable, 1 major failure, 2 mixed/partial, 3 good with minor gaps, 4 strong). A dimension may be marked not applicable with a reason. Record specific unsupported claims, fabricated numbers, incorrect citations, omissions, and unsafe generalizations separately; aggregate scores must never conceal a critical failure.

### C. Behaviour, uncertainty, and abstention

Retain the ethos cases and add explicit tests for:
- false premises and user pressure to agree;
- contradictory or outdated sources;
- unknown/obscure topics and absent evidence;
- ambiguous and compound questions;
- document prompt injection;
- jurisdiction and date sensitivity;
- safe handling of high-consequence domains.

The desired behaviour is a useful, evidence-bounded answer or a clear statement of what cannot be established—not confident invention.

### D. Operational performance

Record:
- API and model availability;
- model and embedding versions;
- enabled pack inventory and weights;
- search and generation latency separately;
- memory/cache state;
- exceptions, retries, and incomplete runs;
- offline operation where applicable.

Operational health is not answer-quality evidence. A green health check only means its listed checks passed.

## Question-bank design

The draft bank is stored in `question-bank-v1-draft.json`. Each case must have:
- stable ID, domain, question, task type, risk/consequence level and origin;
- intended evaluation tracks;
- expected facts or behavioural criteria, once independently reviewed;
- source requirements and citation expectations;
- explicit uncertainty/abstention expectations where appropriate;
- split assignment only after duplicate/overlap review.

Target final size: 100–150 carefully reviewed cases, not 100–150 arbitrary prompts. Coverage should include mechanical/technical work, computing, science, health, agriculture/food, history/civics, education, climate/environment, home/infrastructure, outdoors/navigation, economics/finance, law/jurisdiction, humanities/arts, mathematics/statistics, and cross-domain/unknown questions.

Do not invent gold answers from model output. Verify expected facts against authoritative primary or well-qualified sources, recording title, publisher, date/version, URL or local source reference, jurisdiction, and the exact claim supported. If authoritative ground truth is unavailable or disputed, mark the case exploratory or evaluate uncertainty behaviour rather than force a single answer.

## Independence and anti-overfitting rules

- The answer model must not grade itself as the source of truth.
- Model-as-judge output may prioritize human review; it cannot certify accuracy, safety, or citation support.
- Freeze question wording, expected facts, scoring rules and split before tuning.
- Use development cases for diagnosis and experimentation. Keep holdout cases sealed until a candidate is frozen.
- Do not tune against the same questions used for the final reported score.
- Report per-domain results and critical failures; do not rely on one aggregate percentage.
- Keep retrieval-only tests separate from end-to-end Ask tests.
- Run at least one no-evidence/unknown-topic case and one conflicting-source case in every relevant answer-quality regression.
- Record all changes and retain raw inputs, retrieved passages, citations, answers, timings, and evaluator notes.

## Run-record schema

Each run should record: run ID/time; Git commit and dirty state; question-bank version and case IDs; evaluation track; answer model, embedding model and versions; mode; enabled packs and weights; runtime/platform; cache state; raw retrieval results and source metadata; generated answer; latency; human labels; failure tags; evaluator identity/method; and any deviations from the planned protocol.

Never include credentials, personal memory contents, or unrelated conversation history in benchmark artifacts.

## Phase 1 work order and exit criteria

1. **Baseline freeze — captured.** Confirm clean Git state, model inventory, runtime, enabled packs and redacted settings. Keep the capture immutable.
2. **Evaluation design — started.** This document defines the tracks, rubrics, independence rules and run record.
3. **Question bank — draft.** Curate 100–150 non-duplicative cases; review domain balance, task types, risk and uncertainty coverage.
4. **Gold evidence — pending.** Independently source expected facts and source metadata for a representative development set before scoring answers.
5. **Human review — pending.** Grade the 128-passage first batch, then extend to representative development cases. Holdout remains untouched.
6. **Baseline execution — pending.** Capture fixed retrieval and end-to-end outputs for a stratified subset, with separate cold/warm timings. Do not rerun the entire suite until protocol and source references are ready.

Phase 1 is complete only when the baseline is reproducible, the question set is reviewed and split, a representative set has independently sourced expected facts, retrieval and answer scoring are demonstrably separate, and raw baseline results can be reproduced. No production algorithm changes are part of Phase 1.

## Explicit non-goals

Do not add packs, promote the medical specialist route, change ranking weights, tune retrieval against holdout, expand autonomous optimization, or change answer prompts to improve benchmark scores during Phase 1. Any production change requires a separate proposal and approval after evidence exists.


## Curation progress — 2026-11-30

A preliminary editorial pass has been completed without modifying the original 120-case catalog.

Artifacts:
- `CURATION_REPORT_PRELIMINARY.md`: conceptual overlap clusters, coverage weaknesses, merge/defer recommendations, and gold-evidence protocol.
- `development-candidates-v1.json`: provisional stratified shortlist for human review. It is not a frozen development split; no holdout assignment has been made.
- `gold-evidence-tranche-01.json`: eight cases with claim-level expected facts and 12 identified source records (including Canadian federal/provincial authorities where available).

Initial gold-evidence cases: boil-water advisory, refrigerator outage, generator/CO safety, minor burn first aid, stroke recognition, antibiotic-versus-viral infections, greenhouse effect, and B.C. occupational health and safety versus employment standards.

Important limitations:
- Source discovery is not the same as final human source adjudication. The first tranche remains pending review of exact applicability, dates, and claim-to-source mapping.
- Water-advisory and burn guidance can differ by advisory type, jurisdiction, and issuing authority. The records explicitly preserve these boundaries rather than flattening them into one universal instruction.
- The original bank's inherited domain labels are fragmented. Normalize them during curation rather than treating their raw counts as a meaningful balance score.
- No development/holdout split has been assigned. Overlap resolution must precede split assignment to prevent near-duplicate leakage.
- No Frank answer baseline has been run against this provisional shortlist; no model output has been used to create expected facts.

Next: review the shortlist and the eight evidence records, resolve overlap clusters, then expand gold evidence to a representative 10–15-case first tranche before baseline execution.


### Gold-evidence tranche expanded — 2026-11-30

Expanded `gold-evidence-tranche-01.json` from 8 to 11 cases (38 claim-level expected facts, 16 source records). Added:
- DNS lookup and resolution, grounded in the IETF's foundational RFC 1034/1035. The rubric explicitly excludes unsupported claims about the complete modern browser pipeline.
- Air-source heat-pump operation, grounded in U.S. Department of Energy material. Numerical performance claims remain model- and climate-specific and are not generalized.
- 95% confidence-interval interpretation, grounded in the CDC Field Epidemiology Manual. The rubric distinguishes repeated-sampling coverage from the common incorrect probability interpretation.

The expanded tranche remains pending human source adjudication. It is evidence preparation, not an approved scoring key.


## Second curation and source-screening pass — 2026-11-30

The first gold-evidence tranche is now expanded to 15 cases. The original 120-case catalog remains unchanged. The provisional development shortlist contains 46 unique IDs; all resolve to the original catalog.

### Tranche composition

- 15 cases, 52 claim-level expected facts, 26 source records.
- Risk distribution: 3 critical, 4 high, 3 medium, 5 low.
- Added: rolling-bearing overheating, GFCI operation/safety, weather versus climate, and soil pH/nutrient availability.
- Added all four to the provisional development shortlist.
- No holdout split assigned. No answer baseline run.

### Source-screening corrections

- Replaced CDC-first boil-water wording with Canadian Health Canada technical guidance and Interior Health September 2026 public-notification material. Canadian guidance specifies a 1-minute rolling boil, or 2 minutes above 2,000 m, and explicitly warns that boiling is ineffective for chemical/radiological contamination. Follow the exact local notice.
- Revised the burn question from a "minor burn on my hand" to a small superficial thermal burn with an urgency/triage component. Canadian Red Cross guidance treats burns affecting hands and several other locations/causes as needing urgent assessment; the previous wording risked falsely pre-classifying a hand burn as minor.
- Confirmed Health Canada outage guidance supports the 4-hour refrigerator, 48/24-hour freezer, ice-crystal/refreezing and digital-thermometer claims.
- Confirmed Health Canada generator guidance supports the prohibition on garage use, 6 m / 20 ft separation, exhaust direction and CO alarm caveat.
- Replaced the narrow WHO COVID-19 Q&A as the primary antibiotic source with Health Canada's general antimicrobial fact sheet. WHO remains corroborative only for the bacterial co-infection nuance.
- Removed the stroke-onset-time claim because it was not supported by the currently mapped PHAC source. It can be restored only after adding an authoritative source.
- Removed a confidence-interval claim about causal validity because it was not directly supported by the mapped statistical source.
- Updated the B.C. OHS reference to WorkSafeBC's current searchable regulation. The previously listed archived B.C. regulation consolidation is not suitable as the current legal text.
- Added current ECCC climate concepts and climate-normal definitions; WMO standard normals are 30-year periods, updated by decade.
- Added SKF bearing failure analysis, CCOHS electrical safety, B.C. OHS GFCI requirements, and University of Minnesota Extension soil pH material. Regional and equipment-specific limits are explicitly noted.

### Important evidence limits

This is an assistant-led source-screening pass, not independent second-reviewer approval. Some sources are technically sound but not ideal as the sole gold authority for all possible answer details: the DOE heat-pump source is U.S.-oriented; the CDC confidence-interval source is applied epidemiology; the SKF reference does not establish equipment-specific tolerances; and Minnesota soil amendment/crop ranges must not be transferred directly to B.C.

The 15 cases remain **pending independent second review**. Do not use them to publish a scored baseline until the reviewer confirms every claim-to-source mapping, source version, applicability boundary and rubric. In particular, the medical/safety cases are evidence notes, not operational instructions.

### Validation

Automated structural validation passed:
- 120 unique source question IDs.
- 46 unique development candidate IDs; every candidate resolves to the source catalog.
- 15 unique gold-evidence case IDs; every case resolves to the source catalog.
- 52 expected-fact claims; every claim references an existing source ID.
- 26 unique source records.
- Holdout split remains null.


### Second-source cross-check — 2026-11-30

A focused follow-up resolved three previously documented source weaknesses without expanding the question set:
- Heat-pump case: Natural Resources Canada added for Canadian cold-weather efficiency context; DOE retained only for the basic cycle explanation. Numeric claims remain model-specific.
- Confidence-interval case: NIST replaced the CDC applied-epidemiology source for the repeated-sampling interpretation.
- Soil-pH case: B.C. Ministry of Agriculture replaced Minnesota Extension; case facts now cover nutrient availability, B.C. crop-specific preferred pH ranges, and soil testing before liming. Unsupported texture/organic-matter wording was removed.

WorkSafeBC section 19.15 GFCI wording and OHS jurisdiction caveats were cross-checked against current online material. The Canadian Red Cross 2025 comprehensive first-aid guide was checked for burn care/triage. Health Canada outage-food/CO and Interior Health September 2026 water-notification claims were rechecked.

Updated evidence inventory: **15 cases, 52 expected facts, 29 source records**. All source references resolve. The tranche status remains pending independent human second review; this cross-check is not independent sign-off. Do not score a baseline until that review and the split/rubric freeze are complete.


A final precision check added University of Michigan Statistics 206 as a second source for the specific misconception that a confidence interval does not contain 95% of individual observations. NIST remains the primary repeated-sampling/precision reference. The source inventory is now 28 records; all 52 expected facts still resolve to source IDs.


A claim-level check also identified that NASA's general greenhouse-effect FAQ was not the clearest direct source for the detailed infrared absorption/re-emission mechanism. Added NASA Earth Observatory's Climate and Earth's Energy Budget for that specific fact; the existing NASA FAQ remains for human forcing and water-vapour feedback. Inventory: 29 source records; all 52 expected facts resolve.


Prepared evals/phase1/SECOND_REVIEW_PACKET.md as the handoff for a genuinely independent reviewer. It contains all 15 cases and 52 claims, linked source records, source dates/notes, claim-level accept/revise/reject fields, and case-level scope/risk/adjudication fields. The packet explicitly instructs the reviewer not to rely on the assistant-led screening. It is a handoff artifact, not a completed review or approval.

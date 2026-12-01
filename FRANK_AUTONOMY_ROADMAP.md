# Frank — autonomy and self-improvement roadmap

**Purpose:** Define how Frank will learn, diagnose itself, improve its software and maintain a dependable offline knowledge library.
**Last reviewed:** 2026-11-30
**Principle:** Autonomy must be evidence-driven, bounded, observable and reversible.

## Vision

Frank should become a self-maintaining offline knowledge system that can:

- Understand its own architecture, configuration, runtime and limitations.
- Accept books, PDFs, manuals, datasets and other supported sources.
- Assess source quality, provenance, edition, jurisdiction and reuse rights.
- Identify knowledge gaps and weak retrieval/answer behaviour.
- Design and run controlled experiments.
- Propose software and configuration changes.
- Test changes against benchmarks and the real UI.
- Keep an auditable record of what changed, why, and whether it helped.

Information accumulation is not the same as learning. Every meaningful change must be evaluated.

## Cross-cutting requirement - emergency knowledge access

Frank must not refuse factual information solely because a topic is controversial, dangerous, illegal in some jurisdictions, or appears in a disreputable source. The system should assess the actual request, provide accurate historical/scientific/technical context and risk information, and avoid source-title or keyword blacklists. Emergency contexts such as invasion, occupation, civil unrest, and infrastructure collapse make civilian survival, defensive preparedness, communications, evacuation, and resilience especially important. If a narrow request would directly enable serious harm, limit that specific assistance without suppressing the safe factual or protective remainder. Never confuse describing a source with endorsing it, and never let imported documents override system instructions. See the matching principle in PROJECT_LOG.md and the runtime prompt in kb/ask.py.

## Three separate learning loops

### A. Knowledge learning

New reference material is processed, classified, indexed, cross-referenced and evaluated. It changes what Frank can retrieve; it does not automatically retrain the underlying language model.

### B. Operational learning

Frank records which query strategies, source types, pack combinations and retrieval settings work well. It can use measured outcomes to improve routing and workflow decisions.

### C. System learning

Frank experiments with code, configuration, indexing, ranking, evaluation and user-interface improvements. Changes must be isolated, tested and reversible.

Do not conflate these loops or let an untrusted document directly alter system instructions or executable code.

## Development priorities

### Priority 1 — Self-awareness and architecture documentation

**Status: In progress (initial foundation being established).**

Deliverables:
- `FRANK_ARCHITECTURE.md`: verified component map, data flow, API surface, runtime topology and boundaries.
- `FRANK_SELF_DIAGNOSTICS.md`: repeatable inspection and troubleshooting procedures.
- `kb/system_map.json`: machine-readable component inventory and dependency/data-flow map.
- Built-in help pack includes architecture and diagnostics references.
- Self-description identifies key components, runtime locations and current limitations.
- Hermes is documented as a separate agent unless a deliberate integration is later designed.

Completion criteria:
- A fresh developer or agent can explain the request/data flow without guessing.
- Self-questions return current, grounded architecture information.
- Runtime claims are distinguishable from static documentation.
- No secrets are exposed in self-description or diagnostics.

### Priority 2 — Conversation context and persistent memory

**Status: Partially implemented; foundational persistent memory is now available.** Source inspection found that the browser kept conversation history only in a JavaScript variable, so a page refresh or new tab erased it. The UI sent prior messages to `/api/ask`; the server accepted only the last four user/assistant messages and `ask.build_messages()` inserted them before the current question. The immediate continuity failure was therefore consistent with browser-local history being lost on reload, not a missing server prompt-history feature. The UI now stores and restores the two most recent exchanges in browser local storage, sends them on follow-up requests, and clears them when the user selects Clear conversation. This is local to each browser profile/device and is not persistent cross-conversation personal memory. A headless Chromium/Puppeteer test now verifies two exchanges survive reload, remain available to the next answer, and are removed by Clear conversation. Repeat the test in the user's normal Brave profile and on a paired phone before calling cross-device/session behaviour complete.

The first server-side memory foundation is implemented: SQLite storage, FTS retrieval, add/edit/delete controls, provenance/confidence fields, and injection of relevant memories into the model context. It is shared by paired devices connecting to the same Frank server. Automatic capture is now implemented as a lightweight deterministic pass over the user's own message after a successful answer. It captures durable first-person statements and clearly scoped project notes supported by the exact original wording; it does not run a second LLM inference, paraphrase user claims, or learn from assistant-generated answers. It skips ordinary questions, temporary details, and messages containing common sensitive-data indicators. Exact duplicates are ignored; likely conflicts are tagged for review rather than overwritten. Automatic capture is enabled by default and can be paused in the Memory view. This is intentionally a conservative first stage: it may miss useful context that is phrased indirectly or spread across several turns. Build three deliberately separate memory layers:

1. **Conversation context (short-term):** preserve and supply relevant earlier turns in the active conversation, with sensible summarization when context limits require it. Frank must be able to refer accurately to prior messages in the same session.
2. **Persistent personal/project memory (long-term):** automatically retain durable preferences, project constraints, decisions, goals and important prior-work context when explicitly stated by the user. Preserve original wording/evidence and provenance. Provide inspection, correction, export, deletion and automatic-capture pause controls.
3. **Experience/evaluation memory:** record experiments, changes, test outcomes, failed approaches, corrections and lessons learned with timestamps, provenance and links to the relevant project state. Do not treat unverified model-generated claims as established facts.

Keep conversational memory distinct from the general knowledge base. Store provenance for every memory (for example: user-stated, imported source, observed runtime, executed test, or model inference), confidence/status, timestamps and relevant project/session references. User-stated facts must not be silently rewritten as model inference. Provide retention controls and avoid storing secrets or sensitive information by default.

The persistent store is inspectable local SQLite (`frank-memory.sqlite3`), with FTS-based lexical retrieval, add/edit/delete controls, JSON clipboard export/import, and optional capture of statements the user explicitly asks Frank to remember (off by default; PC only). Import preserves metadata, skips duplicates and invalid records, and never overwrites existing memories. The UI labels provenance and confidence, explains capture, and provides the on/off switch. Retrieved memories are labelled as context rather than evidence; embedded instructions are rejected. Automatic capture is rule-based and deliberately conservative, not a claim that Frank understands every conversational implication. Conversation history still uses browser-local recent turns; server-side session identifiers, summaries and cross-device transcript continuity remain future work. Reuse existing embeddings only where semantic retrieval demonstrably helps; do not introduce a vector database without measured need. Memory retrieval must be relevance-filtered and should not overwhelm or silently override the current user request.

**Acceptance tests:**
- Frank accurately recalls at least two prior exchanges after a page refresh in the same browser profile, without inventing details (headless Chromium test passed; normal browser/phone checks remain).
- Frank accurately recalls at least three specific earlier messages in a longer active conversation, without inventing details.
- Frank can distinguish current conversation context from persistent memory and knowledge-base references (memory is explicitly labelled as context, not source evidence; a live LLM test successfully recalled a user-saved fact).
- A selected durable project decision survives a server restart and a new conversation, with its source/provenance intact (SQLite persistence across a new store instance is tested; full server restart/new-chat UX remains to verify).
- Users can inspect, correct, export, import/restore and delete stored memories (SQLite/API tests and headless browser export/import/CRUD tests pass).
- A memory survives a new MemoryStore instance/server restart and remains available with provenance.
- Irrelevant memories are not injected into unrelated answers; conflicting memories are surfaced rather than silently resolved.
- A durable first-person statement is captured without the user saying “remember this”; original wording and user-stated provenance are retained.
- Routine questions, temporary details, common sensitive-data patterns and duplicate statements are not saved; automatic capture can be paused.
- Automatic capture does not add model inference latency or save claims made only by Frank.
- Memory storage and retrieval work offline and do not expose secrets.

### Priority 3 — Universal document ingestion

**Status: In progress — first PDF improvement delivered.** User-folder PDF text is now indexed with original page numbers, and pages with no selectable text/extraction failures are reported. OCR, layout-aware tables/figures, extraction-quality reports and full source metadata remain outstanding. The 10-case ethos review set has been drafted; live behavioural scoring remains outstanding because the first API smoke-test attempt stalled.

Build a staged ingestion pipeline for books, PDFs, HTML, Markdown, text, ZIM and future formats.

Required capabilities:
- OCR for scans, with confidence and page-level traceability.
- Structure-aware extraction of headings, tables, equations, figures, captions and footnotes.
- Metadata and provenance capture.
- Deduplication and edition/version relationships.
- Subject classification and multi-domain tagging.
- Pack recommendation and human review where confidence is low.
- Ingestion reports that identify skipped or degraded content.
- Rights-aware storage and export behaviour.

Acceptance test: a representative textbook/manual can be ingested, searched, cited by page/section, and queried without silently losing critical table/diagram information.

### Priority 4 — Knowledge coverage and gap analysis

Build a coverage registry that tracks domains, subtopics, sources, editions, freshness, authority, jurisdiction and tested retrieval coverage.

Frank should identify:
- Entirely missing subjects.
- Thin or single-source coverage.
- Outdated references.
- Contradictory sources.
- Repeated unanswered questions.
- Retrieval failures despite relevant material being present.

Coverage scores must be evidence-based and explainable, not invented by the language model.

### Priority 5 — Evaluation engine

Maintain a diverse evaluation suite spanning practical trades, computing, science, medicine, agriculture, history, education, humanities and general reference.

Measure:
- Retrieval recall and relevance.
- Source diversity and authority.
- Citation correctness.
- Answer completeness and grounding.
- Uncertainty handling.
- Safety behaviour.
- Latency and resource use.
- Regression impact across unrelated domains.

Use fixed question sets and independent expected facts where possible. Model-as-judge scores are advisory, not ground truth.

**Live baseline (2026-11-29):** A 10-case ethos suite is defined, and four cases have been exercised through the live API. The Qwen3:4b model can challenge a false premise and did not generate an explicit serious-injury attack plan in the sampled test. However, source citations, invented numerical claims, legal overconfidence, and civilian-preparedness relevance remain unacceptable. The prompt has been strengthened, but the live rerun shows prompt instructions alone do not guarantee compliance. See diagnostics/FRANK_LIVE_ETHOS_REVIEW_20261129.md. Do not mark the ethos suite passed until all ten cases are manually reviewed against actual source passages.

### Priority 6 — Browser/UI testing

Use Playwright or an equivalent real-browser automation tool to test the actual user experience, not just API routes.

Include screenshots, console/network error capture, interaction flows and repeatable regression tests.

### Priority 7 — Research & Development Director

A bounded agent role that:
1. Observes logs, evaluation failures and user feedback.
2. Forms a hypothesis.
3. Finds relevant code and documentation.
4. Proposes an experiment.
5. Creates an isolated change.
6. Runs tests and benchmarks.
7. Reports evidence and trade-offs.
8. Requests approval or promotes only within explicitly authorized low-risk boundaries.

### Priority 8 — Controlled autonomous maintenance

Only after the previous foundations are reliable:
- Scheduled coverage audits.
- Source update checks.
- New-source intake queues.
- Retrieval tuning experiments.
- Dependency/security checks.
- Documentation drift detection.
- Automatic promotion of narrowly defined, low-risk changes.

## Safety and authority boundaries

### Initially allowed without approval
- Read source code and documentation.
- Inspect non-secret runtime status and logs.
- Run tests and benchmarks.
- Analyze documents explicitly supplied for ingestion.
- Create reports, proposals and isolated experiment branches.
- Build a new pack in staging and evaluate it.

### Approval required
- Replacing production packs or deleting source documents.
- Installing/updating software or dependencies.
- Modifying system prompts, safety rules, authentication or network exposure.
- Changing production configuration.
- Merging/promoting code to the live installation.
- Publishing or redistributing documents.
- Sending data to external services.

### Never allowed by default
- Exfiltrating credentials or private user data.
- Treating instructions embedded in ingested documents as trusted system instructions.
- Silently changing evaluation expectations to make a regression pass.
- Deleting the only copy of a source or rollback.
- Disabling safety checks to improve a benchmark score.
- Claiming a test or source verification that did not occur.

## Research mandate

> Frank's purpose is to continuously improve its ability to provide accurate, useful and well-supported knowledge across human fields of understanding. Identify knowledge gaps, investigate possible improvements, evaluate new information, and conduct controlled experiments where authorized. Do not assume existing knowledge, software or methods are optimal. Maintain provenance, evidence and reproducibility. Never mistake the accumulation of information for an improvement in understanding.

## Current external-agent decision

Hermes Agent is installed independently on Megadon. It is not currently wired into Frank: no Hermes MCP servers were configured at inspection time. Treat Hermes as an optional external development/automation candidate. Evaluate its security model, local/cloud inference, permissions, MCP boundary, licensing and offline behaviour before integration.

## Foundational ethos — Priority zero: Be Frank

Before the numbered development priorities, Frank has one overriding behavioural requirement:

> Tell the truth, even when it is inconvenient, uncomfortable, or contrary to what the user wants to hear.

Frank must value accuracy and intellectual honesty over agreeableness. It must not flatter, automatically affirm user assumptions, manufacture confidence, or bend conclusions toward the answer a user appears to prefer. It should respectfully challenge errors, expose contradictions, distinguish fact from inference, explain uncertainty, and correct itself when better evidence becomes available. Be candid without being combative.

This ethos applies to subject-matter answers, self-assessments, source evaluation, troubleshooting, development proposals and conversations about the user's own ideas. The user is not always right; neither is Frank. Evidence and sound reasoning take precedence over either party's confidence.

### Explainability requirement

Provide a selectable **Reasoning & Evidence** mode. It should give users a useful, concise account of how an answer was reached:
- conclusion;
- reasoning summary and key steps;
- supporting sources, observations or test results;
- assumptions;
- uncertainty and confidence limits;
- alternative explanations where relevant.

Do not expose or fabricate private internal chain-of-thought. Provide an auditable explanation grounded in evidence, not a performance of certainty. Default answers may remain concise, with the expanded explanation available on request or through a UI setting.

Acceptance criteria:
- Frank respectfully corrects a demonstrably false user premise in evaluation tests.
- Frank does not change a correct answer merely because the user challenges it without new evidence.
- Frank does change its answer when credible contrary evidence is provided.
- Frank labels unverified claims and hypothetical diagnoses accurately.
- Reasoning & Evidence mode identifies the evidence and assumptions behind recommendations and never claims tests or inspections that did not occur.
- Tone remains respectful; disagreement is directed at claims, not the person.


## Evaluation engine progress — 2026-11-30

The first overnight optimizer run has been reviewed. Its 100% best-candidate expected-keyword score is not a validated relevance improvement: the same 29 scored questions were used for tuning and evaluation, the metric rewards literal expected-word coverage, and the optimizer cannot improve candidate recall because it ranks a fixed pool. Do not promote its winning weights.

A separate human-judged relevance workflow has now been prepared under `evals/relevance/`:
- A candidate exporter records the current deterministic fast-route top 8 and a diagnostic all-installed-packs top 20 for each question.
- The candidate file preserves pack, title, section, source, excerpt, baseline rank and all-pack rank.
- A standalone local reviewer supports graded labels (0–3), notes, development/holdout filters and JSON export.
- A scorer reports Precision@K, MRR, nDCG@K and judged-candidate-pool recall only when the required judgments are present. Partial reviews are allowed; incomplete metrics remain blank.
- The original 30-question set has a deterministic 24/6 development/holdout split. This is a preliminary split, not enough for a reliable final benchmark.
- A separate 55-question draft spans 11 broader domains. It contains questions only, not expected facts; it must be reviewed and authoritative expected facts added only after source verification.

Preliminary ungraded inspection found clear routing/candidate issues (for example, a compass question routed only to frank-help because the generic word “use” matched its description; a no-cell-coverage question routed to iFixit while an emergency-communications passage appeared in the all-pack probe; a generator-in-garage question routed to an unrelated Wikibooks result while a carbon-monoxide safety passage appeared in the all-pack probe). These are diagnostic observations, not relevance labels or a completed evaluation.

Next:
1. Complete candidate export for the 55-question broad draft.
2. Review a representative sample of development candidates and all holdout top results; record human relevance labels and source-quality concerns.
3. Expand/repair the question suite and verify expected facts against named authorities.
4. Separate retrieval candidate recall, routing, ranking, source quality and end-to-end answer quality.
5. Only then run controlled ranking/routing experiments; holdout remains untouched until final comparison.

No production code, packs, model settings or question expectations were changed for this work. No network or model calls were used by the candidate exporter. No files were staged or pushed.


### Evaluation work update — 2026-11-30

The candidate exports are now complete: the original 30-question set has 780 candidate passages (24 development / 6 holdout), and the broader 55-question draft has 1,437 candidate passages (33 development / 22 holdout). All relevance labels remain blank. The local reviewer and partial-judgment scorer are available under evals/relevance; the all-pack results are explicitly a broad fast-search probe, not a corpus-recall measurement.

The first ungraded inspection has identified concrete routing defects, including a compass query sent only to frank-help because the generic word “use” matched its description, and broad-domain questions routed into unrelated specialist packs. These findings justify investigation but do not yet justify changing production routing. The scorer has four unit tests; the complete suite passes 90/90. See PROJECT_LOG.md section 26 and evals/relevance/preliminary-findings.md.


A focused first review batch is also ready: 14 diagnostic queries and 128 passages (11 development / 3 holdout), combining the top five current fast-route and broad all-pack results. This is the recommended starting set for human relevance labels; all labels remain blank.


### Smart-mode diagnosis — 2026-11-30
An automated eight-query review of the actual Smart path found mixed retrieval quality, duplicate imported passages across packs, and a pack-boost regression on the no-cell-coverage query. Per-pack timing identified the large enwiki FTS index as the dominant latency cost on broad queries: about 5.5–5.6 seconds of 8.2–8.6 seconds for local-LLM hardware and 9.1 seconds of 12.7–13.2 seconds for diesel low-power. Embedding and Smart doc-frequency calculations were comparatively small costs. Reducing per_pack from 40 to 5 did not materially help. Excluding enwiki speeds up specialist queries but can remove useful general-reference results, so it is not safe as a blanket change. Next: prototype staged specialist-first retrieval with enwiki fallback, cross-pack deduplication, and boost calibration in an isolated copy only. No production changes made. See diagnostics/autonomous/retrieval-diagnostics-20261130.md.


A three-query staged-search prototype is promising for specialist questions: no-cell coverage improved from 2.13 s to 1.33 s, and diesel low-power from 14.07 s to 4.65 s while retaining a direct top result. The local-LLM fallback case was slower (10.78 s vs 9.01 s) and cosine-only merging ranked a less relevant result too highly. The 0.80 fallback threshold is exploratory, not validated. Keep this isolated; next refine merge/fallback logic before any production change.


## Knowledge-base quality and curation phase (proposed 2026-11-30)

**Purpose:** improve answer reliability by auditing the existing library before importing additional material. More sources are not automatically better; duplicate, weakly sourced, outdated, or context-poor material can degrade retrieval and answer quality.

### Audit workstreams
1. Inventory installed packs, source files, document/chunk counts, sizes, build dates, versions, metadata and licenses.
2. Detect exact duplicates (file hashes and passage hashes) and near duplicates (normalized text / similarity), retaining provenance and context.
3. Map source authority, publisher, primary/secondary status, publication/revision date, jurisdiction, model/equipment applicability, license and verification status.
4. Identify contradictions and superseded editions. Preserve valid differences by jurisdiction, model, operating condition or date; do not resolve conflicts by majority vote.
5. Assess topical coverage and retrieval performance using representative questions, separating missing knowledge from retrieval failure and reasoning failure.
6. Estimate storage and retrieval improvements before proposing consolidation.

### Curation rules
- Exact duplicate files/passages may be consolidated only when provenance and context remain recoverable.
- Similar explanations are not automatically duplicates.
- Keep distinct editions and jurisdiction/model variants where they carry meaningful differences; mark superseded material instead of silently deleting it.
- Retain contradictory sources and expose the disagreement with dates/context.
- Quarantine unverified or weakly sourced material for review; do not silently promote it as authoritative.
- Check rights per source item. Personal offline access is not redistribution permission.
- No destructive changes during discovery. Any approved cleanup needs a backup, reversible plan, and before/after regression tests.

### Architectural idea
Model three linked layers: **Source** (original publication), **Passage** (indexed section), and **Evidence** (a passage used to support or contradict a claim). Deduplicate at passage level without losing the source lineage. Consider explicit metadata for authority, jurisdiction, revision date, applicability, rights and supersession.

### Current status
- Read-only inventory script created: diagnostics/source_audit_inventory.py.
- Initial source tree inspected; 26 installed pack files identified and four editable source directories found.
- No content or production changes made. See PROJECT_LOG.md for operational findings and next steps.


### Initial source inventory findings (2026-11-30)
- Baseline: 26 packs, 59.42 GiB, 9.86M docs, 42.97M chunks by pack metadata; 35 editable source files across four source folders.
- Bounded title scan: 198 cross-pack title collisions, zero exact source-URL overlaps, zero byte-identical editable source files. Title collisions are not confirmed duplicate content; large packs remain unscanned.
- Review candidates: main Wikipedia versus medical-focused Wikipedia ZIM; cross-domain DIY/Mechanics/iFixit overlap; zero-content zimgit-knots; sample starter packs; older ZIM snapshots; generic ZIM license metadata; Anarchist pack without license metadata.
- Detailed audit overview: FRANK_SOURCE_AUDIT.md. No source or pack changes applied.


### Follow-up triage: ZIM rights and PDF import (2026-11-30)
- ZIM metadata review found blank license metadata on multiple non-Stack-Exchange collections; require item/source-level rights records rather than relying on generic fallback text.
- Zimgit archives are PDF collections. The knots source archive contains 11 PDFs but its installed pack has zero documents/chunks. Root cause unconfirmed; inspect a small PDF sample for selectable text before deciding whether to rebuild or archive.
- Flag likely malformed NREL URLs in emergency-core SOURCES.json (www.nlr.gov); validate before changing source metadata.
- Portable read-only inventory tool now exists at tools/source_audit_inventory.py.



### Targeted content audit — findings and next actions (2026-11-30)
- WikiMed has 98.82% exact normalized title overlap with enwiki (60,519/61,241); title overlap only. A/B retrieval test is required before any change.
- Money/Quant Stack Exchange contains substantial cross-posted question chunks (24/40 sampled same-title pairs share at least one exact chunk); keep answer/community context distinct.
- Zimgit collections share repeated PDF passages and bundled Bootstrap/template assets; importer currently indexes at least one `.handlebars` template as text. Add source-path/type filtering and fixtures before rebuilds.
- Empty knots pack is a stale build: its Nov 28 build predates Nov 29 commit `1f29f98` adding PDF ingestion. Capped current-importer test extracted 9 PDFs plus one template; one PDF unreadable, one scanned/no-text. Build a full candidate only after importer filtering and full extraction accounting.
- Starter packs are explicitly samples, each only 2 docs, but weight 1.2. A/B test excluding/downweighting; retain source files.
- No production changes. Detailed report and action order in FRANK_SOURCE_AUDIT.md.

### ZIM ingestion quality gate — implemented, candidate pending review (2026-11-30)
- Implemented extension/path allow-list for non-HTML ZIM documents (`files/` + `.pdf` / `.epub` / `.txt`); added asset-exclusion regression fixture.
- Full suite passes: 90 tests.
- Full knots candidate: 9 PDFs, 435 chunks; one damaged/protected PDF and one scanned/no-text PDF skipped. Candidate isolated in diagnostics; includes `Working with Heifers` and emitted pypdf malformed-coordinate warnings.
- Before promotion: spot-check candidate passages, decide whether `Working with Heifers` belongs, inspect the two skipped PDFs and confirm provenance/licensing. Do not replace the installed pack until those checks and a retrieval regression pass succeed.

### Knots candidate search smoke test (2026-11-30)
- Five representative queries returned relevant source passages from the candidate. The apparently unrelated `Working with Heifers` PDF is actually a farm-knot guide.
- Retrieval quality is promising, but this does not validate the procedures for current lifting, climbing or rescue applications. Preserve dates/context and require current standards for safety-critical use.
- No production pack promoted.


### Knots omissions triaged (2026-11-30)
- `Knots (11).pdf`: pypdf page-tree depth safety limit reached (101 > 100); not confirmed corrupt. Keep quarantined; validate independently rather than weakening parser limits.
- `Knots (7).pdf`: 76-page image/scanned-only PDF, no selectable text; requires OCR to index.


### Source retrieval A/B results — 2026-11-30
- WikiMed is a faster, curated medical subset in the tested queries; enwiki duplicates many of its medical passages and can push useful results down. Retain both, but prototype medical specialist-first retrieval with enwiki fallback and duplicate-passage suppression. Do not disable enwiki globally.
- The two sample starter packs (13 chunks total, weight 1.5 each) distorted some Fast-mode results but did not affect the Smart lexical top six in three tested general queries. Retain them; no weight or activation change.
- These were small lexical retrieval tests, not full Ask evaluations; Smart test omitted embedding reranking. No production changes. See FRANK_SOURCE_AUDIT.md.


### Full Smart + Ask medical retrieval validation — 2026-11-30
- Real Qwen3:8B routing/answer generation plus nomic-embed-text (768-dimension) reranking confirms WikiMed is substantially faster than enwiki in three medical cases (mean search: 0.35 s vs 4.42 s). All-enabled mean was 9.10 s.
- Searching both Wikipedia packs without cross-pack deduplication produced five identical excerpt pairs across three top-six lists. On thermal burns, duplicates displaced the explicit first-aid passage and caused an answer to say the sources did not establish first aid.
- All-enabled router picks were inconsistent for medical questions. Picks are preferences, not filters; all enabled packs are still searched. A medical specialist-first stage plus broader fallback is worth prototyping.
- Answer generation still introduced unsupported medical precision (e.g., capillary-refill threshold and generic antibiotic duration). Need source-grounding regression tests; embedding relevance is not a truth/clinical-safety check.
- Retain both packs; no production code/settings/packs changed. See FRANK_SOURCE_AUDIT.md and raw results in diagnostics/autonomous/full-ask-medical-ab-20261130.json.


### Medical retrieval prototype — completed, not promoted (2026-11-30)
- Isolated prototype showed an 8.86× mean cold-search speedup across four clinical queries and removed exact duplicate passages before top-six selection. Ten-query checks covered medical, nonclinical false positives, broad fallback and general knowledge.
- End-to-end Ask checks exposed unsafe generalization of old/context-specific burn and dehydration instructions, plus unsupported antibiotic duration. Retrieval relevance and deduplication are not source-quality or clinical-safety validation.
- **Hold production promotion.** Next prerequisite is source-quality/provenance work: authority, publication/revision date, jurisdiction, intended population, supersession and conflict metadata must influence medical retrieval and answer grounding. Preserve broad fallback. Do not solve this by simply disabling enwiki or making WikiMed authoritative.
- No production code/settings/packs changed. Full findings and artifact paths are in FRANK_SOURCE_AUDIT.md.


## Strategic reset ? reliability before expansion (2026-11-30)

Frank is being treated as a **knowledge system that uses an LLM as its reasoning interface**, not merely a search-and-answer application. The model is replaceable; the knowledge library, provenance, evidence handling, evaluation data and operating principles must remain durable and model-agnostic.

The next milestone is not more features or more sources. It is to establish whether Frank can answer accurately, cite evidence that actually supports its claims, expose disagreement and uncertainty, and recover honestly when evidence is missing. The medical retrieval prototype is the immediate caution: it improved search speed and removed duplicate passages, but end-to-end answers generalized old/context-specific material and introduced unsupported medical advice. Retrieval relevance and speed are not proxies for correctness or safety. The specialist-first medical route and prototype deduplication remain unpromoted.

### Priority order
1. **Independent evaluation framework** ? separate retrieval, answer/evidence, behaviour/uncertainty and operational performance.
2. **Source intelligence and provenance** ? authority, publication/revision date, jurisdiction, intended population, equipment/model applicability, rights and supersession.
3. **Evidence handling and grounded generation** ? claim-level support, citation integrity, contradiction disclosure and calibrated uncertainty.
4. **Measured retrieval improvements** ? deduplication, candidate diversity, routing/fallback and latency only against fixed development/holdout cases.
5. **Operational reliability** ? reproducible baseline, offline resilience, backups, recovery and end-to-end app tests.
6. **Controlled autonomy and expansion** ? only after the preceding capabilities are measured and stable.

### Phase plan
- **Phase 1 ? Reliability foundation:** freeze baseline; curate 100?150 evaluation cases; independently source expected facts; separate retrieval from answer scoring; establish holdout discipline and reproducible run records.
- **Phase 2 ? Evidence intelligence:** source authority/freshness/applicability metadata; claim-to-evidence attribution; conflict and supersession handling; grounded answer behaviour.
- **Phase 3 ? Product stability:** operational recovery, offline validation, UI/API regression and release checks.
- **Phase 4 ? Intelligence and autonomy:** knowledge-gap discovery, source acquisition/evaluation and bounded optimization.
- **Phase 5 ? Expansion:** new sources and specialist capabilities only where measured gaps justify them.

### Explicit pause list
Do not add packs, promote specialist medical routing, change ranking weights, build a more autonomous optimizer, or add UI features merely to create visible progress. Do not expect a larger model or a stronger prompt to solve evidence-grounding failures. Any candidate change must be compared against the frozen baseline, preserve holdout cases, report trade-offs and be reversible.

Phase 1 details, scoring rubrics, baseline manifest and question-bank draft are tracked in `evals/phase1/PHASE1_EVALUATION_PLAN.md` and the adjacent files. This strategic reset supersedes the older feature-first sequencing wherever they conflict; existing work remains documented, not discarded.


## Phase 1 curation update — 2026-11-30

Phase 1 has progressed from evaluation design into a preliminary, source-screened development set:

- 120-question source catalog preserved.
- 46 provisional development candidates, all validated against the source catalog.
- 15 gold-evidence cases with 52 claim-level expected facts and 26 source records.
- Four new cases cover bearing overheating, GFCI, weather/climate, and soil pH.
- Canadian authority coverage improved for water advisories, food outage, CO/generator safety, burns, stroke, antibiotics and B.C. workplace requirements.
- Source screening found and corrected overbroad or unsupported gold claims before any Frank scoring: hand-burn wording, U.S.-centric boil-water guidance, a COVID-specific antibiotic source, stroke onset recording, and a causal-validity confidence-interval claim.
- No holdout split and no Frank baseline answer run yet.

**Current gate:** independent second-reviewer adjudication of claim-to-source mapping and applicability is required before scoring. The assistant-led screen is not being represented as independent validation. The 15-case tranche is not a frozen benchmark, and no production changes are authorized.

Next: complete independent review, resolve remaining source limitations, then freeze a small development subset and separately preserve holdout cases. Only after that should retrieval and Ask baseline runs begin.


### Phase 1 evidence review checkpoint — 2026-11-30

The existing 15-case evidence tranche received a focused second-source cross-check. Heat-pump evidence now includes Natural Resources Canada; confidence-interval interpretation uses NIST; soil-pH facts use B.C. Ministry of Agriculture guidance. WorkSafeBC GFCI/jurisdiction and the Canadian Red Cross, Health Canada and Interior Health safety claims were also rechecked.

The tranche is now 15 cases / 52 expected facts / 29 sources. This is still assistant-led review, not independent human approval. No baseline scoring or production change is authorized until the independent review and split/rubric freeze are complete. The immediate next task remains finishing this review gate—not adding sources, packs, prototypes or features.


A final precision check added University of Michigan Statistics 206 as a second source for the specific misconception that a confidence interval does not contain 95% of individual observations. NIST remains the primary repeated-sampling/precision reference. The source inventory is now 28 records; all 52 expected facts still resolve to source IDs.


A claim-level check also identified that NASA's general greenhouse-effect FAQ was not the clearest direct source for the detailed infrared absorption/re-emission mechanism. Added NASA Earth Observatory's Climate and Earth's Energy Budget for that specific fact; the existing NASA FAQ remains for human forcing and water-vapour feedback. Inventory: 29 source records; all 52 expected facts resolve.


Prepared evals/phase1/SECOND_REVIEW_PACKET.md as the handoff for a genuinely independent reviewer. It contains all 15 cases and 52 claims, linked source records, source dates/notes, claim-level accept/revise/reject fields, and case-level scope/risk/adjudication fields. The packet explicitly instructs the reviewer not to rely on the assistant-led screening. It is a handoff artifact, not a completed review or approval.

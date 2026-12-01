# Frank Knowledge Base Source Audit

**Audit opened:** 2026-11-30
**Current phase:** Initial inventory and risk triage
**Mode:** Read-only discovery

## Purpose

Audit the existing library before importing additional sources. The objective is to improve answer reliability, retrieval precision, provenance, maintainability and storage efficiency without losing useful information.

## Baseline inventory

| Measure | Result |
|---|---:|
| Installed knowledge packs | 26 |
| Installed pack storage | 59.42 GiB |
| Documents (pack metadata) | 9,860,850 |
| Chunks/passages (pack metadata) | 42,970,264 |
| Editable source files in packs-src | 35 |
| Editable source directories | 4 |
| Cross-pack repeated-title candidates in scanned packs | 198 |
| Exact source-URL overlaps in scanned packs | 0 |
| Byte-identical editable source files | 0 |

Counts above come from each pack's stored metadata, not a full recount of every SQLite row. The first audit pass scanned document titles and source URLs only in packs with no more than 100,000 documents. Larger packs were deferred to keep the operation bounded.

Detailed machine-readable and human-readable inventory:
- Local report: `diagnostics/source-audit-20261130/inventory.md`
- Local data: `diagnostics/source-audit-20261130/inventory.json`
- Reproducible script: `diagnostics/source_audit_inventory.py`

## Initial observations and review candidates

### 1. Repeated coverage across packs

The 198 title collisions include examples spanning DIY Stack Exchange and Mechanics Stack Exchange, DIY and iFixit, and Wikipedia-derived material and other reference packs. Examples include alternator checks, electrical issues, mower faults, ceiling-fan repairs, washing machines, and medical terms.

These are not confirmed duplicate passages. Different questions with the same title may have different answers, dates, models, safety context and value. No automatic deletion or merging is justified by title similarity alone.

### 2. Broad encyclopedic coverage

The English Wikipedia pack alone occupies 38.52 GiB and contains about 6.8 million documents / 29.7 million chunks. Additional Wikipedia-derived packs include a medical-focused ZIM (0.71 GiB), Simple English Wikipedia (0.56 GiB), Wikibooks (1.35 GiB), Wikisource (12.21 GiB), Wikiciv and Wikispecies.

Potential overlap between the main English Wikipedia pack and the medical-focused Wikipedia ZIM should be assessed at article/passage level. The ZIM may also retain value for original page display and offline media. Wikisource, Wikibooks and Wikispecies are distinct collections and should not be treated as duplicates of Wikipedia merely because they share Wikimedia infrastructure.

### 3. Empty installed pack

`zimgit-knots` reports zero documents and zero chunks despite an installed pack file and a corresponding source ZIM archive. Determine whether the source itself is empty, the importer failed to extract content, or the pack is a stale/failed artifact. Do not remove it until the cause and any rebuild path are known.

### 4. Sample packs

The manifests for `mechanical-starter` and `programming-starter` explicitly describe their contents as sample packs and say they can be deleted or used as examples. Confirm whether they are still useful to Frank before proposing removal. Their installed content is very small (2 documents each).

### 5. Provenance and licensing

- `emergency-core` has relatively strong item-level provenance in `SOURCES.json`: publisher, title, URL, rights status and notes. It contains related Canadian outage/CO guidance, WHO/WEDC notes, NREL/USAID solar material and Frank-authored syntheses. Review for overlap and rights, but do not collapse valid procedural distinctions.
- Stack Exchange packs identify CC BY-SA and contributor attribution in pack metadata.
- Several ZIM-derived packs only say â€œsee the ZIM's source siteâ€; this is insufficient as an audit-ready license record. Record the exact source collection and applicable license/attribution requirements.
- `Anarchist` has no license metadata in the installed pack. Its source PDF should remain excluded from redistribution unless rights are established. Local retention and redistribution are separate questions.
- Government and international-organization material in emergency-core has mixed reuse terms. The item-level rights status should be resolved before any redistribution or publication.

### 6. Age and version review

The installed pack metadata shows several older snapshots, notably iFixit (2025-12), Wikiciv (2025-11), food preparation (2025-04), knots (2024-08), medicine (2024-08) and post-disaster (2024-05). Age alone does not make a source wrong; prioritize review based on whether facts, procedures, standards or laws change over time.

The Stack Exchange snapshots are mostly dated 2026-10. The main English Wikipedia dump is dated 2026-10-01. Several pack metadata version fields are filenames or dates rather than semantic versions; standardize what â€œversionâ€ means.

## Curation principles

1. Do not treat title similarity as proof of duplicate content.
2. Deduplicate exact repeated passages only when source lineage and context remain recoverable.
3. Keep distinct editions, jurisdictions, equipment models and operating conditions where differences matter.
4. Preserve conflicting evidence and expose the disagreement with dates and context; do not resolve by majority vote.
5. Mark superseded material rather than silently erasing it.
6. Track publisher, original URL, publication/revision date, retrieval date, jurisdiction, applicability, license and attribution requirements.
7. Quarantine weakly sourced or rights-unclear material for review rather than silently presenting it as authoritative.
8. Require backup, reversible change plan and before/after retrieval regression tests before any pack is modified.

## Proposed evidence architecture

Keep three linked concepts separate:

- **Source:** the original publication or document.
- **Passage:** the indexed section extracted from that source.
- **Evidence:** a passage used to support or contradict a particular claim.

This allows duplicate retrieval passages to be consolidated without losing source provenance, and lets Frank report when several sources agree or disagree.

## Next bounded steps

1. Investigate the zero-content knots pack and the two sample packs.
2. Review ZIM provenance/license metadata and source dates; reconcile it with installed pack metadata.
3. Inspect a small, representative set of cross-pack title collisions to estimate true passage overlap.
4. Run targeted exact-passage checks on smaller/high-overlap packs before considering a corpus-wide hash scan.
5. Build a source authority/temporal classification and topic-coverage matrix.
6. Create proposed curation actions with risk, expected benefit, backup path and regression tests. No changes are applied without a separate approval/release step.

## Changes made during this audit

- Created the read-only inventory script and local inventory outputs.
- Added the audit scope, curation principles and evidence architecture proposal to `PROJECT_LOG.md` and `FRANK_AUTONOMY_ROADMAP.md`.
- No knowledge pack, source document, database, index, setting, model or production retrieval behaviour has been modified.
- No audit changes have been committed or pushed yet.


## Follow-up source-container inspection

### ZIM metadata and collection type

The local ZIM archive metadata was inspected directly with libzim. There are 19 local ZIM archives. Stack Exchange archives identify `CC-BY-SA` in their ZIM metadata; several other collections leave the License metadata blank. The installed pack's generic fallback text (â€œsee the ZIM's source siteâ€) is not an adequate rights record by itself.

Collections needing explicit rights review include iFixit, Restarters, Rabbitwaves, WikiCiv, Wikispecies and the Zimgit collections. Wikimedia-derived packs are assigned CC BY-SA by Frank's Wikimedia profile logic, but item-level third-party material and attribution requirements still warrant review. Wikisource's description says it is a public-domain text library, but item-level rights should not be inferred solely from the collection description.

### Zimgit PDF collections and empty knots pack

The four Zimgit archives are Nautilus-style PDF collections, not ordinary HTML websites. Their metadata shows:

| Collection | Date | PDF entries | Installed docs | Installed chunks |
|---|---|---:|---:|---:|
| Food for Preppers | 2025-04-11 | 17 | 28 | 2,038 |
| A Library of Knots | 2024-08-29 | 11 | 0 | 0 |
| Medical Library | 2024-08-29 | 12 | 25 | 4,885 |
| Post Disaster Resource Library | 2024-05-25 | 108 | 114 | 15,927 |

The knots archive is not empty: it contains 822 ZIM entries including 11 PDF files. The installed `zimgit-knots` pack has zero documents and chunks. The historical build log says no pages were kept and records a zero-size build; it references the old `S:\OLLM\OffLM\packs` output path. Root cause is not yet established. Possibilities include non-extractable/scanned PDFs, an older importer path that did not handle PDF collections, or a build/import failure. A full PDF text-extraction pass was started but stopped because it was producing noisy font warnings and taking longer than this bounded audit step. Do not delete or rebuild until a focused sample confirms extractability and expected behaviour.

### Source metadata validation flag

The emergency-core `SOURCES.json` records three NREL PDF URLs as `www.nlr.gov` (missing the â€œeâ€ in the familiar NREL domain). Treat these as likely URL transcription errors and validate them before relying on the links; no source manifest was changed.

### Reproducibility

A portable copy of the read-only inventory utility was added at `tools/source_audit_inventory.py`; its project root is derived from the script location. It passed Python bytecode compilation. Detailed diagnostics remain in the locally ignored diagnostics directory.



## Targeted content-level audit — 2026-11-30

### WikiMed versus the full English Wikipedia dump

The installed pack named `enwikipedia-zim` is specifically **WikiMed Medical Encyclopedia**, sourced from `wikipedia_en_medicine_maxi_2026-10.zim` (61,243 documents, 451,779 chunks). It is not a second general-purpose Wikipedia snapshot.

A bounded SQLite title join compared all 61,241 distinct lower-case WikiMed titles with the 6,805,225-document `enwiki` pack. **60,519 WikiMed titles also occur in enwiki (98.82%)**. This is a strong duplicate-coverage signal, but title identity does not establish passage identity or equivalent editorial content. WikiMed may still be useful as a curated medical-only subset, and its ZIM source may preserve media/page structure not represented by the enwiki text dump.

**Recommendation:** do not delete WikiMed. Test retrieval on medical queries with both packs enabled, then with each source independently, measuring answer-relevant passages, ranking, and latency. If enwiki already supplies equivalent medical text and WikiMed adds no retrieval benefit, consider retaining WikiMed as an optional curated collection rather than default search input. Keep it available for offline browsing if its media/page experience is valuable.

### Stack Exchange cross-posts and same-title candidates

A targeted exact normalized chunk-hash comparison was run only within same-title document pairs:

- Money Stack Exchange vs Quant Stack Exchange: 40 shared title keys; 24 of 40 document pairs contained at least one identical normalized chunk. Sample titles include municipal revenue bonds, CDOs before the 2007 crisis, trading costs and market timing. This is consistent with questions cross-posted between communities. Identical question chunks do not mean identical answers; preserve both communities and their separate answers/metadata.
- DIY Stack Exchange vs Mechanics Stack Exchange: 11 shared title keys; 2 of 12 document-pair comparisons had an identical chunk. Examples include a weed-whacker question and a head-rest ratchet identification question. Treat as cross-post candidates, not pack-level duplicates.
- DIY Stack Exchange vs iFixit: 4 shared title keys; no exact normalized chunk overlap in the sampled pairs. Similar titles represent different content types.

### Zimgit collections: repeated PDF content and irrelevant web assets

Same-title chunk-hash checks found:

- Food for Preppers vs Post Disaster Resource Library: 17/17 same-title document pairs had at least one identical normalized chunk. The shared set includes repeated PDF material and bundled Bootstrap source-map/assets.
- Medical Library vs Post Disaster Resource Library: 17/17 same-title pairs had at least one identical normalized chunk, including the same `Knots (1).pdf` / “Encyclopedia of Knots” material and a wilderness-medicine PDF, plus bundled web assets.
- Food for Preppers vs Medical Library: 12/12 shared title pairs had exact chunk overlap; these are predominantly repeated web-framework assets.

The ZIM importer currently indexes some non-reference assets as documents. In the knots test pack, `display_rows.handlebars` was indexed as a text document. Shared Bootstrap `.map` files and templates are also appearing as repeated titles/chunks. These files are retrieval noise, not useful offline knowledge.

**Recommendation:** improve the importer’s inclusion rules for Nautilus/PDF collections so it indexes actual documents under `files/` (PDF/EPUB/TXT as applicable) and excludes templates, JavaScript/CSS source maps, bundled assets and other implementation files. Add fixture tests for both allowed document types and rejected assets before rebuilding any collection. Exact duplicate PDFs across collections should be represented once in the searchable index only if the original collection/source provenance remains attached; otherwise keep both and suppress duplicate retrieval results rather than deleting source files.

### Knots pack root cause: confirmed stale build, not empty source

The knots ZIM archive contains 11 PDFs. Its installed empty pack was built on 2026-11-28, according to the historical build log. Git history shows the PDF/EPUB/text ingestion feature was added to `kb/zim.py` in commit `1f29f98` on 2026-11-29. The current importer therefore post-dates the failed/empty build.

A **10-document test build into the ignored diagnostics folder only** used the current importer, with one worker and a 10-document cap. It produced a temporary 851,968-byte pack containing 9 PDFs and 1 non-document template, with 436 chunks. The importer reported one damaged/protected PDF and one scanned/no-text PDF. Several PDFs emitted malformed-coordinate warnings from pypdf but still yielded selectable text. This confirms the current importer can extract most of the knots archive; it does not prove the full collection will produce only those 9 searchable PDFs, because the test was capped at 10 indexed documents.

**Recommendation:** treat `zimgit-knots.kbpack` as a stale failed build candidate. Before rebuilding, fix/test the importer asset filter, run a bounded complete count-only extraction pass to inventory every PDF outcome, then build to a separate candidate pack and compare document titles/chunk counts. Keep the existing empty pack untouched until the candidate passes validation and rollback is ready.

### Sample packs

The two starter packs contain only 2 documents each (7 mechanical chunks; 6 programming chunks), and both manifests explicitly label them as samples. Both have weight 1.2. The material is concise and generally useful as onboarding/example content, but it is not a substitute for sourced technical references and its elevated weight could make sample text disproportionately influential in retrieval.

**Recommendation:** test the effect of excluding or lowering the weight of these packs against the retrieval regression set. Prefer disabling them from default search while retaining the files as examples, if no regression occurs. Do not delete them.

### Audit limits

- The WikiMed comparison was an exact normalized title join, not a full-text duplicate comparison.
- The Stack Exchange checks compared a bounded set of same-title document pairs and counted shared normalized chunk hashes; this does not establish full-document duplication.
- Zimgit overlap checks were limited to same-title document pairs. No full corpus semantic-deduplication run was performed.
- A follow-up attempt to compare full chunk bodies for individual WikiMed/enwiki pages was stopped because the unindexed title lookups would require repeated large-table scans. No result is claimed for exact WikiMed/enwiki passage duplication.
- All content audits were read-only. The only generated pack was a capped test artifact in the ignored diagnostics directory; it was removed after verification. No production pack or source was changed.

### Proposed action order

1. Add ZIM importer fixtures/rules to exclude non-document assets while preserving supported document formats.
2. Re-test the knots importer on the entire source archive into a candidate pack; validate every skipped PDF and document provenance.
3. Run retrieval A/B tests for WikiMed versus enwiki, and for the two sample packs enabled versus disabled/downweighted.
4. Review Zimgit exact duplicate PDF relationships and preserve provenance if consolidating retrieval.
5. Only then propose any pack switch, re-index, backup and regression release.

## Importer correction and complete knots candidate — 2026-11-30

### ZIM importer correction

`kb/zim.py` now treats HTML pages as before, but indexes non-HTML documents only when the path is under `files/` and the extension is explicitly allowed (`.pdf`, `.epub`, `.txt`). This prevents `text/plain` MIME labels from causing templates, scripts, source maps, `database.js`, and loose text assets to enter the searchable corpus. The rule is intentionally conservative for Nautilus document collections.

`tests/test_zim.py` now includes root and `files/` Handlebars templates, JavaScript, and a loose text asset alongside a valid PDF. The test confirms the PDF is searchable, only one document is created, and implementation-asset text is absent.

Validation: `python -m unittest discover -s tests -v` — **90 tests passed** (34.37 seconds).

### Complete knots candidate build

Using the corrected importer, the complete 822-entry `zimgit-knots_en_2024-08.zim` was built to an isolated diagnostics candidate, not the installed pack:

| Measure | Result |
|---|---:|
| Candidate size | 851,968 bytes |
| Indexed PDFs | 9 |
| Chunks | 435 |
| Skipped damaged/protected PDFs | 1 |
| Skipped scanned/no-text PDFs | 1 |

All nine indexed sources are under `files/`. No Handlebars template, JavaScript, source map, or loose text asset was indexed. The candidate includes a document titled `Working with Heifers`; review its relevance before promotion. pypdf emitted many malformed-coordinate warnings from the source PDFs, although extraction completed. Spot-check document text/layout and confirm the two skipped PDFs before release.

Candidate path: `diagnostics/source-audit-20261130/zimgit-knots-candidate.kbpack`.

**Release status:** candidate only. Existing `packs/zimgit-knots.kbpack` remains unchanged. No production pack, source ZIM, database, or retrieval settings were changed.

### Knots candidate retrieval smoke test

The isolated candidate was queried with five representative searches (bowline; mountaineering/rescue; wire/hemp splicing; fishing line; lifting/hauling). Each query returned relevant source material from the candidate: FM 5-125 and mountaineering guides; Handbook of Knots and Splices; Take Me Fishing; and Pioneering Knots and Lashings. The document titled `Working with Heifers` begins with a section titled “Tying Farm Knots” and is relevant despite its misleading title.

This is a retrieval smoke test, not a validation that historical knot procedures are safe for modern lifting, climbing or rescue. The source set includes older manuals and must be contextualized against current standards and equipment-specific instructions. Candidate remains isolated; installed pack unchanged.


### Exact skipped files in knots source

A separate PDF inventory identified the two omissions:

- `files/Knots (11).pdf` — pypdf rejects it with `LimitReachedError: Maximum page tree depth reached: 101 > 100`. This is a parser safety limit, not proof that the file is corrupt. Do not raise the limit globally. Validate the file with an independent reader or a controlled repair workflow before attempting extraction.
- `files/Knots (7).pdf` — 76 pages, zero pages with selectable text. It appears image/scanned-only; indexing would require OCR, which Frank currently does not perform.

The remaining nine PDFs have selectable text and are in the candidate. The original archive remains intact.


## Retrieval A/B tests: WikiMed, enwiki and starter packs — 2026-11-30

### Test design
Ran two bounded retrieval comparisons using the installed, currently enabled packs (25 packs):
- WikiMed pack: `enwikipedia-zim`, 451,779 chunks.
- General English Wikipedia: `enwiki`, 29,657,211 chunks.
- Starter packs: `mechanical-starter` (7 chunks) and `programming-starter` (6 chunks), both currently weight 1.5.
- Three medical questions: thermal-burn first aid, severe dehydration, and antibiotic appropriateness.
- Three general questions: no cellular coverage in an emergency, home Wi-Fi troubleshooting, and compound interest.
- Same per-pack candidate cap (30) and result count (6) across conditions.

The first pass used Fast lexical retrieval. The second used Smart's cross-pack lexical scoring without the embedding reranker. These are retrieval comparisons, not full Ask/answer evaluations. Timings are local and cache-sensitive.

### WikiMed versus enwiki
The medical-only pack consistently returned useful medical material much faster than the full enwiki pack:
- WikiMed-only searches took approximately 0.08-0.14 seconds for the three questions.
- enwiki-only searches ranged from approximately 0.88 to 7.54 seconds.
- Both packs frequently returned the same article and even identical passage text. For dehydration, the same oral-rehydration passage appeared twice at ranks 1 and 2 when both packs were searched.
- In the Fast burn test, enwiki ranked "Early thermal weapons" above the actual "Thermal burn" article. WikiMed-only returned "Thermal burn" first.
- In the Smart lexical burn test, searching both packs placed "Thermal burn" at rank 5; WikiMed-only placed it at rank 1. The enwiki-only result set also contained less directly relevant material above the burn article.
- For dehydration, both packs returned duplicated oral-rehydration passages at ranks 1 and 2. WikiMed alone returned the same core guidance first without duplicating it.
- The antibiotic query also showed extensive cross-pack repetition. This query was broad and did not establish that either collection is a sufficient clinical authority.

**Interpretation:** WikiMed is a useful, much smaller curated medical retrieval source. For these sampled medical questions it offers a better speed/relevance trade-off than searching both WikiMed and enwiki indiscriminately. The 98.82% normalized-title overlap previously measured is consistent with this result, but neither title overlap nor this small query sample proves that WikiMed contains every useful medical article or passage in enwiki.

**Recommendation:** retain both source packs for now. Do not delete enwiki or disable it globally: it supplies broad non-medical coverage. Keep WikiMed available and prioritize it for medical retrieval; investigate query-aware specialist-first retrieval or duplicate suppression so identical passages from the two packs do not consume multiple result slots. Any fallback must preserve access to enwiki when WikiMed lacks relevant material. No routing or production settings were changed.

### Starter packs
The Fast comparison showed that the two small starter packs can be over-ranked because their current weight is 1.5: unrelated "Hydraulics Basics" or "Diesel Engine Troubleshooting" passages appeared at rank 1 for unrelated queries. Removing the starter packs improved those Fast result lists.

However, the Smart lexical comparison produced identical top-six results with and without the starter packs for all three sampled general questions. Neither starter pack appeared in the Smart top six, and removing them did not change those rankings.

**Interpretation:** the Fast-mode issue is real in the tested cases, but it did not reproduce in the intended Smart default. The previous inventory note that their weight was 1.2 is stale; installed metadata reports 1.5.

**Recommendation:** retain the starter packs and their source files for now. Do not change their weight or production activation based on this small Fast-only effect. If Fast mode remains a supported user option, add a targeted regression test and consider excluding sample packs from Fast ranking or correcting how small-pack weights are normalized.

### Limits and artifacts
- Six queries are a small diagnostic sample, not a representative medical or general-knowledge benchmark.
- The Smart comparison omitted the embedding reranker and did not run the complete Ask pipeline. Results may change after semantic reranking and answer synthesis.
- No source documents, pack files, database rows, weights, enabled-pack settings, routing rules or production retrieval code were modified.
- Machine-readable outputs are in the local ignored diagnostics folder:
  - `diagnostics/autonomous/source-ab-tests-20261130.json` (Fast)
  - `diagnostics/autonomous/source-ab-tests-smart-20261130.json` (Smart lexical, no embedding)
  - Reproduction scripts are in `diagnostics/source-audit-20261130/`.
- Next useful step: add duplicate-passage suppression and query-aware fallback to an isolated prototype, then evaluate it against a broader fixed regression set before considering production changes.


## Full Smart + Ask medical source A/B — 2026-11-30

### Method
Ran 12 full answer-generation cases (three medical questions × four source conditions) using:
- Qwen3:8B for live pack planning and final answer generation.
- The actual Smart retrieval path and `nomic-embed-text` embedding reranker (768 dimensions). The run explicitly aborted if the embedding probe failed; all 12 rows report `ranker=smart`, not keyword fallback.
- Normal Ask message construction, evidence/safety prompt, relevant-memory context, source formatting, and answer synthesis.
- Conditions: all 25 ordinary-search packs (26 enabled including the built-in help pack, which is excluded from ordinary questions); WikiMed only; enwiki only; and both Wikipedia packs only.
- Six-result output, normal Smart candidate pool and embedding reranking.

The all-enabled condition is the production-style baseline. The source-restricted conditions isolate the contribution of the two Wikipedia packs. Router model selection is skipped by the existing router when the restricted candidate set has fewer than three packs; those conditions still use full Smart retrieval and Ask generation, but are not independent tests of the router's pack-choice quality.

### Results

| Question | All enabled search | WikiMed only | enwiki only | Both Wikipedia packs |
|---|---:|---:|---:|---:|
| Thermal burn first aid | 18.08 s | 0.40 s | 7.97 s | 7.51 s |
| Severe dehydration | 6.48 s | 0.28 s | 4.26 s | 3.94 s |
| Antibiotic appropriateness | 2.75 s | 0.39 s | 1.03 s | 0.98 s |
| **Mean retrieval time** | **9.10 s** | **0.35 s** | **4.42 s** | **4.14 s** |

These are observed local timings from a small, cache-sensitive sample, not a stable benchmark. Full answer-generation time varied more than search time due to model generation and warm/cold state; use the search column for the retrieval comparison.

### What the full pipeline shows

1. **WikiMed's retrieval advantage survives real embedding reranking.** It was the fastest condition on all three questions, at 0.28–0.40 seconds. enwiki took 1.03–7.97 seconds; searching both took 0.98–7.51 seconds. The large full enwiki index remains a major cost.

2. **Searching both Wikipedia packs can actively reduce answer quality.** In the thermal-burn case, WikiMed alone retrieved the explicit first-aid treatment passage and produced a practical answer. enwiki alone also retrieved useful treatment content, but took about 20 times longer to search. Searching both returned multiple copies of the same "Thermal burn" passage across the two packs; the six-result set became dominated by repeated burn articles and the answer said the sources did not establish first-aid steps. This is a concrete failure caused by cross-pack duplication crowding out useful evidence, not merely a cosmetic duplicate.

3. **The same duplication pattern appeared in all three both-Wikipedia cases.** Among the top six hits, identical title/section/body excerpts appeared across the two packs in two burn pairs, one dehydration pair, and two antibiotic pairs (five cross-pack duplicate pairs total). The current diversity function limits repeats within a pack/document but does not collapse identical imported passages across packs.

4. **The full library still adds useful non-Wikipedia evidence, but is expensive.** On thermal burns, the all-enabled run surfaced first-aid material from Zimgit Medicine, the post-disaster manual, and Wikibooks. It was more operationally detailed than the Wikipedia-only answer, but took 18.08 seconds to retrieve. The router selected `enwikisource-zim`, `zimgit-medicine`, and `emergency-core`—not WikiMed—showing that medical routing is not consistent. For dehydration, it did select WikiMed, emergency-core and Zimgit Medicine. For antibiotics, it selected enwiki, Zimgit Medicine and emergency-core.

5. **More sources do not automatically produce a better answer.** The combined-Wikipedia burn answer was the clearest failure. The dehydration answers were broadly useful but included at least one precise capillary-refill threshold ("<2 seconds") not present in the returned passages. The WikiMed antibiotic answer stated that most infections require 7–10 days, while the retrieved antimicrobial-resistance passage says duration depends on the infection and comorbidities and that some infections need longer courses. This is an unsupported generalization. The source pack itself also contains context-dependent or potentially misleading wording that should not be repeated uncritically. These are answer-grounding and source-quality issues; the model's citations and the embedding score do not certify medical accuracy.

### Conclusions and recommendation
- **Keep both packs installed**: WikiMed is valuable for fast, focused medical retrieval; enwiki remains useful for broad general knowledge and has distinct material.
- **Do not search both indiscriminately without cross-pack deduplication.** Exact duplicate passage suppression should happen before final top-K selection, with replacement candidates pulled from the larger reranked pool so deduplication does not simply shrink the evidence set.
- **Prototype a specialist-first medical path**: for clearly medical queries, search WikiMed and relevant specialist/first-aid packs first; use enwiki as fallback when first-stage evidence is weak or incomplete. The burn case shows the current router sometimes fails to select WikiMed even though it is a medical pack. Do not make the specialist route authoritative or exclusive; retain a fallback to broader and non-Wikipedia sources.
- Add regression cases that assert (a) burn treatment passage survives top-K, (b) duplicate WikiMed/enwiki excerpts do not occupy multiple slots, (c) fallback still retrieves broad non-medical material, and (d) unsupported precise medical thresholds/durations are not presented as source-backed facts.
- No production retrieval code, routing rules, pack weights, enabled-pack settings, or source packs were changed.

### Artifacts and operational note
- Full raw results and generated answers: `diagnostics/autonomous/full-ask-medical-ab-20261130.json`.
- Reproduction script: `diagnostics/source-audit-20261130/run_full_ask_medical_ab.py`.
- The test harness instantiated the app while the live server was already holding `frank-help.kbpack`. App startup attempted its normal help-pack refresh because the documentation had changed, but Windows denied replacement of the locked pack. The existing help pack remained in place, no `.partial` file remained, and the medical test completed. The live Frank server was not stopped or restarted.
- This is a three-question medical diagnostic, not a clinical validation or broad answer-quality benchmark.


## Isolated medical specialist-first + passage-dedup prototype — 2026-11-30

### Scope and safety boundary

Built and evaluated an ignored diagnostics-only prototype. No production retrieval code, router, settings, pack weights, enabled-pack list, source pack, or live server process was changed. The prototype searches a focused specialist set first for clinical/first-aid questions, falls back to the broad library when specialist evidence is incomplete, and suppresses exact duplicate passage bodies before filling the final six slots. Nonclinical questions that merely mention medicine (art, tax, business, licensing, legal/financial context) bypass the specialist route.

### Retrieval design and regression cases

- Specialist candidates: WikiMed (enwikipedia-zim), zimgit-medicine, zimgit-post-disaster, emergency-core, and enwikibooks-zim.
- Fallback is triggered by fewer than six unique specialist candidates, fewer than three of the top 12 embedding similarities at or above 0.55, less than 40% coverage of core query terms in the first six, or any core query term with zero frequency across specialist packs.
- Exact deduplication uses Unicode NFKC normalization, case folding and whitespace normalization of the complete passage body. It does not collapse merely similar passages or distinct sections from the same document.
- Four isolated unit tests passed: exact cross-pack duplicate removal, retention of different passages, top-six refill, and nonclinical-mention routing.
- Ten fixed questions covered burns, dehydration, antibiotics, medical history, an unsupported/unknown condition, art, medical-business taxation, diesel troubleshooting, home Wi-Fi, and compound interest.
- The art query correctly bypassed medical retrieval and returned Frida Kahlo/painting sources from enwiki. The medical-corporation tax query correctly bypassed specialist retrieval and returned Canadian corporate-tax sources. Diesel, Wi-Fi and compound-interest queries stayed on broad search.

### Cold retrieval timings

Each timing arm used fresh Pack objects and a fresh embedding cache. Specialist-first was measured independently before a separate cold all-enabled search; both required the actual Smart embedding reranker.

| Clinical query | Specialist first | All enabled, cold | Observed ratio |
|---|---:|---:|---:|
| Thermal burn | 0.985 s | 10.788 s | 10.95× |
| Severe dehydration | 0.694 s | 5.892 s | 8.49× |
| Antibiotic appropriateness | 0.543 s | 2.028 s | 3.73× |
| Medical education in ancient Egypt | 0.704 s | 7.210 s | 10.24× |
| **Mean** | **0.732 s** | **6.480 s** | **8.86×** |

These are local observations from four queries, not a performance guarantee. A deliberately unsupported query ("xenodermal syndrome") triggered broad fallback because the core term was absent from the specialist packs; the combined specialist-plus-broad path took 1.911 s versus 1.540 s for the broad-only baseline in that run. Fallback has a modest extra cost and must be measured on a larger sample.

### What improved

- The four in-scope medical questions used specialist-only retrieval and returned relevant passages without searching the 29-million-chunk enwiki index.
- On the 24-candidate pools, exact duplicate removal eliminated 4 burn, 4 dehydration and 2 antibiotic duplicates before top-six selection; medical-history and the three ordinary general-knowledge pools had no exact body duplicates to remove; the business-context pool removed one additional duplicate.
- The fallback test demonstrated that a missing topic term can force a broad search instead of allowing weak specialist coverage to masquerade as sufficient evidence.
- Nonclinical false positives were avoided. Specialist-only search for the Frida Kahlo question had returned unrelated medical/psychology passages; broad search returned the actual Frida Kahlo article first. The tax question likewise needed broad corporate-tax material.

### Critical end-to-end answer-quality regression

Three additional prototype Ask answers were generated with Qwen3:8B using the normal evidence/safety prompt and the prototype's six deduplicated passages. This is a small answer-generation check, not clinical validation. The isolated generation omitted ABOUT YOU and memory context, so answer-to-answer comparison with the earlier full Ask baseline is directional rather than a perfectly controlled A/B.

- **Thermal burn:** the specialist result set included an older Adventist first-aid passage recommending prolonged cold-pack/iced-water treatment. The generated answer promoted cold water and a one-hour cold-pack recommendation, added unsupported claims (including snow blindness as a burn referral criterion), and mixed incompatible advice. The earlier all-enabled answer was less detailed but did not make those same cold-pack recommendations.
- **Severe dehydration:** the prototype answer elevated context-specific IV-fluid and pediatric malnutrition protocols into a generic answer, including normal saline at 20 mL/kg and weight-based maintenance-fluid calculations. These details are not suitable as generic first-aid instructions. The earlier baseline also contained unsupported clinical precision (including capillary-refill wording), so neither answer passes.
- **Antibiotics:** the prototype again generalized a 7–10 day course even though the retrieved antimicrobial-resistance passage says duration depends on infection and patient factors. This remains an answer-grounding failure.

**Conclusion:** retrieval speed and passage diversity improved, but specialist-first retrieval did not improve end-to-end medical answer safety. It exposed how old/context-specific material can dominate a focused result set and be confidently generalized by the answer model. Deduplication is a promising independent retrieval improvement; the specialist-first route is not ready for production until source authority, publication date, jurisdiction, audience, and supersession are represented and used in ranking/answer synthesis. Do not promote either change from this prototype.

### Artifacts

- Main retrieval comparison and unit-test results: diagnostics/autonomous/retrieval-prototype-v2-20261130.json
- Independent cold timing: diagnostics/autonomous/retrieval-prototype-cold-timing-20261130.json
- Full Ask answer comparison: diagnostics/autonomous/retrieval-prototype-ask-answers-20261130.json
- Reproduction scripts: diagnostics/source-audit-20261130/run_retrieval_prototype_v2.py, run_retrieval_prototype_cold_timing.py, and run_retrieval_prototype_ask_answers.py
- Full repository suite after the experiment: 90 tests passed in 34.85 s. Four prototype-specific unit tests also passed.
- git diff --check passed; working tree was clean before documentation updates. Live Frank remained listening on port 8765 under PID 19772.


## Strategic consequence of the medical prototype ? 2026-11-30

The isolated medical retrieval prototype established a key design constraint for future source curation: source relevance is not source authority, and a fast specialist result set can be less safe if old or context-specific instructions are presented without their intended population, date, jurisdiction or clinical setting. Before source specialization is promoted, Frank needs source-level authority/freshness/applicability metadata, conflict visibility, and claim-level grounding. Preserve conflicting sources with context; do not resolve them by majority vote or silently privilege a specialist pack.

This finding helped trigger the Phase 1 reliability reset. The immediate work is to freeze a baseline and build an independent evaluation framework; the next evidence-intelligence phase will define how authority, revision date, intended population, jurisdiction, supersession and rights are represented and used. No medical routing or deduplication prototype was promoted.


## Phase 1 gold-evidence source-screening pass — 2026-11-30

The Phase 1 evaluation bank was source-screened and expanded without changing production retrieval or answer behaviour.

- The original catalog remains 120 questions; the provisional shortlist is 46 valid IDs.
- The gold-evidence tranche now has 15 cases, 52 claim-level expected facts and 26 source records.
- Canadian source preference was improved for water advisories, food outage, CO/generator safety, burns, stroke, antibiotics and B.C. workplace law.
- The water-safe case now uses Health Canada technical guidance and Interior Health's September 2026 notification material. Key distinctions: 1-minute rolling boil (2 minutes above 2,000 m); chemical/radiological contamination is not made safe by boiling; follow the actual local notice.
- The burn question no longer assumes a hand burn is minor. The Canadian Red Cross source identifies burns involving hands and other specified circumstances as requiring urgent help.
- Antibiotic facts now use Health Canada's general antimicrobial medication fact sheet as the primary source rather than relying on a COVID-specific WHO Q&A.
- A stroke onset-time expected fact and a causal-validity confidence-interval expected fact were removed because the mapped sources did not directly support them.
- The B.C. OHS source now points to WorkSafeBC's current searchable regulation. An archived consolidation was explicitly flagged as unsuitable for current legal claims.
- New evidence cases use SKF's bearing failure guide, CCOHS electrical safety, B.C. OHS GFCI provisions, ECCC climate concepts/WMO normals, and University of Minnesota Extension soil pH material. Scope restrictions prevent transfer of model-specific fits/preloads or regional crop recommendations.
- Remaining source-quality limitations are explicit: heat-pump evidence is U.S.-oriented; the confidence-interval case needs an independent statistics source check; SKF does not provide universal repair settings; soil amendment values are regional.
- This is an assistant-led source-screening pass, not independent second-reviewer approval. The tranche is not yet eligible for scored baseline use.

No production source packs, indexes, router, ranking weights, prompts, settings, or live server process were modified. See `evals/phase1/gold-evidence-tranche-01.json` for the case-level evidence map.


## Phase 1 gold-evidence second-source cross-check — 2026-11-30

A bounded follow-up addressed the three source limitations explicitly identified in the previous screen:

- **Heat pumps:** added Natural Resources Canada, Heating and cooling with a heat pump, for Canadian cold-weather COP context. The DOE source remains only for the general reversible-cycle explanation. NRCan's published ranges describe market equipment, not a guarantee for a particular installation; use the exact model's rated data for numeric capacity/COP.
- **Confidence intervals:** replaced the CDC applied-epidemiology source with NIST's What are confidence intervals?. NIST explicitly describes repeated sampling and the long-run coverage interpretation. The key remains frequentist and does not claim a Bayesian interpretation.
- **Soil pH:** replaced Minnesota Extension with the B.C. Ministry of Agriculture's Soil pH factsheet (revised December 2015). It directly supports pH effects on nutrient solubility/availability, typical preferred ranges for B.C. crops, and soil testing before lime application. The facts were narrowed to remove unsupported texture/organic-matter assertions.

Additional exact checks:
- WorkSafeBC's current OHS jurisdiction material states the regulation applies to workplaces under its inspectional jurisdiction, generally most B.C. workplaces but not mines and federally regulated workplaces; the underlying jurisdiction can be more nuanced than a simple employer-label test.
- Current WorkSafeBC OHS Regulation section 19.15 confirms the B.C. workplace GFCI claim and the grounding caveat.
- The Canadian Red Cross 2025 Comprehensive Guide for First Aid & CPR supports the 10-minute cooling, jewellery/clothing, non-stick dressing and urgent burn criteria.
- Health Canada supports the outage-food and generator claims; Interior Health's September 2026 public-notification PDF supports the distinction between advisory types and the 1-minute boil for food-premises guidance. Local system instructions still control.

The evidence file now contains 15 cases, 52 claim-level facts and 29 source records. Two superseded source records (CDC confidence intervals and Minnesota soil pH) were removed. All claim source IDs resolve.

This remains assistant-led review. No independent human reviewer has signed off, and no scored baseline should be run until the separate reviewer confirms claim wording, applicability, source versions and scoring rules. No production packs, retrieval code, settings, prompts or live server process changed.


A final precision check added University of Michigan Statistics 206 as a second source for the specific misconception that a confidence interval does not contain 95% of individual observations. NIST remains the primary repeated-sampling/precision reference. The source inventory is now 28 records; all 52 expected facts still resolve to source IDs.


A claim-level check also identified that NASA's general greenhouse-effect FAQ was not the clearest direct source for the detailed infrared absorption/re-emission mechanism. Added NASA Earth Observatory's Climate and Earth's Energy Budget for that specific fact; the existing NASA FAQ remains for human forcing and water-vapour feedback. Inventory: 29 source records; all 52 expected facts resolve.


Prepared evals/phase1/SECOND_REVIEW_PACKET.md as the handoff for a genuinely independent reviewer. It contains all 15 cases and 52 claims, linked source records, source dates/notes, claim-level accept/revise/reject fields, and case-level scope/risk/adjudication fields. The packet explicitly instructs the reviewer not to rely on the assistant-led screening. It is a handoff artifact, not a completed review or approval.

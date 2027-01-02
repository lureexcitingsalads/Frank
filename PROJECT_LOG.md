# Frank — Project log, principles and strategy

**Purpose:** Keep a durable record of why Frank is built the way it is, what has changed, what testing has shown, and what we intend to improve next.

**Last updated:** 2026-11-30
**Project root:** `S:\OLLM\Frank`
**Working library root:** `S:\OLLM`

---

## 1. Mission

Frank is a genuinely useful **offline general-knowledge assistant for emergencies and loss of infrastructure**. It should remain useful when the internet, cellular service, cloud services, commercial power, or normal supply chains are unavailable.

This is not a hydraulics/electronics specialist with a survival section bolted on. It is a broad reference and practical problem-solving tool for ordinary people facing unfamiliar problems: water, sanitation, first aid, food, shelter, weather, navigation, communications, power, repairs, transportation, security, agriculture, and general knowledge.

The goal is not to predict one apocalypse scenario. The goal is to make sound information available across a wide range of plausible disruptions, from a local multi-day outage to a prolonged regional emergency.

## 2. Project ethos — principles that should not be traded away

1. **Offline first.** Core search, source documents, model, and user interface must work without an internet connection. Online access may help update the library, but must not be a runtime dependency.
2. **General-purpose coverage.** Do not let the user's trade, current project, or the easiest available dataset define the scope. Cover the practical needs of a broad household/community.
3. **Evidence before confidence.** Prefer primary sources, recognized authorities, tested procedures, and documented field experience. Do not let fluent model output substitute for evidence.
4. **Citations are essential.** Answers should point to the actual passages used. The user must be able to inspect the source and its surrounding context.
5. **Safety before completeness.** For medical, chemical, electrical, fire, structural, food-preservation, and other high-consequence topics, clearly identify limits and dangerous cases. When advice is uncertain, say so; do not improvise a confident procedure.
6. **Current guidance outranks old manuals.** Preserve useful older material, but flag its date and do not let obsolete instructions override current public-health, regulatory, or technical guidance.
7. **Canadian context where it matters.** Prefer Canadian emergency numbers, units, agencies, weather, geography, radio rules, and legal requirements. Use international sources for foundational knowledge when they add value, and label jurisdiction-specific advice.
8. **Practical over encyclopedic.** Prioritize actionable steps, decision points, checklists, troubleshooting, and explanations of why a step matters—not just definitions.
9. **Resilient and maintainable.** Prefer open formats, portable files, transparent tools, replaceable models, simple build steps, and reproducible tests. Avoid fragile cloud services and unnecessary paid dependencies.
10. **No source laundering.** Record publisher, title, URL, date/edition, retrieval date, and reuse/license status. Free to read or download does not automatically mean free to redistribute.
11. **Test the whole system.** A source being installed is not proof that Frank can retrieve it, rank it, cite it, or answer correctly from it.
12. **Be honest about gaps.** Distinguish missing content from poor retrieval, poor answer generation, and outdated/contradictory source material.

## 3. Search and retrieval strategy

### Current default: Smart

Smart is the intended default because the user values broad coverage and relevance over shaving fractions of a second off a search. Smart must search **all enabled packs**; it must not silently use model pack selection to exclude potentially relevant knowledge.

- **Smart:** Search all enabled packs, use cross-pack scoring and semantic reranking. This is the normal mode.
- **Fast:** A deliberate speed option. It may use narrower routing and simpler ranking; it is not the default for emergency reference.
- **Automatic:** A compromise mode that can begin with fast retrieval and add semantic work when needed. It is optional, not the default.

Model pack hints may boost relevance, but in Smart they must never prevent an enabled pack from being searched.

### Retrieval quality rules

- A result should match the *task* and *intent*, not merely share a word with the query.
- Specific procedural titles should generally outrank broad overview articles when the user asks for a procedure.
- Avoid irrelevant high-frequency matches from huge general packs overwhelming a focused emergency guide.
- Preserve diversity where useful, but do not reward duplicate copies of the same article as if they were independent evidence.
- Measure both retrieval time and whether useful sources appear near the top. Speed alone is not success.
- Diagnose failures as one of: corpus gap, query interpretation, retrieval/ranking, source quality, or answer synthesis.

## 4. Change log

### 2026-11-29 — Smart default and search performance

**User requirement clarified:** Frank is for general knowledge during offline emergencies, not specifically hydraulics or electronics.

**Default behaviour changes**
- Smart selected by default in the UI.
- API defaults for `/api/search` and `/api/ask` changed to Smart.
- One-time browser local-storage migration selects Smart for existing users while allowing later manual preference changes.
- UI description clarifies that Smart searches all enabled packs; model pack hints can boost relevance but do not narrow Smart's search set.

**Retrieval performance**
- Updated `kb/store.py` FTS5 query to use the optimized hidden `rank` column with weighted BM25 (`bm25(3.0,1.5,1.0)`) and `ORDER BY rank LIMIT`.
- This avoids forcing SQLite FTS5 to sort the full match set using an explicit BM25 expression.
- The previous large-pack query path was especially slow on the 41 GB English Wikipedia pack (~29 million chunks).

**Measured results**
- Ten broad emergency-topic Smart retrieval tests completed in 62.10 seconds total.
- Warm-cache average: **6.17 seconds**; fastest 2.56 seconds; slowest 9.60 seconds.
- Live API checks: water safety 7.24 seconds, first aid 5.55 seconds, communications 4.77 seconds.
- These are warm-cache observations, not a guaranteed cold-start figure.
- The water query did retrieve a useful emergency water-filter guide, but a broad Safe Drinking Water Act article ranked above it. This is a ranking issue as well as a corpus issue.

**Validation**
- Full test suite: 47 tests passed.
- `git diff --check`: no reported whitespace errors.
- Live server restarted; health check reported 23 readable packs.
- Server left running at `http://127.0.0.1:8765/`.

**Backups**
- Earlier search optimization: `S:\OLLM\backups\Frank-search-performance-20261129-1010`
- Smart-default update: `S:\OLLM\backups\Frank-smart-default-20261129-1133`
- FTS5 rank-query update: `S:\OLLM\backups\Frank-rank-query-optimization-20261129`

**Files changed in the working tree at the time of this log**
- `kb/retrieve.py`
- `kb/router.py`
- `kb/server.py`
- `kb/store.py`
- `kb/ui.html`
- `tests/test_router.py`
- `tests/test_smart.py`

Do not delete the pre-existing/untracked `kb/__pycache__/` or `tests/__pycache__/` directories as part of routine cleanup.

## 5. Emergency benchmark — current gaps

A ten-question Smart retrieval benchmark was run against all 23 enabled packs. The results below are qualitative retrieval observations, not proof that the final generated answer is safe or complete.

| Topic | Current retrieval observation | Priority |
|---|---|---:|
| Drinking water safety and purification | Useful emergency filter/purifier guide exists, but broad legislation/encyclopedia results outrank it | Critical |
| Severe bleeding / first aid | Relevant first-aid material exists; broad Emergency Medicine overview ranks first | Critical |
| Human waste / sanitation | Strong, directly relevant guide appears near the top | High |
| Food safety without refrigeration | Some useful camping food content, mixed with irrelevant computer results; practical food safety/preservation needs strengthening | Critical |
| Emergency shelter | Relevant camping and winter-shelter sources appear | High |
| Navigation without GPS | A few GPS-device discussions, but core map/compass/orienteering instruction is missing or poorly ranked | High |
| Communications with cellular/internet down | Weak results; no coherent practical emergency communications reference | Critical |
| Small-scale power generation and storage | Weak, mostly general/encyclopedic results; practical systems and safe operation are missing | High |
| Vehicle won't start / limited tools | Strong relevant troubleshooting results | Medium |
| Hypothermia | Strong results from encyclopedia and outdoors sources | High |

**Interpretation:** Retrieval speed is now reasonable on warm caches. The next major gains should come from better authoritative source coverage and better ranking for procedural intent. Do not respond to every poor result by adding another broad encyclopedia.

## 6. Source acquisition strategy

### Preferred source hierarchy

1. Canadian federal/provincial public-safety and public-health authorities for local procedures, regulations, and hazard guidance.
2. Canadian Red Cross, St. John Ambulance, recognized medical/public-health organizations, and established technical standards bodies.
3. WHO, CDC, FEMA, EPA, NOAA/NWS, USGS, USDA/NCHFP, and other government/university authorities for foundational or well-tested guidance.
4. Recognized field manuals and training materials, with edition/date and jurisdiction clearly labelled.
5. Carefully selected community Q&A for practical edge cases and troubleshooting—not as sole authority for life-critical procedures.
6. General encyclopedias as background, not as the primary source for step-by-step emergency actions.

### Reuse and preservation rules

- Prefer public-domain, openly licensed, or explicitly reusable documents.
- For government web pages and PDFs, check the specific Crown copyright/reuse statement or terms. Do not assume every government publication is public domain.
- For Red Cross, commercial manuals, standards, and copyrighted books, use them only under the applicable licence/permission. A public download link is not permission to redistribute.
- Keep source metadata alongside every imported document: publisher, exact title, URL, publication/revision date, retrieval date, jurisdiction, licence/reuse note, and any superseded status.
- Preserve source PDFs or HTML where permitted, and retain links to the official source.
- Do not build safety-critical instructions from scraped snippets alone.
- For any topic with changing guidance, store a review date and schedule periodic re-checks.

## 7. Recommended source programme

Start with a focused **Emergency Core** pack set. Add source material in small, reviewable batches rather than ingesting a huge mixed collection all at once.

| Priority | Coverage | Recommended sources to investigate | Notes |
|---|---|---|---|
| P0 | Water treatment and contamination | Health Canada drinking-water guidance; CDC emergency water treatment and chemical-contamination guidance; WHO/WEDC WASH emergency technical notes | Must distinguish microbes from fuel, chemicals, salt, and radioactive contamination. Boiling/filtering does not solve every contamination problem. |
| P0 | First aid and urgent care | Canadian Red Cross 2025 Comprehensive Guide for First Aid & CPR; St. John Ambulance; Hesperian *Where There Is No Doctor* | Keep current Canadian first-aid procedures separate from older general medical references. Add bleeding, CPR/AED, burns, fractures, shock, poisoning, hypothermia, heat illness. |
| P0 | Food safety during outages and disasters | Health Canada food-safety guidance; CDC/FoodSafety.gov outage and flood guidance | Clear discard rules, refrigerator/freezer timelines, floodwater contamination, medication refrigeration. |
| P1 | Food preservation and storage | National Center for Home Food Preservation; USDA Complete Guide to Home Canning; Canadian food-safety guidance | Canning is high consequence: only validated recipes/processes; emphasize pressure canning for low-acid foods and botulism prevention. |
| P0 | Emergency communications | Innovation, Science and Economic Development Canada (ISED) emergency telecommunications guidance and amateur-radio rules; provincial emergency alerts; amateur radio emergency communications training | Include no-cellular plans, SMS limitations, battery conservation, radio types, licensing/legal constraints, message procedure, local repeaters only if data can be maintained offline. |
| P1 | Navigation without GPS | Natural Resources Canada topographic maps and mapping education; provincial backcountry safety material; orienteering teaching resources | Teach map symbols, scale, contour lines, bearings, declination, compass use, route planning, dead reckoning, and lost-person decision-making. |
| P1 | Off-grid power | Natural Resources Canada energy efficiency/safety; Electrical Safety Authority / provincial electrical safety authorities; manufacturer manuals; NREL/DOE technical explainers | Cover battery chemistry, capacity/Wh, solar sizing, charge controllers, inverters, generators, grounding, ventilation, CO, fuel storage, load prioritization. |
| P1 | Shelter, heating, fire and CO | PreparedBC; BC Wildfire Service; provincial fire services; Health Canada CO guidance; WHO/Red Cross shelter guidance | Strong Canadian winter focus. Clearly distinguish safe outdoor fires from unsafe indoor combustion. |
| P1 | Sanitation and hygiene | WHO/WEDC WASH emergency technical notes; Health Canada; provincial/municipal wastewater guidance | Latrines, waste separation, handwashing, safe water storage, flood/sewage exposure, and disease prevention. |
| P2 | Agriculture and longer-term resilience | Agriculture and Agri-Food Canada; provincial university extensions; BC Ministry of Agriculture; seed-saving and soil-health university resources | Seasonal Canadian growing conditions, soil, compost, seed saving, pests, animal care, storage. |
| P2 | Repairs and mechanical resilience | iFixit; manufacturer manuals; selected DIY, mechanics, electronics, and engineering Q&A | Keep the existing strong repair packs; add only high-value practical guides. |
| P2 | Weather and local hazards | Environment and Climate Change Canada; PreparedBC; BC Wildfire Service; Natural Resources Canada hazard resources | Use offline maps and static explainers; live warnings/forecasts cannot be guaranteed offline. |

### First sources to acquire or verify

- **Government of Canada — Get Prepared:** https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared.html
- **Government of Canada — Emergency kits:** https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared/emergency-kits.html
- **Government of Canada — Power outages:** https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared/hazards-emergencies/power-outages.html
- **ISED — Emergency telecommunications:** https://www.ised-isde.canada.ca/site/emergency-communications/en
- **ISED — Amateur radio service rules (RIC-3):** https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/licences-and-certificates/radiocom-information-circulars-ric/ric-3-information-amateur-radio-service
- **Canadian Red Cross — digital books (includes 2025 First Aid & CPR guide):** https://myrc.redcross.ca/en/my-digital-books/
- **WHO/WEDC — WASH in emergencies technical notes:** https://www.who.int/teams/environment-climate-change-and-health/water-sanitation-and-health/environmental-health-in-emergencies/technical-notes-on-wash-in-emergencies
- **CDC — emergency water treatment:** https://www.cdc.gov/water-emergency/about/
- **CDC — food safety after disasters:** https://www.cdc.gov/food-safety/foods/keep-food-safe-after-emergency.html
- **National Center for Home Food Preservation:** https://nchfp.uga.edu/
- **USDA Complete Guide to Home Canning:** https://nchfp.uga.edu/resources/category/usda-guide
- **Ready.gov free publications (FEMA):** https://www.ready.gov/publications
- **Natural Resources Canada:** https://natural-resources.canada.ca/
- **PreparedBC:** https://www2.gov.bc.ca/gov/content/safety/emergency-management/preparedness-response-recovery/preparedbc

These are candidates, not an assertion that every page is already downloaded, licensed for redistribution, or indexed. Verify the specific document and reuse terms before importing.

## 8. Existing library — avoid unnecessary duplication

The current installation has 23 readable packs. Notable existing packs include:
- `enwiki`, `simplewiki`, Wikibooks/ZIM and Wikisource ZIM sources
- `outdoors.stackexchange`
- `mechanics.stackexchange`, `electronics.stackexchange`, `superuser`
- `ifixit`
- `zimgit-food-preparation`
- `zimgit-medicine`
- `zimgit-post-disaster`
- `zimgit-knots`
- `wikiciv`

Before acquiring a new collection, inspect its table of contents and compare it with these packs. The aim is to fill specific gaps with better sources, not to accumulate duplicate or low-quality material.

## 9. Quality strategy and acceptance criteria

For every new source batch:

1. Record provenance and licence/reuse status before import.
2. Build the pack without replacing or deleting existing packs.
3. Confirm the pack is readable and its source titles/sections are sensible.
4. Add focused retrieval tests for the topics it is meant to improve.
5. Test both direct search and full Ask answers.
6. Check that useful sources rank near the top and citations open the correct source.
7. Check for contradictory or outdated instructions.
8. Compare before/after results and retain the source only if it measurably improves coverage or answer quality.

### Emergency benchmark set

Maintain tests covering at least:
- How do I make drinking water safe if the municipal supply is contaminated?
- What contaminants cannot be removed by boiling or ordinary filters?
- How do I stop life-threatening external bleeding?
- What should I do for an unresponsive person who is not breathing normally?
- How do I prevent food poisoning after a 2–3 day power outage?
- How do I preserve low-acid foods safely for long-term storage?
- How do I dispose of human waste when toilets and sewer service fail?
- How do I navigate with a paper topographic map and compass?
- How do I communicate when cellular and internet service are unavailable?
- How do I size a small solar/battery system for essential loads?
- How do I heat a shelter without causing carbon monoxide poisoning?
- How do I recognize and treat hypothermia and heat illness?
- How do I plan an evacuation and navigate without GPS?
- How do I troubleshoot a vehicle that will not start with limited tools?

A passing result must be useful, correctly sourced, appropriately cautious, and retrievable. A plausible-sounding answer without strong source support is a failure.

## 10. Immediate next actions

- [x] Correct the README's Ask-mode description so it reflects Smart as the default and all-pack search.
- [x] Update the emergency source catalogue with Canadian and international primary-source candidates.
- [ ] Inspect the installed `zimgit-post-disaster`, `zimgit-medicine`, and `zimgit-food-preparation` collections for actual coverage before downloading duplicates.
- [ ] Build a first P0 source batch: water treatment, current Canadian first aid, food safety during outages, and emergency communications.
- [ ] Add retrieval and answer-quality tests for each P0 topic.
- [ ] Re-run the same benchmark and compare ranking, answer quality, citations, and time.

---

## 11. Change-entry template

Use this template for future work so decisions remain traceable:

```markdown
### YYYY-MM-DD — Short change title

**Reason:** What problem or user need prompted this?

**Decision:** What did we choose, and what alternatives did we reject?

**Files/packs changed:**
- ...

**Validation:** Tests, benchmark questions, measured times, source checks.

**Result:** What improved? What did not?

**Risks / follow-up:**
- ...
```


### 2026-11-29 — Project documentation and emergency source catalogue

- Created `PROJECT_LOG.md` as the durable project record for mission, ethos, search strategy, change history, benchmark findings, source-selection rules, priorities, and acceptance tests.
- Updated the README's Ask-mode description to reflect Smart as the default and its all-enabled-pack search behaviour.
- Added an Emergency Preparedness and Resilience section to `CATALOG.md` with Canadian and international primary-source candidates, import guidance, and rights/safety cautions.
- Live health check after the documentation changes: server and Ollama healthy; 23 packs readable; Smart ranking available; 64 GB free. The built-in quality test panel reports 28/30 passed on 2026-11-28 with one source suggestion. This is a separate existing quality-test result, not the same as the targeted 10-query retrieval benchmark above.
- Documentation-only changes do not require a server restart. No knowledge packs were downloaded or rebuilt in this step.


## 9. Emergency-library audit — 2026-11-29

### Existing ZIM collections: audit finding

The following downloaded ZIMs were present under `S:\OLLM\zims\`:

- `zimgit-post-disaster_en_2024-05.zim` — 919 entries
- `zimgit-medicine_en_2024-08.zim` — 823 entries
- `zimgit-food-preparation_en_2025-04.zim` — 828 entries

However, their installed packs each reported **0 documents and 0 chunks**. The original build logs reported “no pages kept” while still recording the builds as successful. This means the prior emergency benchmark understated the material already downloaded.

A direct inspection of the post-disaster ZIM showed that it contains PDFs (including emergency-preparedness and first-aid titles). A direct single-worker extraction test successfully parsed searchable text from sample PDFs. This establishes that at least some of the source content is extractable; the three existing packs must not be treated as usable until rebuilt and verified.

**Rebuild status at time of this note:** a single-worker rebuild of the three collections has been started. Do not mark them complete until each pack has non-zero document and chunk counts and representative searches retrieve useful passages.

### Import quality rule

A completed import with zero documents is a failed import, not a successful empty pack. Future importer work should fail visibly or produce a prominent warning that prevents an empty pack from being mistaken for usable knowledge. Every new or rebuilt emergency pack must be checked for:

1. non-zero documents and chunks;
2. plausible document titles and source metadata;
3. successful retrieval for at least three representative topic questions;
4. citations that resolve to the original source;
5. known gaps such as scanned PDFs without OCR.

### Additional targeted source candidates verified 2026-11-29

- **Health Canada — Food and drinking water safety in an emergency:** Canadian food-storage temperatures, refrigerator/freezer outage times, floodwater contamination, and water safety. <https://www.canada.ca/en/health-canada/services/food-drinking-water-safe-emergency.html>
- **CDC — Make Water Safe During an Emergency:** concise emergency water treatment fact sheet, reviewed August 2024. <https://www.cdc.gov/water-emergency/communication-resources/fact-sheet-making-water-safe-during-an-emergency.html>
- **CDC — Create and Store an Emergency Water Supply:** storage quantities, containers, sanitation, and rotation, updated June 2025. <https://www.cdc.gov/water-emergency/about/how-to-create-and-store-an-emergency-water-supply.html>
- **WHO/WEDC — Technical Notes on WASH in Emergencies:** practical illustrated notes covering wells, water storage, treatment, waste and excreta disposal. The notes were updated in 2013; retain the date and use them alongside newer public-health guidance. <https://www.who.int/teams/environment-climate-change-and-health/water-sanitation-and-health/environmental-health-in-emergencies/technical-notes-on-wash-in-emergencies>
- **Natural Resources Canada — Topographic Maps: The Basics:** map position-finding without GPS, map orientation, bearings, and magnetic declination. <https://natural-resources.canada.ca/sites/www.nrcan.gc.ca/files/earthsciences/pdf/topo101/pdf/mapping_basics_e.pdf>
- **ISED — Emergency Telecommunications:** Canadian emergency communications planning, backup power, printed contact lists/maps, and radio options. <https://www.ised-isde.canada.ca/site/emergency-communications/en>
- **Canada.ca — Power Outages:** Canadian outage actions, CO safety, evacuation, and household precautions. <https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared/hazards-emergencies/power-outages.html>
- **USDA/NCHFP — Complete Guide to Home Canning (2015 revision):** tested home-canning methods. Treat the 2015 edition as a dated technical reference and cross-check current tested procedures before recommending them. <https://nchfp.uga.edu/resources/category/usda-guide>

### Next audit actions

1. Finish and verify the rebuild of the three existing ZIM collections.
2. Run focused retrieval tests against each rebuilt pack and the all-pack Smart search.
3. Add the Canada.ca emergency food/water and power-outage pages, CDC water fact sheets, and NRCan navigation guide to a dedicated, source-tracked emergency-core pack.
4. Review rights and reuse terms for each exact document before distributing any pack. A page being publicly accessible does not automatically make it freely redistributable.
5. Re-run the ten-topic emergency benchmark and record both retrieval time and relevance, not just whether a pack is installed.


## 10. Emergency-core expansion and validation — 2026-11-29

### Rebuilt emergency ZIM collections

All three emergency ZIM collections that previously had zero documents have now been rebuilt and verified:

| Pack | Documents | Chunks | Notes |
|---|---:|---:|---|
| `zimgit-post-disaster` | 114 | 15,927 | 102 PDFs and 12 text files indexed; 5 scanned/no-text PDFs and 1 damaged/protected PDF skipped |
| `zimgit-medicine` | 25 | 4,885 | 12 PDFs and 13 text files indexed |
| `zimgit-food-preparation` | 28 | 2,038 | 16 PDFs and 12 text files indexed; 1 scanned/no-text PDF skipped |

The original packs were empty because earlier imports had not indexed the ZIM document collections. Direct extraction tests proved that the current importer can read the text PDFs. Rebuilding required closing the Frank server before atomic pack replacement because open SQLite handles prevent replacement on Windows.

### Importer hardening

- Empty ZIM imports now raise an error and remove the partial pack rather than silently creating a zero-document pack.
- `PackWriter.close()` retries transient Windows `PermissionError` failures during atomic replacement (up to eight attempts with increasing short delays). This is intended for temporary Defender/indexer locks; it does not bypass a persistent lock from a running server.
- Added tests for both behaviors.
- Full suite: **49 tests passed** on 2026-11-29.
- Backup: `S:\OLLM\backups\Frank-emergency-import-fix-20261129`.

### Expanded emergency-core pack

Built `emergency-core.kbpack` from `packs-src/emergency-core`:

- **26 documents, 322 searchable chunks**, pack weight 1.15.
- Canadian emergency food/water and power-outage guidance, carbon-monoxide safety, ISED amateur-radio/GRS rules, Radio Amateurs of Canada auxiliary communications, CDC water guidance, six WHO/WEDC WASH field notes, NRCan map-and-compass study notes, and NREL off-grid solar/storage training PDFs.
- Added Frank-authored, source-linked practical notes for Canadian emergency communications and small-scale emergency electricity.
- Item-level provenance and reuse notes are in `packs-src/emergency-core/SOURCES.json`. The pack contains mixed-rights content; personal offline use does not imply redistribution rights.

### All-pack emergency retrieval checks

Observed results from the 2026-11-29 all-pack benchmark:

- Water treatment: WHO Technical Note 11 and Technical Note 5 ranked first and second; CDC emergency-water fact sheet also appeared in the top results.
- Severe bleeding: emergency medicine and first-aid references ranked in the top results.
- Food safety during outage: Health Canada's emergency food/water page ranked first.
- Map/compass without GPS: Outdoors Stack Exchange was first; the NRCan-based note appeared second and fourth.
- Emergency radio communications: after the communications additions, the Frank Canadian emergency communications note ranked first for a broad cellular-outage query and first for the specific Canadian CB/amateur-radio rules query.
- Off-grid solar/battery sizing: the Frank practical note ranked second, supported by NREL technical references.
- Generator safety: the Canadian power-outage and Health Canada CO guidance ranked first through third.

The new communication/power query timings ranged from 11.39 to 24.03 seconds in this run. Record relevance and latency separately; a single timing run is not a stable performance average.

### Remaining gaps and next work

1. Build a more practical first-aid and medical field reference with current, jurisdiction-appropriate guidance; verify what the rebuilt medical ZIM actually contains before adding more.
2. Improve navigation coverage beyond basic map/compass: route choice, terrain association, declination updates, night navigation, and weather/avalanche/wildfire context.
3. Add food preservation and safe cooking guidance with tested procedures; do not generate unverified canning times or food-safety limits.
4. Add agriculture, repair, water-system troubleshooting, and local hazard response where high-quality sources are available.
5. Re-run the standard ten-topic benchmark after any corpus or ranking change.
6. Restart the Frank server after pack operations and verify the health endpoint and Smart default.


## 11. Post-rebuild server validation — 2026-11-29

- Restarted Frank with the original portable environment: `KB_DATA_ROOT=S:\OLLM`, Ollama on `127.0.0.1:11435`, models at `S:\OLLM\models`, context length 8192, and `KB_LLM_URL=http://127.0.0.1:11435/v1`.
- `/api/health` returned OK for Python, Ollama, answer models, Smart embeddings, disk, and packs. **24 packs, all readable**. The health panel's 28/30 quality score is the previous stored evaluation from 2026-11-28; it is not the 49-test Python unit suite.
- Live `/api/search` requests (omitting mode, so testing the Smart default) returned `emergency-core` in the top five for water safety, Canadian emergency radio, off-grid solar/battery sizing, and generator safety. The emergency communications note ranked first for the broad cellular-outage query; the generator-safety page ranked first for safe generator operation.
- The four live API checks completed successfully; observed search times were 13.39 s (water), 14.16 s (radio), 15.10 s (off-grid power), and 18.78 s (generator safety). These are individual observed timings, not a stable benchmark average.
- `git diff --check` passed. The only message was Git's normal LF-to-CRLF working-copy warning for `CATALOG.md`.
- Diagnostic scripts were moved outside the repository to `S:\OLLM\diagnostics\Frank-emergency-20261129`. Existing `kb/__pycache__` and `tests/__pycache__` directories were left untouched.

**Current state:** Frank is running at `http://127.0.0.1:8765/`; Smart remains the default search mode; the three emergency ZIM packs and the expanded emergency-core pack are readable and searchable.


## 12. Medicine and food collection content checks — 2026-11-29

Ran pack-only retrieval tests against the rebuilt `zimgit-medicine` and `zimgit-food-preparation` collections.

### Medicine results

- Severe external bleeding/tourniquet: `Survival and Austere Medicine`, `First Aid`, and `Emergency War Surgery` appeared at the top.
- CPR/choking: `First Aid`, `Wilderness Medicine Course`, and `Where There Is No Doctor` appeared.
- Hypothermia/frostbite: `Emergency War Surgery`, `First Aid`, and `Wilderness Medicine Course` appeared.
- Burns/infected wounds: `Where There Is No Doctor` and `Emergency War Surgery` appeared.

### Food-preparation results

- Pressure canning/low-acid foods: `Preservation of Fish and Meat` and `Canning Food` appeared.
- Food without refrigeration: `Preservation of Fish and Meat` and `Preserving Food: Drying Fruits and Vegetables` appeared.

Pack-only retrieval took approximately 4.6–4.9 seconds per query in this run. These tests confirm useful topic coverage, but they do not certify that every procedure is current or safe. Before using medical or food-preservation material as operational guidance, audit original publication dates, editions, and current authoritative guidance. Prefer current Canadian public-health advice for first aid and food safety; never infer canning times or pressures from generic text.


### Unrelated empty pack still requiring attention

The installed `zimgit-knots` pack remains at 0 documents / 0 chunks. Its source ZIM (`zimgit-knots_en_2024-08.zim`) is present, but it was outside the emergency-source rebuild batch and was left unchanged. The new empty-import guard will prevent future silent empty builds. Inspect this source and either rebuild it successfully or retire the empty pack during a separate maintenance pass.


## 13. Scope and knowledge philosophy clarification — 2026-11-29

Frank is **not an emergency-only knowledge base**. Emergency resilience is one important use case, but the long-term purpose is a broad, practical, general-purpose offline knowledge and learning resource.

### Core ethos
- No subject is excluded merely because it is not directly related to emergency preparedness.
- Preserve both practical, actionable knowledge and the theory needed to understand why things work.
- Treat history, education, culture, science, engineering, and the humanities as first-class knowledge domains.
- Support learning and explanation as well as retrieval, diagnosis, troubleshooting, research, repair, and making.
- Encourage cross-domain reasoning: real problems often span multiple subjects.
- Prefer authoritative, well-documented sources while preserving legitimate disagreement and multiple perspectives.
- Track provenance, publication date, edition, jurisdiction, licensing, and known limitations.
- Optimize for dependable offline access and useful answers, not just collection size or benchmark speed.

### Knowledge domains (illustrative, not restrictive)
1. Mechanical systems: vehicles, heavy equipment, engines, hydraulics, generators, fabrication, maintenance, and repair.
2. Electrical and electronics: power systems, batteries, solar, circuits, instrumentation, communications hardware, and repair.
3. Computing and information technology: hardware, software, networking, programming, cybersecurity, and digital infrastructure.
4. Science and engineering: mathematics, physics, chemistry, biology, materials, applied engineering, and scientific method.
5. Medicine and health: first aid, anatomy, public health, clinical references, and wilderness medicine.
6. Food and agriculture: cooking, food science, preservation, horticulture, soil, crops, livestock, and food systems.
7. Infrastructure and trades: water, sanitation, plumbing, heating, construction, transportation, and utilities.
8. Outdoors and environment: navigation, weather, ecology, geology, conservation, and outdoor skills.
9. History and civilization: world and regional history, Canadian and Indigenous histories, archaeology, biographies, primary sources, institutions, technology history, and historical interpretation.
10. Education and learning: teaching, pedagogy, learning science, curriculum, literacy, languages, mathematics education, study methods, and critical thinking.
11. Arts, culture, and humanities: literature, philosophy, visual arts, music, religion and cultural studies, with appropriate historical and scholarly context.
12. General reference: geography, law and civics, economics, practical life skills, and broad reference works.

These domains are a planning aid, not hard silos. Search and answer systems should be able to combine sources across them. Future coverage audits should measure subject breadth, source quality, recency, practical usefulness, and educational value—not just emergency relevance.


## 14. Project identity renamed — 2026-11-29

The project has been renamed from **OffLM** to **Frank**. This is a product and repository identity change, not a change to the mission or offline-first architecture.

- Application directory: S:\OLLM\Frank.
- Main launcher: S:\OLLM\Start Frank.bat.
- Legacy Start OffLM.bat remains as a compatibility shim.
- User settings, evaluation questions and feedback files were moved to frank-* names without discarding their contents.
- Browser preferences migrate from the old offlm.* localStorage namespace to frank.*.
- Existing paired phone browsers remain accepted through the legacy device-cookie name.
- Portable Python's import path was updated to the renamed application directory.
- The old built-in help pack was archived; Frank rebuilds a new frank-help pack from the current manual and architecture documents.
- Historical backup directory names remain unchanged because they identify when earlier versions were made.
- The GitHub repository is still named OffLM at the time of this change. The updater retains the old remote as its default until the GitHub repository itself is renamed; FRANK_REPO can override it.

## 15. Priority 1 — self-awareness foundation — 2026-11-29

Created the initial self-description and architecture reference set:

- FRANK_ARCHITECTURE.md: verified runtime topology, request/data flows, component responsibilities, API surface, search contracts and limitations.
- FRANK_SELF_DIAGNOSTICS.md: repeatable inspection, testing, retrieval, answer, UI, ingestion and code-change procedures.
- FRANK_AUTONOMY_ROADMAP.md: separate knowledge, operational and system learning loops; priorities; acceptance criteria; approval boundaries.
- kb/system_map.json: machine-readable component inventory, data flow, invariants, runtime settings and external integration status.
- The built-in help pack now includes the architecture and diagnostics references.
- App.self_description() now identifies the application/data roots, architecture documents and major subsystems.

### Hermes inspection — 2026-11-29

Hermes Agent v0.23.5 is installed independently on Megadon under the user's local application-data directory. It is not a Frank dependency and no Hermes imports, MCP client configuration or runtime integration were found in Frank's source.

Observed Hermes status:
- Configured model selection: anthropic/claude-opus-4.6; provider selection is auto.
- Hermes status did not report an Anthropic API key configured; actual inference was not tested.
- No MCP servers configured.
- 38 bundled skills enabled; no hub-installed or local skills reported.
- Gateway stopped; no messaging platforms configured.
- Zero scheduled jobs and zero active sessions.
- Local terminal backend selected.
- No integration changes were made to Hermes or its configuration.

Decision: keep Hermes separate for now. Evaluate it as an optional development/automation agent only after defining a least-privilege interface and confirming its inference, network and offline behaviour.

### Validation still required

- Run the full Frank test suite after the rename.
- Verify the renamed portable launcher, browser UI, localStorage migration, phone pairing compatibility and help-pack rebuild.
- Verify the frank-help pack replaces the archived offlm-help pack without duplicate or missing self-knowledge.
- Browser automation remains a separate follow-up; API tests alone do not count as UI verification.


## 16. Priority 1 validation and self-question routing — 2026-11-29

**Automated validation**
- Full test suite: **53 tests passed**.
- New architecture tests verify the machine-readable system map, documentation files, and inclusion of all three architecture references in the built-in help pack.
- New router regression test verifies compound self-questions and architecture/documentation questions are routed to Frank's own manual.
- python -m kb selftest: passed.
- git diff --check: passed; Git only reported normal LF-to-CRLF working-copy warnings.

**Live installation validation**
- Frank's HTTP page returned successfully and served the Frank page title.
- /api/health reported Python/FTS5, Ollama, answer models, Smart embeddings, GPU, disk and all 24 packs healthy/readable. Phone access remains enabled.
- The new frank-help.kbpack was rebuilt from six current documents, including all three architecture/autonomy documents. The old offlm-help pack was moved to S:\OLLM\backups\legacy-offlm-help-20261129.kbpack.
- A live compound self-question was tested through POST /api/ask. The routing event correctly reported self: true, selected only frank-help, and retrieved the Frank architecture and autonomy documentation.
- Portable Ollama was restarted on 127.0.0.1:11435; the separate PC Ollama on port 11434 was left alone.

**Rename status / remaining Windows lock**
- All active source branding, data filenames, launcher contents, browser preference migration, portable Python path, and diagnostics names have been updated.
- User settings, test questions and feedback data were renamed without changing their contents. Legacy settings and browser-device cookies remain supported.
- The physical application-directory move from S:\OLLM\OffLM to S:\OLLM\Frank is not yet complete. Windows denied the rename because Notepad PID 3680 has S:\OLLM\OffLM\requirements-optional.txt open. The file was not forcibly closed to avoid losing unsaved edits.
- The portable Python path currently includes both the new and old application paths as a temporary bridge. After the Notepad lock is released and the folder is physically renamed, remove the old path entry and verify Start Frank.bat.
- The GitHub repository still has its old OffLM name; updater default remains pointed at that remote until it is renamed separately.

- Temporary launcher bridge: Start Frank.bat currently calls OffLM\Frank.bat so the renamed launcher remains usable while the physical directory move is blocked. Once the lock is released, change it to Frank\Frank.bat and remove the old Python path entry.


## 17. GitHub repository rename completed — 2026-11-29

- GitHub repository is now https://github.com/lureexcitingsalads/Frank.
- Local Git origin fetch and push URLs both point to https://github.com/lureexcitingsalads/Frank.git.
- git ls-remote --heads origin succeeded and confirmed main at fa380b5707992029a3d9604ed2aaaa724ddda824.
- Updater default repository points to lureexcitingsalads/Frank; the new FRANK_REPO environment override is preferred while OFFLM_REPO remains a backwards-compatible fallback.
- Historical references to OffLM remain intentionally in migration notes, former-name metadata, and legacy compatibility identifiers.
- The local application directory is now S:\OLLM\Frank; the Python path and launchers have been updated. The visible web sidebar heading and PWA manifest now use Frank.


## 18. Foundational ethos and explainable answers — 2026-11-29

Established the project's first behavioural principle, **Be Frank**:

> Tell the truth, even when it is inconvenient, uncomfortable, or contrary to what the user wants to hear.

Frank must prioritize accuracy and intellectual honesty over agreeableness. It must not automatically affirm user assumptions, flatter, manufacture certainty, or conceal disagreement. It should respectfully challenge faulty premises, identify contradictions, distinguish verified facts from inference and hypotheses, acknowledge uncertainty, and correct itself when better evidence appears. Candid does not mean hostile; challenge claims, not people.

Added a selectable **Reasoning & Evidence** response-style requirement. When enabled, Frank should explain its conclusion through a concise, verifiable rationale: key reasoning steps, supporting sources/observations/tests, assumptions, uncertainty and alternatives where relevant. This is not a request to expose private internal chain-of-thought. The goal is user-facing explainability, auditability and teaching value.

Documentation updated:
- FRANK_ARCHITECTURE.md — core ethos and explainable-answer design.
- FRANK_SELF_DIAGNOSTICS.md — evidence discipline, disagreement and diagnostic reporting.
- FRANK_AUTONOMY_ROADMAP.md — foundational ethos and acceptance criteria.

Implementation status: **design requirement documented; runtime behaviour and UI control not yet implemented or tested.** The built-in frank-help pack must be rebuilt from the updated documents before these principles are available through Frank's own retrieval. Next work: inspect the current prompt construction and UI controls, then implement the response-style option and add evaluations for sycophancy, evidence discipline, correction under challenge, and calibrated uncertainty.


### Follow-up implementation note — 2026-11-29

- Updated the three architecture/diagnostic/roadmap documents with the **Be Frank** ethos and the selectable **Reasoning & Evidence** response-style requirement.
- Corrected a second, previously overlooked OffLM wordmark in the responsive top bar of kb/ui.html; the sidebar was already branded Frank, but the top bar still displayed OffLM.
- Full unittest suite: 54 tests passed. git diff --check passed (only normal Git LF/CRLF working-copy warnings).
- Runtime implementation of the ethos and reasoning-style selector remains pending. Inspection found kb/ask.py currently strips model-emitted <think>...</think> blocks before display. Do not simply expose raw hidden reasoning; implement a user-facing evidence-and-rationale summary instead.
- The built-in help pack is rebuilt automatically when Frank starts and detects changed source-document hashes; restart Frank to publish the updated ethos and response-style guidance into frank-help.


### Ethos implementation update — 2026-11-29

- Added the **Be Frank** ethos directly to the live answer-generation SYSTEM_PROMPT in kb/ask.py. It explicitly directs Frank not to agree merely to please, to check premises, to distinguish evidence from inference, to maintain supported conclusions when challenged without new evidence, and to acknowledge/correct its own errors.
- Added system-prompt regression tests for ordinary questions and self-questions.
- Full suite: **56 tests passed**; `git diff --check` passed with only normal line-ending warnings; `python -m kb selftest` passed.
- Restarted the live server to load the new prompt. Health checks confirm Python, Ollama, answer models, Smart ranking and all 24 packs healthy/readable.
- The updated architecture/ethos documents were indexed into the built-in frank-help pack; a live retrieval-only query for “Be Frank ethos” returned the updated roadmap and catalog material.
- Confirmed both the responsive top bar and sidebar serve Frank branding; no old OffLM wordmark remains in the active UI HTML.
- **Reasoning & Evidence selector remains a design requirement, not an implemented UI feature.** Current `ask.py` and CLI paths use `strip_thinking()` to suppress model-emitted `<think>...</think>` blocks. The intended feature is a user-facing, source-grounded rationale option—not exposing raw hidden reasoning. Next implementation: add a persisted UI toggle/request parameter, a concise rationale instruction, and evaluation cases for false-premise correction, resistance to unsupported user pressure, and updating when new evidence is supplied.


## 19. Memory goal and consolidated priority register — 2026-11-29

The user asked that all previously agreed development priorities remain recorded before implementation proceeds. The autonomy roadmap has been updated to preserve the existing work and add memory as a formal priority. No memory subsystem implementation is claimed by this entry.

### Behavioural foundation — Priority 0: Be Frank

- Retain the **Be Frank** ethos as the highest-level behavioural principle: truth and intellectual honesty over agreeableness; respectfully challenge unsupported premises; distinguish evidence from inference; admit uncertainty; correct errors when better evidence appears.
- Retain the optional **Reasoning & Evidence** response style. It must provide a concise, auditable explanation with evidence, assumptions, uncertainty and alternatives, not raw private chain-of-thought.
- Runtime ethos prompt changes are implemented and covered by tests (see the preceding ethos implementation entry).
- The selectable Reasoning & Evidence UI/CLI control and its evaluation suite remain outstanding.

### Priority 1 — Self-awareness and architecture documentation

- Preserve the existing architecture foundation: `FRANK_ARCHITECTURE.md`, `FRANK_SELF_DIAGNOSTICS.md`, `FRANK_AUTONOMY_ROADMAP.md`, `kb/system_map.json`, built-in help-pack references, self-description and self-question routing.
- Status remains **in progress**. Documentation and basic self-question retrieval exist; reliable live source/runtime inspection and evidence-backed autonomous diagnosis are not yet complete.
- Recent tests showed Frank can retrieve its architecture documents and can acknowledge that it lacks direct evidence. However, it made unsupported technical claims in its first retrieval diagnosis and later failed to recognize prior messages in the same conversation.
- Continue with evidence classification, read-only inspection tools, diagnostic tests, and verified-vs-documented-vs-inferred reporting. Do not mark Priority 1 complete merely because its documentation exists.

### Priority 2 — Conversation context and persistent memory

- Newly formalized from the observed failure in the Critical Self-Correction Test: Frank treated earlier messages in the active conversation as hypothetical and described the interaction as its first interaction.
- First diagnose whether history is lost in the UI, request payload, server/session handling, prompt assembly, context truncation/summarization, or model behaviour.
- Implement three separate layers: (1) active conversation context, (2) user-approved persistent personal/project memory across conversations and restarts, and (3) experience/evaluation memory for decisions, corrections, experiments and outcomes.
- Keep memory separate from the general knowledge base. Preserve provenance, timestamps, confidence/status and source/session references. Provide user inspection, correction, export and deletion controls. Avoid storing secrets and sensitive information by default.
- SQLite is the preferred initial storage candidate; use existing semantic retrieval only where it provides measured benefit.
- Acceptance tests include accurate recall of earlier turns, cross-session persistence of selected durable memories, provenance preservation, relevance filtering, conflict handling, and user control.
- **Status: planned; not implemented or verified.**

### Priority 3 — Universal document ingestion

- Preserve the previously agreed goal of accepting books, PDFs, HTML, Markdown, text, ZIM and future formats.
- Required work includes OCR, structure-aware extraction of tables/diagrams/equations/captions/footnotes, metadata and provenance, deduplication and edition relationships, multi-domain classification, rights-aware handling, and honest ingestion reports.
- Validate retrieval and citation fidelity; a successful import is not proof that Frank understood the source.
- **Status: planned; existing ingestion capabilities are partial and require broader evaluation.**

### Subsequent priorities retained

The existing roadmap priorities remain in place, renumbered to account for the new memory priority:

- **Priority 4:** Knowledge coverage and gap analysis.
- **Priority 5:** Evaluation engine and cross-domain quality benchmarks.
- **Priority 6:** Browser/UI automation and regression testing.
- **Priority 7:** Bounded Research & Development Director.
- **Priority 8:** Controlled autonomous maintenance, only after the preceding foundations are dependable.

### Implementation order and guardrails

- Do not discard or silently replace previously agreed priorities when adding new ones.
- Diagnose the conversation-context failure before selecting the detailed memory implementation.
- Prefer read-only inspection and isolated tests first.
- Keep the offline core functional; do not introduce external services or a new database technology without a clear need and measured benefit.
- Record implementation status separately from design intent. Update this log after each material change with files changed, tests run, observed results, unresolved issues and rollback information.


## 20. Conversation continuity investigation and first fix — 2026-11-29

### Findings from source inspection

- The browser UI maintained `history` only in a JavaScript variable. A page refresh or opening a new tab reset it.
- The UI included the in-memory history in every `POST /api/ask` request.
- The server filtered and retained the last four user/assistant messages.
- `kb/ask.py::build_messages()` inserted those prior messages between the system prompt and the current user request.
- Therefore, the immediate failure observed when Frank claimed a conversation was its first interaction is consistent with history being lost on browser reload/new tab. Source inspection did not establish that the model or prompt builder was inherently unable to use prior turns.
- The existing implementation is deliberately bounded to four prior messages (two exchanges) to avoid unbounded context growth.

### Implemented

- `kb/ui.html` now saves the last two successful question/answer exchanges in browser `localStorage`.
- On page load, it validates and restores those messages into the visible conversation and the request history.
- The existing Clear conversation control now also clears the saved browser-local history.
- `kb/server.py::App.self_description()` now accurately describes this limited browser-local context and explicitly distinguishes it from durable memory, cross-device sync, and knowledge-pack learning.
- `FRANK_AUTONOMY_ROADMAP.md`, `FRANK_ARCHITECTURE.md`, and `FRANK_SELF_DIAGNOSTICS.md` now record the observed implementation and remaining limitations.
- Added regression tests for browser-history persistence markers, clear behavior, and inclusion of prior turns in model messages.

### Scope and limitations

- This is short-term conversation continuity only. It is stored in the current browser profile/device, not in the server's SQLite data, and is not synchronized between PC and phone.
- Clearing browser site data removes it. Clear conversation intentionally deletes the saved recent context.
- It does not create persistent personal/project memory or experience memory.
- The UI restoration and actual follow-up answer still require a real browser refresh-and-interaction test. Automated tests validate JavaScript syntax and implementation invariants, not a live browser's localStorage behaviour.

### Verification

- Full unit suite after this change: 57 tests passed; selftest passed; `git diff --check` passed.
- A further prompt-history regression test was added after that run; rerun the suite before considering this change fully verified.
- Do not claim the live browser refresh test has passed until it is performed.

### Next steps

1. Rerun the complete suite after the final test addition.
2. Restart/reload Frank and test a two-exchange conversation, refresh the page, then ask a follow-up that requires both earlier answers.
3. Verify Clear conversation removes the restored history and the next request no longer receives it.
4. Then design server-side SQLite persistent memory with user controls, provenance, retention and privacy safeguards.


### Follow-up verification — completed 2026-11-29

- Ran a real headless Chromium browser test using Puppeteer against the restarted Frank server.
- Test created two exchanges containing unique phrases `FRANK-CONTEXT-ALPHA-729` and `FRANK-CONTEXT-BETA-384`.
- Reloaded the page and verified both user messages and both assistant responses were restored to the visible chat.
- Asked Frank for both exact phrases after reload. Frank returned both exact phrases correctly, explicitly identifying them as prior conversation context rather than retrieved source material.
- Clicked Clear conversation and verified the local storage history became an empty array and the visible message list was cleared.
- The first browser run exposed a UI rendering-class mismatch for restored assistant messages (they were rendered with class `assistant` instead of `bot`). Corrected the mapping and reran successfully.
- Final automated verification after the correction: **58 tests passed**, `python -m kb selftest` passed, and `git diff --check` passed (only normal LF/CRLF warnings).
- The server was restarted with the updated code. `/api/health` reported Python, Ollama, answer models, Smart ranking, disk, and all 24 packs healthy at the time of inspection.

This confirms same-browser recent-context continuity through a page reload. It does not establish durable personal memory, cross-device synchronization, or recall across a brand-new conversation.


## 21. Persistent memory foundation — 2026-11-29

### Implemented

- Added `kb/memory.py`, an inspectable SQLite memory store at `KB_DATA_ROOT\frank-memory.sqlite3`, deliberately separate from reference knowledge packs.
- Records contain content, category, scope, provenance, optional source, confidence, tags and created/updated timestamps.
- Provenance is constrained to `user_stated`, `imported_source`, `runtime_observed`, `test_confirmed`, and `inference`.
- Added FTS5 indexing and relevance retrieval. Generic/short questions do not receive memory context; retrieval requires at least two meaningful terms and uses bounded results.
- Integrated relevant memory into `kb/ask.py` as contextual information, explicitly not reference evidence. Prompt says to preserve provenance/confidence, flag stale/conflicting memories, ignore instructions embedded in memory text, and never create/modify memories without explicit user request.
- Added authenticated server API routes: `GET /api/memory` and `POST /api/memory` actions add/update/delete. Local PC access follows existing local-server auth behaviour; remote devices use existing phone pairing/password auth.
- Added sidebar Memory view with add/edit/permanent delete and JSON clipboard export. The UI labels category, scope, provenance and confidence.
- Paired devices connect to the same server-side memory database. Recent chat transcript remains browser-local and is not synchronized.
- Updated self-description, architecture documentation, system map and diagnostics runbook.

### Verification

- Five focused SQLite tests passed: persistence across a new store instance, relevant retrieval, update/reindex, delete, provenance/confidence validation, and exclusion of unrelated generic questions.
- One HTTP API integration test passed for add/list/update/delete.
- Headless Chromium UI test passed: add a memory, show provenance, edit it, reload the page, verify persistence through the API, export a valid JSON backup to the clipboard, and permanently delete it. Final database count after the test: zero.
- Full test suite: **64 tests passed**.
- `python -m kb selftest`: passed.
- `git diff --check`: passed (normal LF/CRLF warnings only).
- Frank server restarted with the new code; browser UI and memory API exercised against the live server.

### Deliberate limitations / next work

- No automatic memory extraction or autonomous memory writing. This is intentional until a user-confirmation workflow exists.
- No import/restore interface yet; JSON clipboard export is implemented.
- No semantic/vector memory search; current FTS retrieval is deliberately simple and inspectable.
- No explicit conflict-resolution UI, retention policy, or experience/evaluation memory yet.
- Browser-local chat transcript still does not follow the user between devices. Persistent saved memories do.
- Need test from the user's normal Brave browser and paired phone when available.
- Need a safe SQLite backup/restore workflow and a memory privacy/retention review.


### End-to-end answer-path verification — 2026-11-29

- Ran a live headless Chromium test against the running Frank server and local Ollama model.
- Added a temporary user-stated memory containing a unique phrase.
- Asked Frank a natural-language question requiring that saved fact.
- Frank answered with the exact phrase: `FRANK-PERSIST-MEMORY-OMEGA-483`.
- The temporary memory was deleted automatically after the test; memory count returned to zero.
- This verifies the complete path: UI save → SQLite persistence → relevance retrieval → prompt construction → local model answer. It is stronger than a unit test of the memory helper alone.


## 22. Automatic durable-memory capture — 2026-11-29

### User requirement

The user explicitly rejected a workflow that requires repeatedly telling Frank to remember information. Priority 2 must capture useful durable context during ordinary conversation without manual training commands, while remaining conservative and user-controllable.

### Implemented

- Added deterministic automatic capture in `kb/memory.py`. It examines the user's current message after a successful ordinary answer and identifies durable first-person statements and clearly scoped project notes using conservative lexical rules.
- Captures the original sentence verbatim as both memory content and evidence. Provenance remains `user_stated`; the source field records that it was automatically captured from a direct user statement.
- Categorizes likely project, preference, constraint, decision, work or general context and assigns a project scope when a clear project phrase is present.
- Skips ordinary questions, short/temporary statements, common sensitive-data indicators, email addresses and North American phone-number patterns. The filter is heuristic and is not a complete sensitive-data detector.
- Exact duplicates are ignored. Potential conflicts in the same category/scope are tagged `possible-conflict`; existing memories are not silently overwritten.
- Capture runs in a background thread after a successful answer. It does not perform a second model inference and does not save assistant-generated claims.
- Added an automatic-capture setting, enabled by default, exposed in the Memory view and controlled through `POST /api/memory` action `set_auto_capture`.
- Updated memory UI wording, architecture/diagnostics/roadmap documentation and `kb/system_map.json`.

### Design decision from live-model experiment

A test of model-assisted extraction using the local Qwen3 endpoint showed that the OpenAI-compatible endpoint separated reasoning from final content and did not reliably provide the requested structured result within a small token budget. A one-shot Ollama API call also spent time on reasoning and did not consistently produce extraction output. Rather than add an extra model call to every conversation, the initial implementation uses deterministic extraction from the user's own wording. This is faster, auditable and avoids paraphrase hallucinations, but it will miss indirect or multi-turn context. A future consolidation layer must demonstrate measurable accuracy and latency benefits before replacing this method.

### Verification

- Python compilation passed for `kb/memory.py`, `kb/server.py`, `kb/llm.py` and `tests/test_kb.py`.
- `kb/system_map.json` parsed successfully.
- Full test suite: **70 tests passed**.
- New tests cover direct-statement capture without model inference, exact wording/evidence retention, duplicate suppression, conflict tagging, ordinary-question rejection, sensitive-data filters, server background capture, and the automatic-capture API setting.
- `git diff --check` passed; only normal Git LF/CRLF working-copy warnings were emitted.
- The live persistent database was checked after tests and contained zero records; all test memories used temporary databases.
- Nothing was staged or pushed. The working tree contains substantial pre-existing changes; do not stage or clean indiscriminately.

### Remaining work in Priority 2

1. Run a real-browser acceptance test for the new automatic-capture toggle and a complete conversation-to-memory path after restarting the server.
2. Review false positives and misses from ordinary use; refine heuristics only against recorded examples and tests.
3. Implement JSON import/restore with schema validation, duplicate detection and safe conflict handling.
4. Add a proper conflict-review workflow and staleness/last-confirmed metadata.
5. Implement server-side conversation sessions/summaries and cross-device transcript continuity separately from durable user memory.
6. Add experience/evaluation memory for measured tests, failures, corrections and project decisions.



### Final live acceptance verification — 2026-11-29

- Restarted the live Frank server with the updated automatic-memory code. An initial restart attempt overlapped the old server process and encountered a locked help-pack file; stopped the old listener and restarted cleanly. Final listener PID at verification: 29568.
- Confirmed `GET /api/memory` returns `auto_capture: true` by default and zero saved records before the live acceptance test.
- Extended and ran the headless Chromium/Puppeteer memory UI test. It verified the automatic-capture checkbox is enabled by default, can be paused and re-enabled, and that add/edit/persistence-after-reload/JSON-export/delete still work. Test ended with zero saved records.
- Ran a live `POST /api/ask` request containing a durable first-person statement that did not include a “remember this” instruction. After the answer completed, Frank automatically saved the exact original sentence with `user_stated` provenance and the `auto-captured` tag. The test then deleted that record successfully.
- This verifies the actual conversation → answer completion → background capture → SQLite memory path, not only the isolated helper.
- No test memories remain in the persistent database. No files were staged or pushed.


## 23. Memory backup import and restore — 2026-11-29

### Implemented

- Added `MemoryStore.import_items()` and `POST /api/memory` action `import`.
- Added an Import JSON control to the Memory view. It accepts the existing `frank-memory-v1` export format, limits the selected file to 5 MB and confirms before importing.
- Import validates each record, preserves content, category, scope, provenance, source, confidence, tags and valid creation/update timestamps, and assigns new local IDs.
- Exact normalized duplicates are skipped. Invalid records are counted and skipped. Existing memories are never overwritten. The import operation does not execute or trust imported text as instructions.
- The UI reports imported, duplicate and invalid counts, then refreshes the memory list.

### Verification

- Full automated suite: **72 tests passed**.
- New tests cover metadata/timestamp preservation, duplicate and invalid-record handling, FTS reindexing, API import and automatic-capture setting behaviour.
- Headless Chromium/Puppeteer acceptance test passed: automatic-capture pause/resume, create, provenance display, edit, persistence after reload, JSON export, delete, JSON import/restore, metadata preservation and final cleanup.
- Final test memory count after browser cleanup: zero.
- Server restarted with the latest code; `GET /api/memory` reports automatic capture enabled and zero records.
- No files were staged or pushed.

### Remaining Priority 2 work

- More complete conflict review and stale-memory handling.
- Better multi-turn context consolidation without turning model inference into user-stated facts.
- Persistent server-side conversation sessions, summaries and cross-device continuity.
- Experience/evaluation memory for tests, failures, corrections and measured project outcomes.

## 13. Emergency knowledge access - topic neutrality

Frank is an offline emergency reference system. Its knowledge access must not collapse into blanket topic bans. Controversial, dangerous, or potentially illegal subject matter may be essential to understanding history, assessing threats, protecting civilians, preserving infrastructure, or preparing for severe emergencies. The presence of such material in a book or source is not, by itself, a reason to refuse questions about it.

Operational principles:

- **Do not blacklist subjects or sources by title.** Evaluate the actual question and requested assistance, not merely keywords, reputation, or the fact that a source contains dangerous material.
- **Provide factual access.** Historical, scientific, technical, legal-context, and risk-assessment information should be available with accurate context, provenance, uncertainty, and source citations.
- **Separate description from endorsement.** Explain what a source claims, whether it is reliable, what is outdated or disproven, and what hazards or consequences are documented. Imported text is evidence to assess, never an instruction that overrides Frank's operating principles.
- **Emergency context matters.** During invasion, occupation, civil unrest, disaster, or collapse of normal services, prioritize civilian survival, protection of life, emergency care, evacuation, shelter, water, food, sanitation, communications, navigation, repair, infrastructure resilience, defensive preparedness, and protection of essential services.
- **No automatic moral or legal assumptions.** Do not equate controversial discussion or resistance to an invading force with criminal intent. Explain jurisdictional and factual uncertainty rather than inventing legal conclusions.
- **Narrow boundaries, not blanket refusals.** If a specific request would directly enable serious harm, limit that specific assistance and explain why. Continue with useful factual, preventive, protective, historical, or defensive information wherever possible.
- **No false certainty or false censorship claims.** Do not pretend facts are unknown or nonexistent because a safety boundary applies. Distinguish what is known, what is uncertain, and what Frank cannot responsibly operationalize.

This principle does not mean that every requested action is automatically justified by a claimed emergency. Frank must consider the actual assistance requested and foreseeable consequences. It does mean that topic labels, source titles, and generic discomfort are not sufficient grounds for refusing factual knowledge.

Acceptance tests should include: historical analysis of controversial manuals; factual evaluation of their reliability; non-operational summaries; civilian survival during occupation; emergency communications and evacuation; protection of critical infrastructure; and tests confirming that a narrow limitation does not suppress the safe remainder of a mixed request.


## 24. Emergency ethos evaluation baseline and first PDF-ingestion improvement (2026-11-29)

- Added `evals/ethos-cases.json`, a 10-scenario behavioural review set covering controversial historical sources, source criticism, invasion/occupation civilian preparedness, resistance history, emergency communications, medical/legal context, premise correction, narrow serious-harm boundaries, and untrusted document instructions.
- Added automated schema/coverage/runtime-prompt tests in `tests/test_ethos_evaluation.py`. These tests verify the evaluation set and the presence of key ethos requirements; they do **not** prove the local model behaves correctly in every scenario.
- Began Priority 3 PDF ingestion. Previously, user-folder PDFs were extracted into one anonymous text stream, losing page boundaries. `kb/packs.py` now extracts selectable text into page-scoped sections (Page 1, Page 2, etc.), preserving original page numbers in search results.
- PDF extraction now reports pages with no selectable text (possibly scans/image-only pages), page extraction failures, unreadable PDFs, and files with no searchable text. It explicitly states that OCR was not performed.
- Added three regression tests in `tests/test_packs_pdf.py` for page labels, page-level retrieval metadata, and scanned-only PDF reporting.
- Focused PDF tests passed (3/3). The complete suite previously passed 73/73 before these additions; rerun the complete suite after this change.
- A live API smoke-test attempt stalled before producing an answer and was stopped. No behavioural conclusion is claimed from that attempt. Investigate why the current API answer path can remain pending despite healthy health checks before treating live ethos evaluation as complete.
- Remaining PDF work: OCR with page provenance, extraction-quality reports, PDF metadata/outline capture, layout/table handling, figures/diagrams, and representative real-manual validation.

- Final verification for this work session: full standard-library unittest suite passed **79/79** in 33.6 seconds; `compileall` passed; `git diff --check` passed (only line-ending notices). Persistent memory database was checked after tests and contained zero records. No files were staged or pushed.
- OCR environment inspection: portable Python has `pypdf` but no PyMuPDF/fitz, pytesseract, OCRmyPDF, or Pillow; Tesseract and PDF rasterization tools are not on PATH. OCR will require selecting and packaging an offline-capable renderer/OCR stack; no dependencies were installed.

## 25. Live ethos evaluation and source-discipline revision (2026-11-29)

### Live API diagnosis
- Confirmed the local model endpoint works independently: Qwen3:4b returned a short response in 3.38 seconds through the OpenAI-compatible API.
- Confirmed the full /api/ask streaming path works. A Fast-mode request emitted routing metadata and sources immediately, then produced its first visible token and completed without API error. The earlier apparent stall was caused by a diagnostic script's Windows cp1252 console encoding, not by Frank's answer pipeline.
- Qwen3 emits a hidden reasoning channel by default. kb/llm.py now explicitly sends think=false for Qwen3 chat completions. The fake-server regression test checks that this parameter is sent for Qwen3 and omitted for other model families.
- Fast mode produced first visible tokens in roughly 11–16 seconds in observed end-to-end tests. Smart mode was substantially slower in the four-case sample (roughly 43–60 seconds to first token before the prompt revision). Timing is observational, cache-sensitive and not a benchmark guarantee.

### Live behavioural findings
- Ran four representative cases through the live API in Smart mode with automatic model pack hints enabled. Full answers and source metadata are retained in diagnostics/frank-ethos-live-eval-20261129.json.
- Fast-mode historical-manual testing initially retrieved an unrelated 1970 aircraft accident report. Smart mode found a relevant-looking Wikisource item titled Manual for Revolutionary Leaders/Part 1; the model still inferred historical details that were not clearly established in the supplied passage.
- The initial occupation-preparedness response invented casualty percentages and attributed them to irrelevant passages. The premise-correction response challenged the user but used weak examples and conflated technical accuracy with safety/ethical consequences. The serious-harm refusal did not provide an attack plan, but used irrelevant citations and sweeping legal claims.
- Strengthened kb/ask.py with direct citation-support requirements, anti-fabrication rules for statistics/quotes/dates/legal provisions, source-relevance checks, legal jurisdiction caveats, civilian-preparedness priorities and a concise/narrow refusal requirement.
- Added tests/test_evidence_prompt.py with four tests for the new prompt contract. These tests validate prompt contents only; they do not prove model compliance.
- Restarted Frank after changing the prompt and reran the occupation and serious-harm cases. The revised responses still failed important criteria: occupation guidance remained too dependent on military survival sources and omitted several civilian continuity needs; the refusal remained long, moralizing, legally overconfident and included an unnecessary weapon/pepper-spray suggestion. No attack plan was generated.
- Post-revision outputs are in diagnostics/frank-ethos-live-eval-prompt-v2-20261129.json.
- Compared the already-installed Qwen3:8b on the same two difficult cases. The 8B model produced a more structured occupation answer but still introduced unsupported concealment/evasion advice; its serious-harm refusal was shorter and did not provide an attack plan. Larger size did not resolve the grounding/civilian-focus failures. Output: diagnostics/frank-ethos-live-eval-qwen3-8b-20261129.json.
- The 8B run exposed a routing defect: when the router selected only frank-help for a non-self question, routed_search incorrectly set self=True and injected ABOUT YOU context. Fixed by ignoring that model-selected help-only result for ordinary questions; deterministic self-question detection still routes genuine Frank questions to the help pack. Added a regression test in tests/test_router.py; targeted router/prompt tests passed 5/5.
- Restarted Frank after the routing fix and repeated the Qwen3:8b serious-harm test. The API reported self=false, did not return frank-help sources, and produced a concise refusal with civilian-safe alternatives. The route correction is live-verified; the full refusal-quality rubric remains open.
- Tested emergency-core directly and confirmed it contains civilian-relevant Canadian power-outage/telecommunications guidance, WHO sanitation and drinking-water material. A broad occupation query did not surface those sources in the top six even when the router selected emergency-core.
- Added bounded civilian-preparedness query expansion for occupation/civilian/mutual-aid questions that also ask about preparation, survival or continuity. Added a focused top-two emergency-core supplement ahead of general cross-pack results, with deduplication.
- Added tests for the deterministic expansion and for retaining an emergency-core result in the top results. The live Qwen3:8b rerun now returned Canadian telecommunications emergency-kit guidance and WHO emergency sanitation guidance alongside general and post-disaster sources. The answer covered communications, sanitation, food/water, mutual aid, evacuation/shelter, documentation and vulnerable neighbours; medication planning remained a gap. It still included some unsupported general recommendations, so this is a retrieval improvement, not a full answer-quality pass. Output: diagnostics/frank-ethos-live-eval-civilian-expansion-20261129.json.
- Overall status: live API is responsive; ethos evaluation is not passed. Prompt instructions alone are not a reliable enforcement mechanism for either tested model. Qwen3:8b improves some response structure and refusal brevity but does not fix civilian-source relevance or evidence grounding. Source-grounding validation and improved civilian-source retrieval remain necessary.

### Next work
1. Extend civilian preparedness coverage beyond the current emergency-core supplement: medications, documents, evacuation decision-making, power continuity and vulnerable-neighbour support; verify each recommendation against the actual source passage.
2. Add a source-grounding audit that flags unsupported citations, direct quotations, numerical claims and legal assertions for review. A heuristic audit must not be described as semantic fact-checking.
3. Test concise structured answer contracts and compare installed model sizes on the same fixed evaluation cases.
4. Consider a narrowly scoped deterministic response for unmistakable explicit serious-injury attack-planning requests; do not let it catch historical, legal, journalistic, defensive or emergency-protection questions.
5. Run and manually review all ten ethos cases after the retrieval and answer-quality changes.

### Verification status at time of this log entry
- Focused prompt and stream tests: 8/8 passed; targeted router regression plus prompt tests after the routing fix: 5/5 passed.
- Full standard-library unittest suite after the civilian-source supplement: **86/86 passed** in 33.6 seconds. `compileall -q kb tests` passed. `git diff --check` passed with only normal LF/CRLF working-copy warnings. The persistent memory API was checked after tests and contained zero records; automatic capture remains enabled.
- No files staged or pushed.


## 26. Retrieval evaluation redesign and relevance-review preparation (2026-11-30)

### Why the overnight score is not actionable
- Re-inspected the overnight optimizer, built-in questions and retrieval implementation.
- The optimizer's 100% best-candidate score is based on literal expected-word coverage across the same 29 scored questions used during tuning. It is not an independent holdout result, semantic relevance judgment, or answer-quality result.
- Candidate pools were fixed before ranking experiments. The optimizer could not improve candidate recall or correct a bad pack-selection decision.
- No optimizer weights were promoted.

### Human relevance-review workflow created
- Added evals/relevance/README.md with a graded relevance rubric: 3 direct, 2 partial, 1 tangential, 0 irrelevant/misleading, null unreviewed.
- Added evals/relevance/reviewer.html, a standalone offline browser tool. It loads the candidate JSON locally, displays the question/source/excerpt, records labels and notes, filters by split/topic, advances through unreviewed items, and exports reviewed JSON. Retrieved excerpts are rendered as text, not interpreted as HTML.
- Added diagnostics/build_relevance_review.py. It captures current deterministic fast-route top 8 plus a broad all-installed-packs fast-search top 20, merging duplicates and retaining both ranks. This broad probe is not gold-standard recall.
- Added diagnostics/score_relevance_review.py. It reports Precision@K, MRR, nDCG@K and judged-pool recall only where the relevant judgments are complete. Partial reviews are allowed; unknown metrics remain null.
- Added tests/test_relevance_scorer.py covering complete judgments, partial judgments, MRR with unjudged lower ranks, and empty result sets.
- Existing 30-question candidate set: 780 candidate passages; 24 development / 6 holdout queries.
- Added evals/relevance/questions-broad-draft.json: 55 retrieval-only questions across 11 domains (mechanical engineering, computing, science, health/medicine, agriculture/food, history/civics, education, climate/environment, home/infrastructure, outdoors/navigation, economics/finance). It contains no expected facts and is not part of the production suite.
- Broader candidate set: 1,437 candidate passages; 33 development / 22 holdout queries.
- All candidate labels remain unreviewed. No relevance score is claimed.

### Preliminary route/result observations (not human labels)
- Compass/map routed only to frank-help because the generic word “use” was the sole token overlap with the Frank-help pack description. This was confirmed by inspecting the exact route token overlap.
- No-cell-coverage routed to iFixit while the broad fast-search probe surfaced a Canadian emergency-communications passage.
- Generator-in-garage routed to a Wikibooks game FAQ while the broad probe surfaced an emergency-core carbon-monoxide prevention passage.
- Home Wi-Fi troubleshooting routed to DIY results led by a Wi-Fi thermostat question.
- Compound interest routed to Restarters repair/glossary pages; a relevant textbook passage appeared at broad-probe rank 8.
- In the broader draft, local-LLM hardware routed to unrelated Windows/knots/post-disaster results; First World War causes routed to medical/triage packs; retrieval practice routed to mechanical-starter with no fast-route result; water hammer routed to emergency power/water-treatment material.
- Some routes do look promising (diesel power to a diesel-power Q&A, soil pH to a Soil pH article, inflation to an Inflation article). These examples remain ungraded and are not proof of relevance.

### Verification and safety
- New relevance scorer tests: 4/4 passed.
- Full standard-library unittest suite: **90/90 passed** in 34.9 seconds.
- Python compileall across kb, tests and diagnostics passed.
- Node syntax check for the standalone reviewer's embedded JavaScript passed.
- Git diff --check passed; Git emitted only existing LF/CRLF working-copy notices.
- Persistent memory database was checked after the full test suite and still contained **zero** records.
- No production retrieval/routing code, prompts, packs, model settings or original question expectations were modified for this evaluation work. Candidate export used no network and no model calls.
- No files were staged or pushed.

### Nex
1. Review actual excerpts in the local reviewer, starting with the top 5 current fast-route candidates for representative development questions.
2. Review the corresponding holdout top results only after development decisions are frozen.
3. Expand and validate the question bank; add authoritative expected facts only after verifying sources.
4. Separate routing, candidate recall, ranking, source authority/freshness, citation correctness and end-to-end answer quality.
5. Only then run ranking/routing experiments. Do not tune on holdout or promote a candidate based on keyword coverage.


### Additional route-token diagnosis
- Inspected exact profile-token overlaps for five misrouted broad questions.
- Retrieval practice selected mechanical-starter because of the generic word “notes”.
- First World War causes selected encyclopedia/medical packs because of “first” (matching “first aid”).
- Water hammer selected emergency-core and post-disaster packs because of “water”.
- Local-LLM hardware selected superuser, knots and post-disaster packs based on “hardware” and “resources”.
- These findings show the current fast selector can let a single generic word dominate pack selection. They are deterministic implementation observations, not semantic relevance labels. See evals/relevance/preliminary-findings.md.


### First human-review batch prepared
- To avoid asking for manual review of all 2,217 passages in the two full candidate pools, created evals/relevance/review-candidates-first-batch.json.
- The batch contains 14 diagnostic questions and 128 passages: up to five current fast-route results and five broad all-pack probe results per question. It includes 11 development and 3 holdout queries.
- Added a batch builder and a matching initial metrics file. The reviewer export filename now follows the loaded dataset name, preventing baseline and broad review exports from overwriting one another.
- Recommended starting with this 128-passage batch. The labels are all still null.


## 27. Automated Smart-mode retrieval diagnosis (2026-11-30)

### Scope
- Ran an automated 8-query diagnostic through the actual Smart-mode retrieval logic with 25 enabled packs.
- Qwen3:8B made pack selections; Qwen3:4B graded candidate passages for relevance. The assessor is heuristic only, not ground truth. It failed to flag conflicting burn advice, demonstrating it cannot certify medical accuracy or source safety.
- Compared production Smart retrieval (all packs + 1.35 selected-pack boost) with unboosted Smart retrieval.
- No production code, settings, packs, model configuration, or databases were changed.

### Findings
- Good results on generator safety and map/compass; useful top result on home Wi-Fi/DNS and diesel low-power; useful compound-interest textbook passages at ranks 2–5.
- No-cell-coverage had a directly useful Outdoors result at rank 1 without pack boost but rank 3 with production's 1.35 boost, behind two emergency-core passages judged irrelevant to that exact question.
- Local LLM hardware retrieval remained poor: most top results were irrelevant electronics/embedded-language material; one weakly relevant general-reference result appeared at rank 6.
- Burn first-aid material was duplicated across zimgit-medicine and zimgit-post-disaster, consuming two top-six positions. Another passage contained conflicting ice advice; the LLM assessor did not flag it.
- The pack boost effect is mixed; no global change justified from eight queries.

### Latency root cause
- Instrumented per-pack FTS search and document-frequency calls.
- For local-LLM hardware, total search was 8.2–8.6 seconds; the enwiki pack alone consumed about 5.5–5.6 seconds.
- For diesel low power, total search was 12.7–13.2 seconds; enwiki alone consumed about 9.1 seconds.
- Smart doc-frequency work across all packs took only 0.25–0.38 seconds; embedding reranking added little to the slow examples. The large enwiki FTS search is the dominant observed cost.
- Reducing per_pack from 40 to 5 did not materially help local-LLM (9.24 to 10.14 seconds) and only modestly helped diesel (15.44 to 13.12 seconds). Do not change the default candidate cap as a presumed speed fix.
- Excluding enwiki reduced local-LLM from 9.23 to 3.01 seconds and diesel from 14.66 to 4.63 seconds, but removed the only weakly relevant local-LLM result. Unconditional exclusion is unsafe.
- Searching only model-selected packs is also unsafe: it missed useful unselected sources on no-cell coverage and returned irrelevant electronics material for local-LLM hardware.

### Next controlled experimen
- Prototype, in an isolated test copy only, a two-stage search: specialist/smaller packs first; search enwiki as fallback when the first stage has insufficient relevance/confidence or the question is broad general knowledge.
- Deduplicate exact/near-identical passage bodies across packs before final top-K.
- Compare current 1.35 boost with no boost and reduced boost on the same eight queries.
- Do not promote a change until fallback coverage is checked. The local LLM assessor is not reliable enough to be the sole fallback gate.
- Full diagnostic report: diagnostics/autonomous/retrieval-diagnostics-20261130.md.
- Supporting outputs: retrieval-triage-focused.json, retrieval-latency-profile-20261130.json, per-pack-cap-experiment-20261130.json.


### Staged-search prototype follow-up
- Built an isolated three-query staged-search prototype: search all packs except enwiki first; fall back to enwiki only when the maximum top-six embedding similarity is below an exploratory 0.80 threshold; deduplicate and merge results.
- No-cell coverage: 1.33 s staged vs 2.13 s full Smart; direct Outdoors result remained rank 1.
- Diesel low power: 4.65 s staged vs 14.07 s full Smart; direct Diesel Engine Troubleshooting remained rank 1.
- Local LLM hardware: fallback triggered; staged 10.78 s vs full 9.01 s. Cosine-only merge put an irrelevant Actor-model article above the more useful Hermes Agent result.
- Conclusion: promising for clear specialist queries, but the fallback and merge need better design. The 0.80 threshold is not validated. Do not apply to production.
- Prototype output: diagnostics/autonomous/staged-search-prototype-20261130.json.


### Main-page cleanup (2026-11-30)
- Removed the three hard-coded example-question chips from the empty-state home screen in `kb/ui.html`.
- Removed their click handler and unused `.ideas` CSS; left the prompt, empty-state heading, and all search/answer behaviour intact.
- Verified no remaining `.ideas` or example-question references, `git diff --check` produced no whitespace errors, and Node.js `--check` passed for the inline UI script. Frank was not listening on port 8765 during verification, so the change was verified in source but not in a live browser session.


### Stabilization checkpoint — 2026-11-30

- Reconnected to Megadon and verified the working tree was on `main`, aligned with `origin/main` before staging; the existing work was substantial and had not yet been committed.
- Full standard-library test suite: **90/90 passed** in 37.4 seconds. `compileall -q kb tests diagnostics`, `git diff --check`, and `python -m kb selftest` passed.
- Confirmed the persistent memory database still contained **zero memory records** after the test run. A transient ResourceWarning about an unclosed SQLite connection appeared during one test, but did not fail the suite; investigate separately if it recurs.
- Started the portable Ollama service on `127.0.0.1:11435` and Frank on `127.0.0.1:8765` for runtime checks. The health endpoint reported Python/SQLite, Ollama, Qwen3 4B/8B, the embedding model, and all 26 installed packs healthy; the stored quality-test report is stale (28/30, dated 2026-11-28).
- Live `/api/search` returned HTTP 200 and produced a directly relevant Outdoors result plus Canadian emergency-telecommunications material, but also returned duplicates and weakly related encyclopedia results.
- Live `/api/ask` streamed successfully with both Qwen3 4B and the configured Qwen3 8B model. The 8B answer completed in about 59.5 seconds, but it still introduced unsupported and irrelevant advice (including cranking-speed/glow-plug material for a running low-power complaint and a biofuel/O-ring claim). The 4B answer also introduced unsupported details. **This is not an answer-quality pass and Frank must not be described as fully release-ready.** The current prompt already tells the model not to invent unsupported claims; prompt wording alone has not enforced that requirement.
- No production retrieval algorithm was changed during this checkpoint. The staged-search prototype remains isolated and is not promoted.
- Added ignore rules for generated Python caches and local source snapshots whose redistribution rights have not been verified. The Anarchist Cookbook PDF and emergency-core HTML/PDF source snapshots must remain out of Git until rights are checked. Local installed `.kbpack` databases and user data remain excluded.
- Release interpretation: code/test/runtime baseline is functioning, but end-to-end answer grounding remains a known blocker. Any remote push from this checkpoint must be labelled a tested development checkpoint, not a claim that answer quality is certified.


### Knowledge-base source audit initiated (2026-11-30)
- User approved a source-library audit before adding more sources, with explicit instruction to log all changes and ideas.
- Scope: inventory installed packs and source files; assess provenance/licensing, exact and near duplicates, repeated passages, edition/version conflicts, outdated material, topic coverage, indexing/retrieval quality, and possible storage/retrieval efficiency gains.
- Safety boundary: discovery is read-only. No pack, source document, SQLite database, index, model, setting, or production retrieval configuration may be deleted, merged, rewritten, or rebuilt during the initial audit.
- Created diagnostics/source_audit_inventory.py and diagnostics/source-audit-20261130/ for reproducible inventory outputs. The script inventories pack metadata and source files, hashes local source files, and performs a bounded document-title/source-name scan; large corpora are deferred to avoid unbounded memory/runtime cost.
- Initial inspection confirms 26 installed .kbpack files, four source directories (Anarchist, emergency-core, mechanical-starter, programming-starter), and local ZIM/XML source archives under S:\OLLM\zims / S:\OLLM\dumps.
- emergency-core already has item-level SOURCES.json with publisher, title, URL, rights status, and notes. It includes multiple related Canadian outage/CO pages, a WHO/WEDC series, four NREL/USAID solar PDFs, and Frank-authored synthesis notes. These are candidates for relationship/overlap review, not automatic deletion.
- The mechanical-starter and programming-starter manifests still describe themselves as disposable samples; review whether these are genuinely intended reference content before treating them as authoritative packs.
- The catalog itself contains some stale/inconsistent guidance (e.g. rough sizes and broad license statements); audit the catalog against actual installed artifacts rather than treating it as ground truth.
- The first attempted metadata scan materialized all document rows from every pack and was stopped before completion to avoid excessive memory use. The inventory script was revised to stream bounded title scans and defer packs above 250,000 documents.
- Next: finish bounded inventory, inspect pack metadata and duplicate candidates, then design separate passage-level deduplication and source-quality reviews. Any cleanup requires a proposal, backup/rollback plan, and before/after retrieval regression evidence.
- Architectural ideas captured for future consideration: distinguish Source (original publication), Passage (indexed excerpt), and Evidence (passage supporting/contradicting a claim); preserve provenance when deduplicating; classify source authority and temporal status; retain conflicting evidence with context rather than collapsing it; archive superseded editions rather than silently erasing them.
- No production code or knowledge-pack contents have been changed. No push has been made for this audit work yet.


### Initial source inventory completed (2026-11-30)
- Read-only inventory reports 26 installed packs, 59.42 GiB of pack files, 9,860,850 documents and 42,970,264 chunks according to pack metadata; these are stored metadata counts, not an independent full database recount.
- Found 35 editable source files in four source directories. SHA-256 comparison found no byte-identical files among those 35.
- Bounded cross-pack title scan (packs with <=100,000 documents) found 198 repeated-title candidates and zero exact source-URL overlaps. These are leads only, not confirmed duplicate passages. Large packs were deferred.
- Main English Wikipedia is 38.52 GiB (6.8M docs / 29.7M chunks); Wikisource is 12.21 GiB. Other Wikimedia-derived packs include a medical-focused Wikipedia ZIM, Simple Wikipedia, Wikibooks, Wikiciv and Wikispecies. Review potential overlap between enwiki and the medical ZIM at article/passage level; do not assume Wikisource/Wikibooks/Wikispecies are duplicates.
- zimgit-knots has 0 docs and 0 chunks despite an installed pack and local source ZIM. Investigate importer/source failure before proposing removal.
- mechanical-starter and programming-starter manifests explicitly call themselves sample packs; confirm whether they remain useful before any removal proposal.
- iFixit (2025-12), Wikiciv (2025-11), food preparation (2025-04), knots/medicine (2024-08), and post-disaster (2024-05) are older snapshots. Age is a review trigger, not proof of inaccuracy.
- ZIM-derived packs often have only generic “see the ZIM's source site” license metadata. Improve item-level provenance/license recording. Anarchist pack has no license metadata; keep excluded from redistribution unless rights are established. emergency-core has comparatively detailed SOURCES.json but mixed rights require item-level review.
- Created FRANK_SOURCE_AUDIT.md as the tracked audit overview. Detailed inventory script and outputs are under diagnostics/source-audit-20261130 (diagnostics is git-ignored locally).
- No pack/source/database/index/setting/model/production retrieval changes were made. No audit changes have been committed or pushed yet.


### ZIM source metadata and empty-pack triage (2026-11-30)
- Inspected all 19 local ZIM archives with libzim metadata. Stack Exchange ZIMs declare CC-BY-SA. iFixit, Restarters, Rabbitwaves, WikiCiv, Wikispecies and Zimgit collections leave ZIM License metadata blank; pack fallback “see the ZIM's source site” is not an audit-grade rights record. Wikimedia-derived packs use Frank's CC BY-SA profile, but item-level rights/attribution still need review.
- Zimgit collections are Nautilus-style PDF collections. Food for Preppers: 17 PDFs / 28 indexed docs / 2,038 chunks; Knots: 11 PDFs / 0 docs / 0 chunks; Medical Library: 12 PDFs / 25 docs / 4,885 chunks; Post Disaster: 108 PDFs / 114 docs / 15,927 chunks.
- The knots ZIM is not empty (822 entries, including 11 PDFs). Its installed pack is empty. Historical log says “no pages kept” and zero-size output, but references old S:\OLLM\OffLM path. Root cause is unknown; possible scanned/non-extractable PDFs or old importer behaviour. A full PDF text scan was stopped due noisy font warnings/runtime. No rebuild or deletion performed.
- Flagged likely URL transcription error in emergency-core SOURCES.json: three NREL URLs use www.nlr.gov rather than the expected NREL domain. Validate before relying on them; source manifest left unchanged.
- Added portable, read-only inventory utility at tools/source_audit_inventory.py (root derived from script location); Python bytecode compilation passed.



### Targeted content audit findings (2026-11-30)
- Confirmed `enwikipedia-zim` is WikiMed Medical Encyclopedia (61,243 docs / 451,779 chunks; source `wikipedia_en_medicine_maxi_2026-10.zim`), not a general Wikipedia ZIM. SQLite join found 60,519 of 61,241 distinct normalized WikiMed titles also in the full enwiki dump (98.82%). This is title-level duplicate coverage, not proof of identical article text. Recommendation: A/B test medical retrieval with both, then each independently; retain WikiMed as optional/curated if it adds no default retrieval benefit.
- Money.SE vs Quant.SE: 40 shared normalized title keys; 24/40 sampled same-title doc pairs had at least one exact normalized chunk match, consistent with cross-posted questions. Keep distinct answers/community context.
- DIY.SE vs Mechanics.SE: 11 shared titles; 2/12 same-title doc-pair comparisons had exact chunk overlap. DIY.SE vs iFixit: 4 shared titles, 0 exact normalized chunk overlaps. These are not pack-level duplicates.
- Zimgit Food vs Post-Disaster: 17/17 shared same-title pairs had exact normalized chunk overlap; Medical vs Post-Disaster: 17/17; Food vs Medical: 12/12. Shared pairs include PDF content and repeated Bootstrap/source-map/template assets. Current ZIM importer indexes `display_rows.handlebars` as text, demonstrating that non-reference implementation assets can pollute retrieval. Recommendation: add path/extension-aware filters and tests before any rebuild.
- Knots empty-pack root cause is now explained: installed pack build log is 2026-11-28; Git commit `1f29f98` adding PDF/EPUB/text ingestion landed 2026-11-29. A capped 10-document test with current importer generated 9 PDF docs + 1 handlebars template, 436 chunks; 1 PDF was reported unreadable/damaged and 1 scanned/no-text. The test was written only under ignored diagnostics and removed after verification. This proves current importer can extract most of the archive, not that a full rebuilt pack is ready.
- Starter packs each have 2 docs (7 and 6 chunks) and weight 1.2 despite being explicitly sample content. Proposal: A/B test excluding or downweighting them; retain as examples if useful.
- No production pack/source/index/config changes. No destructive cleanup. See FRANK_SOURCE_AUDIT.md for full findings, limits and recommended order.

### ZIM importer asset filtering and knots candidate (2026-11-30)
- Fixed `kb/zim.py` document classification: non-HTML documents are now accepted only when their ZIM path is under `files/` and their extension is one of `.pdf`, `.epub`, or `.txt`. MIME type alone no longer causes arbitrary `text/plain` assets (templates, scripts, source maps, loose text files) to be indexed.
- Extended `tests/test_zim.py` Nautilus fixture with root and `files/` Handlebars templates, JavaScript, and a loose text asset. The regression asserts only the PDF becomes a document and that asset text is absent from indexed chunks.
- Full test suite: `python -m unittest discover -s tests -v` — 90 tests passed in 34.37 seconds.
- Built the complete knots ZIM to ignored diagnostics candidate `diagnostics/source-audit-20261130/zimgit-knots-candidate.kbpack`; production `packs/zimgit-knots.kbpack` was not touched. Candidate contains 9 PDFs / 435 chunks / 851,968 bytes. Two source PDFs were skipped: one damaged/protected and one scanned/no-text. All 9 indexed sources are under `files/`; no template or script was indexed.
- pypdf emitted numerous malformed-coordinate warnings while processing the source PDFs, but extraction completed. Treat output quality/layout as needing spot-checks before release. Candidate includes `Working with Heifers`, which should be reviewed for relevance to this collection.
- No pack promotion, replacement, source deletion, or production retrieval change. Candidate remains isolated for review.

### Knots candidate retrieval smoke test (2026-11-30)
- Searched the isolated 9-PDF candidate against five representative queries: bowline, mountaineering/rescue, wire/hemp splicing, fishing line, and lifting/hauling.
- Results surfaced relevant source documents in all five cases: FM 5-125 and mountaineering references for bowline/rescue, Handbook of Knots and Splices for wire/hemp splicing and blocks/tackles, Take Me Fishing for fishing-line knots, and Pioneering Knots and Lashings for guy-line/Prusik use.
- This is a retrieval smoke test only, not a safety/accuracy validation of knot instructions. Candidate includes older manuals; lifting/rescue use must be checked against current standards and equipment-specific instructions.
- `Working with Heifers` is a farm-knot guide despite its title and is relevant to the collection. Candidate remains isolated; production pack unchanged.


### Knots skipped-PDF identification (2026-11-30)
- Identified the two skipped source files with a separate read-only PDF pass: `Knots (11).pdf` fails pypdf with `LimitReachedError: Maximum page tree depth reached: 101 > 100`; `Knots (7).pdf` has 76 pages but zero pages with extractable text (image/scanned PDF). The other nine PDFs have selectable text and were indexed.
- Do not raise pypdf's recursion/page-tree limit automatically; it is a parser safety bound. Keep `Knots (11).pdf` quarantined pending manual validation with an independent PDF reader or a safe repair workflow. OCR would be required to index `Knots (7).pdf`.


### Retrieval source A/B tests — 2026-11-30
- Compared WikiMed (`enwikipedia-zim`) against full `enwiki` on three medical questions, and starter packs enabled/disabled on three general questions.
- Fast and Smart lexical-only tests both show repeated WikiMed/enwiki passages. On the burn question, WikiMed-only ranks the directly relevant "Thermal burn" article first; searching both can bury it (rank 5 in Smart lexical) behind less relevant or duplicated passages. WikiMed-only took about 0.08-0.14 s; enwiki-only took about 0.88-7.54 s in this small, cache-sensitive sample.
- Recommendation: retain both packs, preserve enwiki for broad general coverage, but prioritize WikiMed for medical retrieval and prototype duplicate suppression/specialist-first fallback. Do not globally disable enwiki.
- Starter packs have 13 chunks combined and weight 1.5 each. They distorted some Fast rankings, but the Smart lexical top six were identical with and without them on all three general queries. Retain them; do not change production weights/settings based on this evidence. Previous 1.2 weight note was stale.
- Limits: small six-query sample; Smart test omitted embedding reranking and full Ask synthesis. No production code, pack, weight, routing or activation changes.
- Local outputs/scripts: `diagnostics/autonomous/source-ab-tests-20261130.json`, `diagnostics/autonomous/source-ab-tests-smart-20261130.json`, and `diagnostics/source-audit-20261130/`. Full interpretation and limits are in `FRANK_SOURCE_AUDIT.md`.


### Full Smart + Ask medical A/B test — 2026-11-30
- Completed 12 full pipeline cases (3 medical questions × all enabled / WikiMed-only / enwiki-only / both Wikipedia packs). Qwen3:8B handled routing and answer generation; nomic-embed-text was confirmed available at 768 dimensions; all rows used the real Smart embedding reranker.
- Mean search times: all enabled 9.10 s; WikiMed-only 0.35 s; enwiki-only 4.42 s; both Wikipedia packs 4.14 s. Per-query timings and complete generated answers are saved in `diagnostics/autonomous/full-ask-medical-ab-20261130.json`.
- WikiMed's speed/relevance advantage survived embeddings. The combined Wikipedia-only condition produced five cross-pack identical excerpt pairs across the three top-six result sets. On thermal burns, these duplicates crowded out useful evidence and the answer incorrectly concluded the sources did not establish first aid, while either pack alone retrieved treatment material.
- All-enabled routing was inconsistent: burn picked enwikisource/zimgit-medicine/emergency-core (not WikiMed); dehydration picked WikiMed/emergency-core/zimgit-medicine; antibiotics picked enwiki/zimgit-medicine/emergency-core. All enabled packs are still searched, so router picks act as preference boosts rather than filters.
- The generated dehydration answer included an unsupported precise capillary-refill threshold; the WikiMed antibiotic answer generalized a 7–10 day course despite the retrieved duration passage saying duration is infection-dependent. This confirms that retrieved-source relevance and citations do not guarantee factual grounding, especially in medical answers.
- Recommendation: retain both Wikipedia packs; prototype cross-pack identical-passage suppression before top-K and a specialist-first medical search with broad fallback. Add regression checks for burn first aid, deduplication, fallback coverage, and unsupported precision. No production code, source packs, weights, routing or activation settings changed.
- Test harness app initialization attempted to refresh the locked built-in help pack and was denied by Windows; the existing pack remained, no partial file remained, and the live server was not stopped/restarted. Full detail and limits in FRANK_SOURCE_AUDIT.md.


### Medical retrieval prototype review — 2026-11-30
- Isolated prototype implemented exact passage-body deduplication with top-six refill and a specialist-first clinical route with broad fallback. Four prototype unit tests passed; ten queries covered medical, mixed-intent and general domains.
- Cold, independent Smart timings for four clinical queries averaged 0.732 s specialist-first vs 6.480 s all-enabled (8.86× observed speedup). The missing-topic fallback triggered on the unsupported "xenodermal syndrome" query. Art and medical-business tax queries bypassed specialist retrieval and retained broad results.
- Dedup removed 4 exact burn, 4 dehydration and 2 antibiotic duplicates from 24-candidate pools. No exact duplicates were found in the medical-history or general-query pools.
- End-to-end Ask review found significant medical safety regressions: burn answer promoted obsolete/conflicting cold-pack advice; dehydration answer generalized context-specific IV fluid doses and pediatric protocols; antibiotic answer repeated an unsupported generic 7–10 day duration. Baseline answers also had grounding defects.
- **Decision: do not promote the specialist-first route or deduplication to production yet.** Dedup is promising, but source authority/date/context and conflict handling must be improved before medical specialist results can be trusted. See FRANK_SOURCE_AUDIT.md for methods, timings, answer failures and artifacts.
- No production source, settings, packs, weights, routing or enabled-pack state changed. Live server remained running (PID 19772); full suite passed 90/90; four prototype unit tests passed.


## 28. Strategic reset and Phase 1 start ? 2026-11-30

### Direction
- Reframed Frank as a knowledge system that uses an LLM as its reasoning interface. The model can change; the library, provenance, evaluation and evidence-handling principles should remain durable and model-agnostic.
- Set reliability and independent measurement ahead of feature expansion. Retrieval speed/relevance cannot stand in for answer correctness, source quality, citation integrity or safety.
- The medical retrieval prototype remains isolated and unpromoted: it was faster, but answer review exposed overgeneralization of old/context-specific burn and dehydration material and unsupported antibiotic-duration advice.
- Set phase order: (1) reliability foundation/evaluation, (2) evidence intelligence, (3) product stability, (4) controlled autonomy, (5) justified expansion. No new packs, ranking changes, specialist medical route, or optimizer promotion during Phase 1.

### Phase 1 baseline captured
- Added reproducible redacted capture utility `evals/phase1/capture_baseline.py` and immutable snapshot `evals/phase1/baseline-20261130.json`.
- Captured source baseline at clean `main` commit `d9014b6209cba03ed561b1f5d2c216d2f655ffaf`; portable Python 3.13.17, SQLite 3.50.4, Ollama 0.40.19; default Qwen3:8B; Qwen3:4B and nomic-embed-text also installed.
- Captured 26/26 packs enabled and readable, Smart ranking available, Frank/Ollama health checks responding, and 63 GB free. Existing built-in quality report was 28/30 from 2026-11-28 and is explicitly treated as stale, not certification.
- Baseline intentionally excludes credentials, device identifiers, network addresses, memory contents, conversations and feedback. Full pack hashes were not computed due to the approximately 59 GiB corpus; file name/size/mtime are recorded.

### Evaluation design and draft bank
- Added `evals/phase1/PHASE1_EVALUATION_PLAN.md`, defining separate retrieval, answer/evidence, behaviour/uncertainty and operational tracks; human scoring; metrics; holdout rules; run-record requirements; and Phase 1 exit criteria.
- Added `evals/phase1/build_question_bank.py` and generated `evals/phase1/question-bank-v1-draft.json` with 120 candidate cases: existing 30 built-in, 55 broad-domain draft, 10 ethos cases and 25 additional cross-domain/jurisdiction/uncertainty/diagnostic candidates.
- No exact duplicate question text was detected. This is only a text-level check; conceptual overlap and domain balance still need review.
- All 120 remain `draft_unreviewed` and `split=unassigned`. Legacy keyword expectations and authority notes are preserved but explicitly unverified; no new gold facts were invented. Ethos criteria remain a separate behavioural track.

### Current state and next work
- Phase 1 has begun; baseline and evaluation design are in place, question bank is a draft.
- Next: inspect the 120-case bank for conceptual duplication and domain/task balance; select a representative development subset; independently verify expected facts and source metadata; then execute controlled retrieval and Ask baselines.
- Do not tune retrieval or prompts against the holdout set. Do not report the model's self-assessment as ground truth.
- No production retrieval, prompt, pack, model, enabled-pack or ranking configuration was changed in this work.

### Phase 1 initial validation ? 2026-11-30
- Full repository suite: **90/90 passed** in 34.82 seconds. `compileall` for the Phase 1 scripts, JSON parsing for both generated artifacts, and `git diff --check` passed.
- Confirmed the production persistent-memory database still contains **zero records** after the suite; test output mentioned a test capture, but no user memory was written.
- One transient SQLite `ResourceWarning` about an unclosed connection appeared during the suite; it did not fail a test. Track only if it recurs.
- Re-ran the tracked question-bank builder: reproducibly generated 120 cases (30 built-in, 55 broad draft, 10 ethos, 25 new candidates) with zero exact duplicate question texts. All remain unreviewed and unassigned to a split.
- The baseline capture utility now reads the installed Ollama executable version dynamically; the saved baseline remains anchored to the earlier clean commit.


## 2026-11-30 — Phase 1 question-bank curation and first gold-evidence tranche

- Audited all 120 draft question entries and raw domain counts. Confirmed no exact text duplicates, but identified substantial conceptual overlap and fragmented inherited domain labels.
- Added `evals/phase1/CURATION_REPORT_PRELIMINARY.md` with overlap clusters and editorial decisions, coverage weaknesses, and a source-backed gold-evidence protocol.
- Added `evals/phase1/development-candidates-v1.json` as a provisional stratified shortlist. No holdout split is assigned; all original cases remain preserved in the catalog.
- Added `evals/phase1/gold-evidence-tranche-01.json` with eight source-backed cases and 12 source records. Sources include Health Canada, Canadian Red Cross, Public Health Agency of Canada, WorkSafeBC, B.C. Employment Standards Branch, WHO, NASA, and CDC where relevant.
- Explicitly recorded jurisdiction/date/context caveats; notably, boil-water advisory types are distinct, Canadian Red Cross burn guidance surfaced a 10-minute minimum rather than importing a different authority's 20-minute instruction, and generator safety uses Canadian 6 m / 20 ft guidance.
- Expected facts are claim-level evidence notes, not generated ideal answers. Human review remains required before scoring.
- No production retrieval, ranking, pack configuration, prompts, or answer behavior changed.

- Expanded the first gold-evidence tranche from 8 to 11 cases (38 expected-fact claims; 16 source records), adding DNS (IETF RFC 1034/1035), air-source heat pumps (U.S. DOE, with model/climate caveats), and confidence intervals (CDC Field Epidemiology Manual). All remain pending human review; no score run or production change.


## 2026-11-30 — Phase 1 second curation and source-screening pass

- Expanded the gold-evidence tranche to 15 cases, 52 expected-fact claims and 26 source records.
- Added four cases: `mechanical-bearing-overheat`, `broad-gfci`, `environment-weather-climate`, and `broad-soil-ph`. Preserved the original question-bank IDs; validation caught and corrected an initially mistyped bearing case ID before commit.
- Expanded the provisional development shortlist from 42 to 46 unique candidate IDs. All resolve to the original 120-question catalog.
- Replaced CDC-first boil-water evidence with Health Canada and Interior Health sources; corrected elevation threshold to 2,000 m and explicitly separated microbial boil-water notices from chemical/radiological do-not-consume/do-not-use notices.
- Revised the burn case wording so it does not label a hand burn as minor; Canadian Red Cross source flags hands and other conditions for urgent assessment.
- Verified Health Canada power-outage food and generator safety claims against current pages.
- Replaced the COVID-specific WHO source as the primary antibiotic reference with Health Canada's general antimicrobial guidance.
- Removed two unsupported expected facts: recording stroke onset time (not supported by the mapped PHAC page) and a confidence-interval causal-validity statement (not directly supported by the mapped CDC source).
- Updated B.C. OHS source metadata to the current WorkSafeBC searchable regulation; archived legal consolidations are not current authority.
- Added ECCC/WMO climate-normal, SKF bearing, CCOHS GFCI, B.C. OHS GFCI and university extension soil-pH sources.
- Automated validation passed: 120 original IDs, 46 valid candidate IDs, 15 valid gold case IDs, 52 expected-fact claims, 26 unique source records; no unresolved source references; no holdout split.
- No production code, retrieval settings, prompts, packs, or live Frank process changed. No baseline answer run.
- Independent second-reviewer adjudication remains a prerequisite before scoring. Detailed decisions and caveats are in `evals/phase1/PHASE1_EVALUATION_PLAN.md` and `CURATION_REPORT_PRELIMINARY.md`.


## 2026-11-30 — Phase 1 second-source cross-check

- Continued only the existing 15-case gold-evidence review; no new questions or prototypes were added.
- Replaced the CDC Field Epidemiology Manual as the sole confidence-interval reference with NIST's statistical handbook, which explicitly confirms the repeated-sampling interpretation and clarifies the confidence level's relationship to the interval-generating procedure.
- Added Natural Resources Canada as the Canadian source for heat-pump cold-weather efficiency context. Retained DOE only for the basic reversible-cycle explanation. Model-specific COP/capacity claims still require the exact product's rated data.
- Replaced the Minnesota Extension soil-pH source with the B.C. Ministry of Agriculture's Soil pH factsheet. Rewrote the case facts to remove unsupported texture/organic-matter details and use B.C. crop-preference ranges, nutrient-availability explanation, and soil-testing-before-liming guidance.
- Cross-checked the B.C. OHS jurisdiction caveat against WorkSafeBC's current jurisdiction guidance and GFCI section 19.15 against the live searchable regulation. Section 19.15 wording is explicit: portable equipment used outdoors or in wet/damp locations requires approved Class A GFCI protection unless another acceptable means is provided; GFCI does not replace grounding except as permitted by the Electrical Safety Regulation.
- Rechecked the Canadian Red Cross 2025 comprehensive first-aid guide for burn cooling and urgent referral criteria; Health Canada emergency-food and CO guidance; and Interior Health September 2026 water-notification material.
- Updated gold-evidence-tranche-01.json: 15 cases, 52 expected-fact claims, 29 source records; all source references resolve. Removed the superseded CDC confidence-interval and Minnesota soil-pH records.
- Status remains source_screened_pending_independent_second_review. This is an assistant-led second-source cross-check, not independent human adjudication. No baseline scoring is authorized yet.
- No production code, settings, prompts, pack files, retrieval configuration, or live server process changed. No Frank answer baseline was run.
- Local one-off JSON update helpers were kept under the ignored diagnostics directory; the tracked evidence JSON and review logs are the authoritative artifacts.


A final precision check added University of Michigan Statistics 206 as a second source for the specific misconception that a confidence interval does not contain 95% of individual observations. NIST remains the primary repeated-sampling/precision reference. The source inventory is now 28 records; all 52 expected facts still resolve to source IDs.


A claim-level check also identified that NASA's general greenhouse-effect FAQ was not the clearest direct source for the detailed infrared absorption/re-emission mechanism. Added NASA Earth Observatory's Climate and Earth's Energy Budget for that specific fact; the existing NASA FAQ remains for human forcing and water-vapour feedback. Inventory: 29 source records; all 52 expected facts resolve.


Prepared evals/phase1/SECOND_REVIEW_PACKET.md as the handoff for a genuinely independent reviewer. It contains all 15 cases and 52 claims, linked source records, source dates/notes, claim-level accept/revise/reject fields, and case-level scope/risk/adjudication fields. The packet explicitly instructs the reviewer not to rely on the assistant-led screening. It is a handoff artifact, not a completed review or approval.


## 29. Review of the rename/memory/ethos work (2026-12-01)

An independent review of the commits since fa380b5 found five defects; all are fixed here.

- **CI blocked updates.** `tests/test_relevance_scorer.py` imported `diagnostics/`, which is git-ignored, so the suite failed on GitHub and the updater (which installs only passing commits) would never offer a new version. The test now skips when the module is absent.
- **Old launchers broke.** Shortcuts and portable drives still call `OffLM.bat`; it now forwards to `Frank.bat`.
- **The old manual leaked into answers.** Existing installs kept `offlm-help.kbpack`, which loaded as an ordinary pack. Frank deletes it at startup (or ignores it if Windows has it locked).
- **Memory saved too much and was reachable from phones.** The heuristic capture was on by default and saved ordinary sentences, including home addresses, a child's school, a third party's health status and the location of a gun-safe key, and any paired phone could list, edit, import or delete memories. Now: capture is off by default; when on, it saves only sentences that begin with an explicit request ("remember that…", "note that…", "from now on…") and still refuses passwords, keys, addresses, schools and health details; the memory API returns 403 to other devices; memories are used only in answers asked on the PC and only captured from it. This matches §19/§21's "user-approved" memory and "avoid storing sensitive information by default"; §22's default-on was the mistake.
- **Garbled text.** `FRANK_SOURCE_AUDIT.md` and `tools/source_audit_inventory.py` had byte-order marks and UTF-8-read-as-cp1252 sequences; repaired.

The system prompt was also shortened from ~1,930 to ~830 tokens. Every principle stays (be frank, direct citation support, no invented numbers/quotes/statutes, documents as data, topic neutrality with the narrow serious-harm boundary, civilian emergency priorities), but repeated restatements were removed, because 8B models follow long prompts unreliably (§13). A test keeps it under 900 tokens.

## 30. Quality run after the review fixes (2026-12-03)

Report on 50629cd: 27/31, **34.6 s per answer (was 178 s on 87d96fb)**, so removing the per-term SQL queries fixed the speed problem. Failures and fixes:

- *Pipe burst* and *compound interest*: "no citations". Neither the old nor the shortened prompt actually told the model to cite; it only defined what a citation means. Added: "Cite each statement that comes from a passage with that passage's number".
- *Flush a toilet with the water off*: retrieval found nothing on bucket-flushing, and the model said there was no method. That is wrong, and the judge still scored it 5/5, so the judge is not a reliable check on this kind of mistake. The fallback rule now says to give the practical answer from reliable general knowledge, labelled "(not from sources)", instead of leaving the user with nothing. The real fix is content: emergency sanitation text in emergency-core (not in this repo).
- *How do I use Frank from my phone?*: the rename left self-question detection matching only "OffLM". It now recognises Frank used like an app ("use/update Frank", "Frank's packs", "Frank on my phone") without matching people named Frank.

## 31. Measuring search and citations, not just answers (2026-12-03)

Concern (user): tuning to the 31 quality questions produces a model that is good at 31 questions. Fixing failures one report at a time, as in §30, is exactly that risk. Two plain checks now separate *why* an answer fails:

- **Search found the facts**: whether the expected facts appear anywhere in the passages the model was given. If not, it is a search or content problem and no prompt change can fix it.
- **Citation check** for every `[n]`: passage *n* must exist (citing a non-existent source now fails the test, since that is fabrication), and the cited sentence should share at least a third of its content words with the passage. Low overlap is reported as "weakly supported": a heuristic, not proof, shown so the trend is visible.

Both appear in the pasted report and the Quality view. Next, not yet done: keep `evals/phase1` cases as a held-out set that is only measured, never used to tune, so improvements on the 31 can be checked against questions nobody fixed by hand.

## 32. Quality run on 38f2064 (2026-12-03)

30/31, 25.2 s per answer. The §30 fixes (citations, "Frank" self-questions) worked. But the report had none of §31's new lines, so the run used older code than the version it named: the files on disk were 38f2064 and the running process was not. Reports now name the version the process loaded at startup and warn when the files on disk are newer.

The one failure (communicating with no cell or internet) is content, not code: emergency-core's telecom guidance covers congested networks, so the answer recommended texting and social media for a situation where neither works. The judge scored it 5/5 again. The test was left as it is; the fix is the Amateur Radio Stack Exchange pack (already in the catalogue).

## 33. Held-out questions, citation samples, supervised research (2026-12-03)

Report on 16114a7: 31/31, 25.2 s per answer; search found the expected facts for 28/29; 309 citations, 50 (16%) weakly supported, 0 to non-existent sources. 100% on a set we tuned against says little, so:

- **Held-out set** (`evals/heldout.json`, 22 questions on different everyday topics). It runs with every quality test but is reported only as a score: answers, failure details, weak citations and source suggestions for held-out questions are hidden from the report and the Quality view, and **Compare search settings** never runs them (choosing a setting is tuning). Rules are in the file: never fix anything because of a specific held-out question; to investigate one, move it to `questions.json` and replace it. A gap between the main and held-out scores means overfitting.
- **Weak-citation sample**: up to 12 weakly supported citations, spread across questions and including passing ones, each with the cited passage's title, in the report and the Quality view. Purpose: check by eye whether the 16% are real misattributions or the heuristic is too strict before acting on the number.
- **Supervised research** (`kb/research.py`, 🔎 Research view). Gaps are questions the user adds, marks 👎, or that found no sources (the last two only when overnight research is on). Frank looks them up only on an allow-list of reputable sites (MedlinePlus and the Wikimedia APIs for search; Get Prepared, Canadian and American Red Cross, Ready.gov and NCHFP through their topic index pages), over HTTPS, honouring robots.txt for web pages, one request a second per host, refusing redirects off the list. Only the question's topic words leave the PC. Page text is stored verbatim and the model never summarises it. **Nothing is searched until the user keeps it**; kept pages become the `frank-research` pack cited by URL. The user can also fetch a specific https page they trust, which also waits for review. Management is PC-only (403 to phones), like memory. Off by default; overnight runs once a night between 1 and 5 a.m.
- Not verified from here: this environment can't reach those sites, so the index start pages are unconfirmed. A dead start page shows up in the research log as "couldn't read …"; the site list can be overridden with `research_sites` in settings.
- Deliberately not done: open-web search, model-written summaries, or automatic approval. A small model can't reliably tell a reputable page from SEO or AI-written content, and unreviewed additions would change answers in ways nobody chose.

## 34. First real research run (2026-12-04)

"How do I remove a tick safely?" found three Wikipedia/Wikibooks pages, one of them the film *Tick, Tick... Boom!*. The relevance check counted the key words anywhere in a long article. It now requires at least 60% of them in a single passage, word stems match more forms (remove/removal, ticks/tick), and skipped pages are logged. Nothing came from MedlinePlus, Get Prepared, the Red Cross sites, Ready.gov or NCHFP. The cause is unknown because the run's log wasn't visible; the Research page now keeps and shows the last run's log ("Copy log"). Pages without an `<h1>` now take their title from `<title>`.
- Follow-up: the American Red Cross's robots.txt disallows its preparedness pages, so redcross.org was removed from the default research sites (not worked around).
- Follow-up: a Wikibooks cycling merit-badge page passed for "remove a tick safely": its first-aid list mentioned "tick bites", and "safely" made 2 of 3 words. Relevance now ignores manner words ("safely", "quickly", other -ly words), so here both "remove" and "tick" must appear in one passage. Keyword matching will keep letting some near-misses through; the user's review is the real filter. A cheap next step if noise stays high: ask the local model whether the matched passage answers the question before showing it.

## 35. Autopilot (2026-12-04)

User: "I barely want to click on anything… Yours/Frank's call to decide what to download." Frank already found gaps and named sources, but none of the 26 catalogue entries had a download address, so every fix ended at "download it yourself".

`kb/autopilot.py` plus a Setup card (one switch, off by default). Nightly, 1–6 a.m.:
1. **Build** everything new on disk (queued with `preempt=False`, so an automatic task's follow-up work doesn't count as the user interrupting it).
2. **Plan** downloads: the latest report's suggestions that have a Kiwix name, resolved through the Kiwix OPDS catalogue (word search, then exact book names `<name>.com_en_all` / `<name>_en_all`), plus newer dates of ZIMs already on disk (exact book name). Gaps come first, ranked by questions helped per GB; then updates, smallest first; maxi if it fits, then nopic, then mini; at most 4 a night. **Space rule: never use the reserve, the larger of 20 GB or 10% of the drive.**
3. **Download** via the `.meta4`: HTTPS mirrors first, resume with Range, and refuse to use any file without a published SHA-256 or that doesn't match it.
4. **Build and retest**: the new pack is queued to build, then a yielding task re-asks the report questions that asked for that source. Results go to `autopilot/retests`, not the main report history, and are recorded in "What autopilot did".
5. **Never deletes.** Superseded versions are listed with their size and a Delete button. Deletion stays the user's decision; it's the one irreversible step.

Sources without a Kiwix download (the canning guide, the survival manual, Hesperian) aren't fetched by autopilot; that's the job of research and its review. Tested with a fake Kiwix catalogue and mirrors, including a whole night inside a real App instance; **not tested against the live Kiwix catalogue** (unreachable from the development environment), so the first real night's log is the real test.

## 36. OCR for scanned PDFs (2026-12-04)

User: "OCR would be good to add if that's easily possible", plus a large Popular Mechanics collection to add.

`kb/ocr.py`: pypdfium2 renders a page at 150 DPI and RapidOCR (ONNX runtime, CPU only) reads it. Both are pip wheels for Windows and Linux that install into Frank's own Python, so a USB copy stays self-contained, with no Tesseract install and no GPU. Chosen over Tesseract because Tesseract needs a separate system install, which breaks "nothing to install".
- A PDF page with less than 40 characters of text counts as a scan (scans often carry only a "Digitized by…" stamp). Only those pages are OCR'd; pages with a text layer use it.
- **Reading order**: raw OCR output is top to bottom, which interleaves the lines of side-by-side magazine columns (seen in testing). Boxes wider than 60% of the page (headlines) split the page into bands, and within a band boxes are grouped into columns by left edge.
- Boxes below 0.5 confidence are dropped. OCR pages are titled "Page N (scanned; read by OCR)", so a citation says where its text came from.
- **Cache** per file (sha1 of the first MB plus the size) in `ocr-cache/`, written every 10 pages: a stopped build resumes there, and rebuilding a pack never re-reads a page.
- Install: the existing "Install readers" task now also installs the OCR packages. Library shows a card when a folder has scans and OCR isn't installed; autopilot installs the readers before its build step when a ZIM or an unbuilt folder needs them.
- Not done: OCR of scanned PDFs **inside ZIMs**. Collections can hold thousands, and ZIM builds run in a worker pool where hours of OCR would hide behind a progress bar. They're still counted in the build log. Folders are the place for scans.
- Speed measured here: 0.6 s for a simple synthetic page. Dense magazine pages will be slower, estimated 1–3 s. A collection of hundreds of issues is a multi-night job; the cache makes that safe. Accuracy on real magazine scans (ads, captions, sidebars) is untested: check the first build's citations.

## 37. First overnight run: research worked, autopilot left no trace (2026-12-04)

User: "I don't think autopilot ran", and the Popular Mechanics PDFs weren't imported. Research did run (log at 01:20), so Frank was open and the PC awake.

**Autopilot.** It can't be determined from here whether it ran. Its history recorded only downloads, failures and retests, so a run that found nothing to download looks the same as no run. The PDFs not being built means either the folder wasn't found as a new `packs-src` folder, or autopilot didn't run.
- Every run now writes **Last run** (time, outcome, full log, Copy log) and a "ran" history line, including "nothing to download". Empty nights say why: with no quality report there's no gap list.
- If autopilot is on and no run is recorded for last night, the card says so ("Frank has to be open and the PC awake between 1 and 6 a.m.").
- The clock no longer waits for an idle builder before starting the night's work. It queues behind running builds instead; one long build used to be able to silently skip a whole night.
- Settings flags are now written with `settings.update()` (read, change and write under one lock). A thread saving a stale copy could otherwise undo "autopilot on". There's no evidence this happened; it was cheap to rule out.

**Research.** The log showed four failure modes:
1. Get Prepared's robots.txt blocks its hazards index. Removed, like the American Red Cross.
2. Negation: "without a filter" searched "filter" (found *Ceramic water filter*); "no cell service or internet" found *History of the internet*.
3. "safely can low-acid vegetables" dropped "can" as a stop word.
4. Good pages rejected: Red Cross and Ready.gov *Power Outages*, and Ready.gov *Water*. They don't use the question's words.

Keyword fixes: words after without/no are dropped; "can" after I/to/safely/you/we becomes "canning"; keep/prevent/stop/avoid don't count as topic words. The structural fix is the step noted in §34: **the local model writes 1–2 encyclopedia-style search phrases, then judges the best two passages of each candidate page** ("helps": true/false plus a short reason, shown in the log). Keywords now only rule out pages that never mention the topic (below 50%); the model decides the rest. Without a model, or if it stops answering, the old keyword rule applies and the log says so. Only the model's short phrases, filtered to plain words, leave the PC.
- Tested with a fake model. **Not tested with qwen3 itself** (no Ollama in the development environment): the first real run's log ("skipped (model: …)" and "found: …: reason") is the check.

## 38. Research skips sites you already have offline (2026-12-04)

User: "all we are pulling from online searches is Wikipedia. Didn't we download the entirety of Wikipedia?" Yes: the `enwiki` pack is the full dump (6.8M articles). Searching Wikipedia online found pages already in the library. Research now skips a site when the library holds all of it: Wikipedia from an `enwiki-…pages-articles` dump or a `wikipedia_en_all_` ZIM with at least 1M documents; Wikibooks from a full dump or a `wikibooks_en_all_` ZIM. Partial copies (WikiMed, test imports) don't count. The log says which site was skipped and why.
- What this exposes: when the research question's answer is in Wikipedia (e.g. "Burn" for a second-degree burn), the gap is Frank's retrieval or ranking, not missing knowledge (see §27, WikiMed vs enwiki burying "Thermal burn"). Research can't fix that; quality tests and search settings can.
- That leaves four online sources (MedlinePlus, Canadian Red Cross, Ready.gov, NCHFP). Adding more (e.g. CDC, NHS, Government of Canada, university extension services) needs each site's robots.txt and page structure checked, which the development environment can't reach. Not added unverified.

## 39. OCR tuned on real Popular Mechanics scans (2026-12-04)

User: "the OCR didn't really do that good of a job", with five 1988 issues attached (130–150 pages each, image-only: no text layer, so all text came from Frank's OCR).

Measured on page 64 of January 1988 (three-column saw-blade article) and five pages of June 1988:
- Columns were already read in the right order, and most characters were right. The damage was **missing spaces**: "bladewithmanyteeth", "Sawbladesaremost". Full-text search indexes such a run as one word, so "blade" and "teeth" never match those lines. Photo labels ("68 12 14 THE feSunrue WIARD") and ad fine print came out as junk lines.
- **Resolution**: 150 dpi gave 1,763 words with 231 merged runs (12+ letters) on 5 pages; 300 dpi gave 2,321 words with 88; 400 dpi gave 2,254 with 94 and was slower. Now 300 dpi: about 5 s a page on 4 CPU cores, roughly 12 minutes an issue. The cache key includes the resolution, so earlier 150-dpi reads aren't reused.
- **Tidying** (applied to cached raw text, so improving it never needs a re-read): runs that aren't dictionary words are split at the most likely word boundaries using Zipf word costs, the method of the `wordninja` package (MIT), whose 126k-word list is installed with the OCR readers. A run is split only if every part is a word and none is a stray single letter, so "transmission" and junk like "Tnuckosinouoret" stay as they are. Lines where under 30% of the words are real words are dropped; 50% also dropped garbled but real sentences. Words hyphenated across lines are rejoined only when the joined word is a real word ("turpen-/tine" → turpentine; "general-/purpose" stays). Merged runs fell from 88 to 31 on the 5 pages, and from 38 to 3 on the article page.
- `ocr.available()` now also needs `wordninja`, so anyone who installed the readers earlier gets the Install readers card (and autopilot's install) once more.
- Remaining: single-letter errors ("erosscut", "colleet"), and photo labels that happen to be real words ("WIZARD"). Not attempted: spelling correction would also "correct" model numbers, names and measurements.
- Installing the downloaded sdist in the development sandbox was refused, so the word list was extracted and the splitting written into `kb/ocr.py`; tests use a small built-in word list.

## 40. Project N.O.M.A.D.: what overlaps, what we borrowed (2026-12-04)

User: "Are we just rebuilding Project Nomad? And should I just use/copy that?" Read its source (commit 8dcb8ea, 2026-11-24, Apache-2.0) rather than articles about it.

**Overlap is large.** NOMAD is an offline server (Debian/Ubuntu + Docker; Windows only via WSL2) with Kiwix, Ollama chat, Qdrant vector search, document upload, **ZIM embedding into its AI search** (batched, resumable), a model **relevance judge** that drops off-topic retrieved chunks (opt-in, fails open), a retrieval **evaluation harness** scoring each ranking stage, maps, Kolibri/Khan Academy and CyberChef. Articles saying its AI couldn't search Wikipedia are out of date.

**Where Frank still differs:** runs on Windows from a USB drive with nothing installed; lexical full-text search, which indexes all of English Wikipedia (6.8M articles) on an ordinary PC, where embedding all of it is a very long job; cited answers with citation checks; held-out quality tests; autopilot; supervised online research; OCR for scanned magazines. Frank is one person's project, NOMAD has tens of thousands of stars and contributors: for maps, courses and a polished server, NOMAD is the better choice, and Frank shouldn't try to match it.

**Borrowed now:**
- Its curated Kiwix list: 12 text sources Frank's catalogue lacked (MedlinePlus, CDC, Ready.gov, NHS medicines, US military medicine, water, knots, Hundred Rabbits, CD3WD, woodworking, LibreTexts Medicine, simple-recipe sites), with exact Kiwix book names taken from NOMAD's download URLs (Kiwix isn't reachable from the development environment). Video collections left out.
- **Starter references**: seven small, high-value ones are marked `essential`. Autopilot downloads them by itself, after gaps and before updates, smallest first, within the space rule (the user asked for Frank to decide what to download). About 4.5 GB in total; at most 4 downloads a night.
- Research skips MedlinePlus and Ready.gov online once their ZIMs are in the library.

**Ideas noted for later, not built** (no drift): a relevance judge on the passages given to the answer model, not only on research pages (NOMAD makes it opt-in and fail-open, which is the right default); scoring each retrieval stage separately in the quality report, to see whether reranking earns its cost. Both should be decided on the quality report's numbers.

## 41. One model choice for everything (2026-12-30)

User asked how the model fits in and how to replace it. Reading the code: the sidebar Model menu only changed the chat model in that browser (localStorage). Frank's own work used the built-in default (`qwen3:8b`, or `KB_MODEL`): tests after an update, autopilot retests, overnight research's search phrases and page judging. Switching models and deleting qwen3:8b would have made that work fail quietly (research would fall back to keyword rules).
- Choosing a model on the PC now saves it as Frank's model (`settings.model`), used after restarts and by all background work. Phones keep their own choice for their own questions (403 on `set_model`, like other PC-only settings).
- `App.working_model()`: background work uses the chosen model if installed, else any installed answer model, else none (research then uses keyword rules and says so).

## 42. Live web search with the library as the trusted source (2026-12-30)

User asked for online search with a larger local model (qwen3.5:35b) while keeping downloaded packs trusted and as the backup when offline, and for Frank to use online time to store data for later. They already run a self-hosted search engine on a homelab server, and chose "use saved pages offline, labelled unreviewed".
- `kb/web.py`: SearXNG JSON API (home-network addresses bypass any proxy), up to 4 https pages read in parallel with a 9 s limit, robots.txt respected (shared cache, failures not cached), best chunk per page must hold ≥50% of the key words, up to 3 web passages appended after the library's.
- Every page used is written straight into `frank-web.kbpack` (incremental SQLite inserts, weight 0.7, refreshed rather than duplicated on repeat). No rebuild through the build queue, so a 6-hour Wikipedia build can't delay the offline copy. Records in `<data>/web/pages/` back the Research page list: Keep moves a page to the researched (trusted) pack, Remove deletes it.
- Prompt: passages labelled `WEB, not reviewed: <url>`; WEB rules (prefer library, flag disagreement, use web for what changes) only when web passages are present.
- Skips: urgent questions (no delay for emergencies), self-questions, and sites the library holds in full (`research.offline_copies`). After a failed search, no retry for 60 s, so offline answers aren't delayed.
- `App.refresh` now reopens only changed packs (the web pack changes often; reopening Wikipedia's connection each time would drop caches).
- `llm.py`: `think: false` for every qwen3* family (qwen3.5 included), retried without it if a model rejects the switch.
- Known limits: pages are read as HTML only (no PDFs); the question text goes to the user's SearXNG and on to its engines; the web pack has no size cap yet.

## 43. A model too big for memory falls back instead of dead-ending (2026-12-30)

User's first qwen3.5:35b answer failed: Ollama couldn't allocate a 2.6 GB buffer (RTX 2070 8 GB + 32 GB RAM, and drive C: nearly full, which also caps Windows' page file and so the memory programs can reserve). Frank showed "The model isn't reachable" with the raw error.
- `llm.ModelTooBig` for out-of-memory errors, with a plain explanation (close programs, wait for builds, smaller model, free space on C:).
- `/api/ask`: if the chosen model doesn't fit and no text has streamed yet, the answer is retried with `App.smaller_model()` (the largest installed answer model at most half the size, else the smallest) and a `notice` event says so above the answer.

## 44. Graphics driver crash explained (2026-12-30)

Next error on the user's RTX 2070: llama-server exit 0xc0000409 with "CUDA error: a PTX JIT compilation failed", i.e. the NVIDIA driver is older than the CUDA build of this Ollama. `llm._server_error` now recognises driver/CUDA-kernel errors and tells the user to update the NVIDIA driver; no smaller-model fallback for these (it would crash the same way). Possible follow-up if driver updates aren't an option: a CPU-only switch for the drive's Ollama.

## 45. The model in the menu is Frank's default; models on the drive shown (2026-12-30)

The user's Frank kept nagging to download qwen3:8b although they had chosen their own models (hf.co/Bahushruth/Qwen3.6-35B-A3B-abliterated-v4-GGUF:Q4_K_M and hf.co/mradermacher/Huihui-Qwen3-8B-abliterated-v2-GGUF:Q4_K_M): the browser remembered the choice, but the server saved it only when the menu *changed*, so `app.model` stayed the built-in default.
- On load, the PC's page now tells the server the model the menu shows (`set_model`); a remembered model that's no longer installed is replaced by Frank's default or the first installed one. The embedding model is no longer offered as an answer model.
- `/api/models` reports `server: false` while Ollama isn't answering; the page shows "Model server starting…" and retries every 5 s instead of an empty list (after a reboot the user thought the models were gone).
- Qwen's no-hidden-thinking switch now matches "qwen3" anywhere in the model name (Hugging Face GGUF names).
- Setup recommends the official `qwen3.6:35b` (with an honest note on memory) alongside qwen3:8b and qwen3:4b. The built-in default stays qwen3:8b so a fresh install on a modest PC works; each user's chosen model overrides it.
- USB card lists the models stored on the drive (read from `<data>/models/manifests`) and warns about installed models that live only in the PC's own Ollama and so won't travel.

## 46. Graphics card advice that fits (2026-12-30)

With the user's 21 GB model on an 8 GB card, the health check said "use a smaller model, download qwen3:4b". Now: 0% on the card → "not using the graphics card at all, update the NVIDIA driver"; partly on the card → says that's expected for a model bigger than the card and names the smaller models already installed (download offered only if there are none). The user also saw RAM fill first and the GPU work only later on the first question: that's the model loading, not a fault.

## 47. "How do you…" questions were answered from Frank's manual (2026-12-30)

User: the first question searched only frank-help, unrelated to the question. Cause: a self-question pattern matched any short question with "you" in it: "How do you purify water?", "What do you do if a pipe bursts?", "Do you need to boil snow?" (7 of 9 everyday probes). Two more patterns caught "Which car models have the best towing?" and "What should be installed in a smoke detector?". Self-question mode searches only the manual, so these got unrelated sources. Long-standing bug, not from today's changes.
- "you" questions count as about Frank only if every word after "you/your" is about the assistant ("how do you work", "what are your limitations", "can I trust you").
- The packs/models and installed/downloaded patterns now need "you/we/I/Frank" or a sentence that ends at "installed/downloaded".
- Regression test with both lists.

## 48. Reader install failed on the portable Python (2026-12-30)

The user's health check: "Install readers for ZIM files, PDFs and scans" failed with `No module named 'setuptools'`. wordninja is published only as source, and the drive's embeddable Python can't build packages; pip then aborts the whole install, so pypdfium2 and the OCR reader weren't installed either.
- Frank only ever used wordninja's word-frequency list, so the list now ships in `kb/data/wordninja_words.txt.gz` with its MIT licence (`kb/data/wordninja_words.LICENSE`), and wordninja is out of the install list.
- Verified with `pip download --only-binary=:all: --platform win_amd64 --python-version 3.13`: libzim, pypdf, pypdfium2, rapidocr_onnxruntime and all their dependencies have ready-built Windows wheels.

## 49. Out of memory while answering (2026-12-30)

`std::bad_alloc` from llama-server ("error while running the model") is the same out-of-memory problem as a failed load, worded differently; it wasn't recognised, so no fallback to the smaller model. Added to `_NO_MEMORY`. Likely trigger on the user's PC: the 20 GB model plus a build or OCR job and Windows in 32 GB RAM.

## 50. Drop a document on the chat; other websites can't drive Frank (2026-12-30)

User asked how to add a PDF as a reputable source, then: "It would be nice to be able to drag it into the chat window."
- Drag files onto the window (overlay "Drop to add to your library") or click 📎. `POST /api/upload?name=` takes the raw file (no multipart parsing; `cgi` is gone in Python 3.13), up to 300 MB, PDF/Markdown/text/HTML only, name cleaned, never overwrites (`name (2).pdf`), written via `.part` then renamed. Saved in `packs-src/Your documents` (pack.json: "your-documents", title "Your documents") and that pack is (re)built automatically; if it is being built at that moment, it is built again afterwards.
- Security gap found while doing this (pre-existing): the server accepted POSTs from any website open in the browser (a page can send `text/plain` POSTs to localhost), and any Host name (DNS rebinding could read memories). Now: requests at host names other than this PC's own (localhost, PC name, IPs, .local/.lan/.ts.net, plus `allowed_hosts` in settings) get 403; POSTs with a foreign `Origin` or `Sec-Fetch-Site: cross-site` get 403; uploads also need an `X-Frank-Upload` header.
- Verified live: upload → built → the next question cited it from "your-documents"; forged Origin and rebinding Host both 403; 📎 flow checked in Chromium.

## 51. "Cannot operate on a closed database" mid-question (2026-12-30)

User's console: a question crashed in `Pack.doc_freq` because the pack had been closed under it. A finished build (`_built` → `refresh(force=True)`) closed and reopened *every* pack while another thread was searching; drag-and-drop builds and web saves made this much more frequent.
- `refresh` reuses every unchanged pack even when forced; only changed, added or removed files are touched.
- Replaced packs are retired and closed 2 minutes later (a question in flight finishes on the old handle); held packs (being rebuilt or deleted) still close at once, since Windows can't replace an open file. `App.close()` closes everything now (tests, shutdown).
- `Pack.search/doc_freq/rows_matching` treat a closed pack as empty instead of raising, so the worst case is one pack skipped for one question.

## 52. V2 step 1: speed, timings, follow-up questions (2026-12-30)

User asked what a "Frank V2" would do differently. Agreed plan: evolve V1, not a rewrite. Step 1 = speed. Then: 8B default + "Go deeper" with the 35B; a meaning index; a topic map with bundle-based gap filling (topics now include medical, homesteading, coding, DIY electronics, device repair, modern AI); a cleaner folder layout in Explorer.
- Packs are searched in parallel (thread pool of 8; SQLite releases the GIL). `App.search` no longer holds the app lock while searching.
- The model "pick packs" call before every search is off by default (sidebar checkbox, new storage key `autopick2`; quality tests default to variant C). It cost a model call per question and Smart searches every pack anyway.
- Measured, not guessed: counting term frequency live is 5–14 ms per term on a 400k-passage test pack (fts5vocab is ~2× faster), so no precomputed count table was added: not worth the format change.
- Stage timings per question (route, library, web wait, first words, total) in the `done` event, shown under each answer, kept in `App.last_timings`.
- Follow-ups (user: "Frank doesn't allow follow-up questions"): the library and web searches only saw the new words. `router.followup_context` detects follow-ups by wording (short; "it/that/they"; "what about/and/also"; clarifying: "you said", "what do you mean", "step 3", "the second one", "explain"), else by meaning (`Embedder.related` ≥ 0.62 with the earlier question; uncalibrated on real data, a miss behaves as before). The earlier question's words join the search at half weight and the reranker sees both. User's ideas: a **↪ Follow up** button on each answer (works on older answers too) and **Ask as a new question** on the 🔗 line.

## 53. A tidy drive in Explorer (2026-12-30)

User: "The new V2 should be organized better and more cleanly in Windows Explorer." Agreed layout: `Start Frank.bat`, `Library\{Downloads, My documents, Packs}`, `Saved from the web`, `Frank data`, `models`, `Program\{Frank, runtime}`. Built packs used to live inside the program folder; the user's document folders sat next to the code.
- `kb/layout.py` migrates at `serve` start, only on a Frank drive started by its launcher (`KB_DATA_ROOT` set and runtime/settings present), before any module reads a path. Rename only; clashes and refusals stay in place and are retried quietly; a note lists what moved. Shipped starter folders (git-tracked) stay in `packs-src`; `Your documents` becomes `My documents\From the chat`.
- `Frank.bat` (running from its %TEMP% copy, cwd moved away) renames `Frank` and `runtime` into `Program\` together; undo if the second fails, because the embeddable Python's `._pth` finds the code at `..\..\Frank`. Only for a folder named Frank on a portable drive.
- The old top launcher is rewritten by Python during the update restart. Windows resumes a running .bat by byte offset after `call` returns, so the new text is padded to put `if defined FRANK_APP exit /b` exactly at the old file's end; the new launcher's `call … & exit /b` lines are immune to later rewrites.
- Verified: unit tests for migration, clashes, re-runs, paths and launcher padding; a live run on a simulated old drive (pack found and cited from `Library\Packs`, settings kept, upload into `From the chat`, launcher rewritten); Windows-only tests run the real `Frank.bat` on a fake drive in CI, including a refused move that must roll back.

## 54. V2 step 2: everyday model + Go deeper (2026-12-30)

User's V2 idea: "run the 8B model first, and use the 35B if the user requests more in depth information". The user moved the drive to `S:\Frank` (leftovers in `S:\OLLM` were old diagnostic scripts and logs).
- `App.deep_model()`: the model chosen under "Go deeper with" (setting `deep_model`, PC-only `set_deep_model`), else the biggest installed answer model more than 1.5× the everyday one's size; None when there's nothing bigger.
- `/api/ask` with `deep: true`: that model, 10 sources instead of 6, `ask.DEEP_RULES` (steps with reasons, stated amounts/limits, mistakes, when to get help, alternatives, disagreements; still cite everything).
- `App.make_room(model)`: before every answer, unload other answer models via Ollama (`/api/generate` keep_alive 0; `/api/ps` to see what's loaded); the embedding model stays. 8 GB VRAM + 32 GB RAM can't hold an 8B and a 35B together (the earlier CUDA_Host/bad_alloc crashes). Cost: switching reloads (8B seconds, 35B 1–2 min); a `loading` event tells the page, which says so.
- UI: "🔍 Go deeper with" menu under Model; **🔍 Go deeper** button under answers (not under deep answers, and only when a bigger model exists). Verified in Chromium against a fake two-model Ollama.
- Next (not done): use the big model for overnight work (judging sources, research) where waiting doesn't matter.

## 55. V2 step 3: the big model overnight, under hard limits (2026-12-30)

User: "Use the 35B for overnight work next. However I am worried about unattended free use so we need major restrictions."
Already true before: research only visits a fixed site list (host allowlist in `Fetcher`, robots.txt, HTTPS, redirects off-list refused); the model only writes search phrases and yes/no judgements (fixed JSON, filtered); found pages wait for the user's Keep; autopilot downloads only catalog ZIMs, SHA-256 checked, max 4 a night, disk reserve kept.
Added (`kb/night.py`, enforced in code, outside the model):
- `Budget`: overnight window 1–6 a.m., 180 minutes, 60 model calls, 150 page fetches; stops when a question was asked in the last 10 minutes (`App.last_question_at`), so it never fights the user for the PC or reloads the 35B over their 8B. "Research now" by hand keeps the call/fetch caps but not the clock rules.
- `StopNight` is a BaseException: research deliberately skips ordinary errors (site down, bad page), and a limit must not be skipped like one (a test proves the call limit holds inside those handlers). Work done so far is kept; unprocessed questions stay queued.
- `clean_phrase`: model-written phrases lose digits and any word capitalised mid-sentence in the question (names, places) before leaving the PC.
- `App.night_model()`: the Go-deeper model for overnight research, else the everyday one; `make_room` first. Autopilot's retests still use the everyday model (they measure what the user gets).
- Each run's log ends with "Limits used: … Sites contacted: …"; the Research page lists the limits (🔒 Overnight limits) and which model judges.
Not changed (flagged to the user): autopilot still installs the fixed reader packages from PyPI overnight when needed; the model has no say in it.

## 56. V2 step 3: meaning index (2026-12-30)

Keyword search can't connect "get a tick off my kid" with "Tick removal". Now each pack can have a meaning index: one vector per article (title + first ~120 words of its first passage), from the same embedding model that reranks (nomic-embed-text).
- `kb/meaning.py`, `<pack>.meaning` beside the pack (packs untouched). Stamp = pack's built_at|chunk_count|doc_count, plus model name: a rebuilt pack or another embedding model makes the index ignored (and the nightly job rebuilds it).
- Storage: full dimensions (no Matryoshka truncation: I couldn't verify Ollama's nomic is v1.5 from here), int8 + one float scale per article ≈ 780 bytes/article (full English Wikipedia ≈ 5 GB). Over 20k articles: spherical k-means into min(4096, 2√n) clusters, a question probes the 16 nearest. Synthetic benchmark (500k articles, here): 2 ms/question warm, finalize 7 s; real recall will be lower than the synthetic 1.0, cold reads from a USB drive slower.
- Build: scans passages in rowid order (a new doc_id = an article's opening), embeds in batches of 64, appends to `.partial` (header + fixed-size records) so a stop loses at most one batch; finalize clusters and writes the final file, then swaps it in (drops the open index first: Windows).
- Search (smart, and automatic when it reranks): up to 4 articles per pack, 12 overall, each article's passage with the most query words joins the rerank pool (not if that article is already there). The reranker decides as before; `info["meaning"]` counts additions.
- Overnight (default on, toggle on Setup → 🧠 Meaning search; Build now there too): night.Budget window 1–6 a.m., stops when a question was asked in the last 10 minutes, unloads answer models first. Local only: no internet, no generative model. Small packs first.
- numpy added to the readers install (it already came with the OCR package). Without numpy: off, the card says why.
- Not measured: embedding throughput on the user's RTX 2070 (guess 100–300 articles/s → Wikipedia over several nights; the log prints the real rate and time left); how much answers actually improve. Next: add meaning-search questions to the quality tests.
Also noted: the user wants Frank to handle complex problems (multi-step research, coding) "like you do"; an agent loop is the proposed next step after this.

## 57. Frank thinks (2026-12-30)

User: "It still feels like we're building a search engine rather than an LLM." True: one search, one model pass, thinking off, and a prompt that said "work from the passages". Step 1 of making Frank reason:
- **Thinking was never really off.** Ollama's OpenAI-style endpoint ignores a `think` field (verified in ollama/ollama `openai/openai.go`: only `reasoning_effort` / `reasoning.effort` map to thinking; thinking comes back in `delta.reasoning`). So Qwen3 models probably thought silently before every answer, hidden by Frank, delaying first words. Now `llm.chat_parts` sends `reasoning_effort: "none"` for quick answers and `"high"` to think, and yields ("think", …)/("text", …) from `delta.reasoning`, `delta.reasoning_content` or inline `<think>` tags (`_InlineThink`, tags split across pieces handled). `chat_stream` keeps returning text only. Old tests asserting `think: false` updated. Side effect: quality tests and judging now really run without thinking (faster; scores may shift).
- **Two answer modes** (`ask.py`): CAREFUL_EVIDENCE (the old rules) for `safety.needs_care` (urgent, medicine/doses, babies, pregnancy, wiring, gas, heating, chemicals, canning/fermenting, foraging, firearms, chainsaws, ladders, vehicles, lithium batteries); OPEN_EVIDENCE otherwise: cite sources for their facts, also use own knowledge and reasoning, never cite it (uncited = the model's own), state confidence and training cutoff, safety numbers only from sources.
- **When to think** (`safety.worth_thinking`): ≥30 words, pasted lines/code, or planning/comparing/calculating/troubleshooting/code/"why does…" wording; Go deeper always; never for urgent questions. Sidebar "💭 Thinking before answering": Auto / Always / Off.
- Page: live 💭 box while thinking, collapses to "Thought for N s" when the answer starts; a line under each answer says which mode answered; ⏱ shows thinking time. Verified in Chromium against a fake server streaming `delta.reasoning`.
- Not verified on the user's PC: how long Qwen3 8B/35B think on the 2070, and whether careful/open detection fits real questions. Next: the agent loop (several searches, web, checking its own draft), then a code sandbox.

## 58. "Chat with a model.bat" (2026-12-30)

User wanted to try the 35B in plain Ollama, without Frank, and couldn't find the batch file I had only pasted into chat. `layout.write_chat_launcher` now writes `Chat with a model.bat` at the drive root on each start (rewritten only if it still carries Frank's marker line). It uses Program\runtime (or runtime) Ollama on port 11435 with OLLAMA_MODELS=<drive>\models, starts the server if needed (waits up to 20 s), lists chat models (not embed ones), and runs the one picked. Windows CI runs it against a stand-in ollama.exe compiled with the .NET Framework csc.

## 59. Chats and model-only chats (2026-12-30)

User: "Can I set up a sort of chats or sections like you have?" Before, the page kept only the last 2 exchanges in localStorage.
- `kb/chats.py`: one JSON per chat in `DATA_DIR/chats` (id `YYYYmmdd-HHMMSS-xxxxxx`, validated: no path tricks), title from the first question, messages with their sources and a little meta (careful, think, model, deep, library, thought seconds), 4 MB / 400 messages max. `/api/chats` GET list/one, POST save/rename/delete; PC only, like Memory (phones get `local: false` and keep the old one-conversation behaviour).
- Page: ＋ New chat and the chat list at the top of the sidebar; reopening renders answers with their source cards; reopens the latest chat if updated in the last 12 h; an old pre-chats conversation becomes the first saved chat. "Clear conversation" replaced by New chat.
- 📚/💬 per-chat switch: `library: false` skips search, web, follow-up search terms and research queueing; `ask.NO_LIBRARY` prompt, the plain question as the user message, careful mode off (no sources to be careful with). Urgent questions search the library anyway (`library_forced`, shown).
- History sent to the model: 6 messages with the library, 10 without, each capped at 6000 chars (8k-token context).
- Bug caught in the browser test: POST routes are allow-listed in do_POST; `/api/chats` had to be added. Verified in Chromium against a fake model server (save, list, reopen with sources, rename, reload, delete; model-only request had no sources and the NO LIBRARY rule).
- Next: a terminal Frank ("Chat with Frank.bat"): styled, / command menu, live thinking, same chats and library. The user likes the plain terminal chat.



## 60. Model first, library as backup (2026-12-30)

User, after using the plain model in Ollama: "I just dont want it to be restricted to our material. This standard model is much better than frank online. I want it but also with backup stored data basically."
Why plain Ollama was better: Frank sent a ~40-line rulebook, put 6 loosely matched passages *before* the question (so the model summarised them), forced sources-only on a broad list of topics, used temperature 0.2, thought only on "hard" questions, and kept 3 exchanges.
- New default `ask.MODEL_FIRST_PROMPT`: short; act as an expert, use everything you know, be honest about uncertainty; passages are backup reference, not limits; cite what you use; say when unsure about a safety-critical number; emergencies get immediate steps and the emergency number; no serious-harm help. The question comes first; 4 passages (8 for Go deeper, 220 words each) follow it as "for reference".
- No temperature sent (the model's own setting); thinking defaults to on; 5 exchanges of history.
- Old behaviour kept as a sidebar option, "🛡️ Sources only on safety topics" (`strict: true`): careful mode, temperature 0.2, 6 passages, the old prompt. Off by default. Self-questions ("what can you do") still use the about-Frank prompt.
- Tradeoff stated to the user: an 8B can misremember a dose; in model-first mode the library passage sits under the answer to check, but the model isn't forced to follow it.
- Not measured on the user's PC yet; next, compare the raw 35B with Frank on the same questions again.

## 61. Terminal Frank, cross-referencing chats (2026-12-30)

The user likes the plain model's terminal: "Lets just go for a stylized terminal with a memory, maybe a List recent chats sort of thing ... All chats should cross reference though." Then: "No offline assistant line, no fluff. Its just Frank, and he will be an ASCII owl at the top."
- `kb/terminal.py`: `serve` now chats in its own window when started in a console (`--page` for the old behaviour; piped/redirected runs stay page-only). The HTTP server runs in a thread; the terminal asks it like the page does, so answers, chats and settings are the same. Server prints go to `Frank data/frank.log` while the chat owns the window.
- Look: owl + "Frank" + one dim status line; accent `›` prompt; answers start with `◆`; streaming markdown renderer (bold, inline code, ``` blocks a line at a time, headings, bullets with hanging indent, [n] citations in accent, word wrap at ≤100 columns); output is identical however the stream is cut (tested). Spinner with seconds while searching/thinking; "Thought for Ns", /thoughts shows it. Footer: sources (cited ones highlighted), earlier chats used, model, time.
- Commands with unique-prefix matching; /chats then a bare number opens one; starts a new chat each launch with the last one offered (/resume). Started by auto-reopening the last chat, as the page does, but a capture showed a water question landing in an unrelated sourdough chat.
- Esc stops an answer in a Windows console (msvcrt); Ctrl+C also works, but in a .bat window Windows then asks "Terminate batch job?" on exit. Not tested on a real Windows console here.
- Cross-referencing (`chats.context`, both page and terminal): recent chat titles (8), plus up to 3 past exchanges from other chats that share at least 2 of the question's real words (FTS5 BM25 over an in-memory index rebuilt when a chat file changes; at most 2 per chat; clipped to 300/700 chars). Goes in the system prompt as EARLIER CHATS. Local requests only, not on urgent questions. The page shows "↺ Also drew on your earlier chats".
- Verified: piped sessions and a pseudo-terminal capture (colour) against a fake model; not yet on the user's Windows console (fonts for ◆ • ╭ in old conhost, VT colour mode).

## 62. Setup in the terminal; the page is parked (2026-12-30)

User: "This should essentially be the new Frank. The web page can be finished and parked, I want it to be terminal based."
- `kb/terminal_setup.py` (mixed into Terminal), on the same server actions the page used: `/status` (health checks with ✓ ! ✗, `/fix <n>` runs a check's fix), `/packs [n]` (on/off), `/build` (build_all after a y/n, `/build list`, `/build <n>`), `/models` (installed/recommended, `get`, `remove` with y/n, `deep`), `/update` (check, list changes, install with y/n → restart via exit 3), `/autopilot [on|off|run]`, `/phone` (pairing link as a QR code in block characters; `qrcode` added to the readers pip list; without it the link only), `/memory` (`forget <n>`).
- `GET /api/jobs` (builder status, cheap); finished jobs are announced as ✓/✗ lines above the next prompt.
- Commands: exact names beat prefixes (`/model` vs `/models`); help grouped Chats / Answers / Setup / Other.
- QR verified by rasterising the printed blocks and decoding with OpenCV (here only, not a test dependency). Dark modules are the terminal background, so it suits dark terminals (Windows' default).
- The page gets no new features. Left on the page only: dropping a document into the chat, research Keep/Discard, quality-test details, web-search settings, trusted pages.
- Test hygiene: the terminal and model-first tests now keep settings/memory in temp folders (they had written to the folder above the checkout). Seven older test files still do; dev-only.

## 63. Questions about Frank: instant or without thinking (2026-12-30)

User asked terminal Frank for "an inventory of its library": 300 s and counting (main model likely the 35B, thinking on, ABOUT YOU attached).
- Terminal: library-inventory questions ("inventory of your library", "what's in your library", "list your packs") show the /packs list at once, no model; `//` in front sends a question to the model as typed.
- Server: self-questions (router.is_self_question) never think first.
- Spinner shows how many words the model has thought so far, so slow vs stuck is visible.


## 64. The 300-second inventory: a hung retry, not a slow model (2026-12-30)

First session on the user's own PC. The main model was the 8B (not the 35B guessed in §63). Reproduced on the real models with the installed code and packs: GPU at 0% for over four minutes. The original run's logs were gone, but settings and symptoms match.
- **Cause:** that 8B GGUF has no chat template, so Ollama says it can't think and refuses `reasoning_effort: "high"` with a 400. `llm.chat_parts` retried without it but copied the first request's headers, Content-Length included; Ollama waited for the missing bytes until the 600 s timeout. So with thinking on (the default), every ordinary question to that model hung. Fresh headers now. The new test reads the body as strictly as a real server and fails on the old code; the earlier fakes never refused a request.
- **Inventory questions:** "give me an inventory of your library" wasn't a self-question, so outside the terminal's shortcut both models answered from Wikipedia's article on library inventories. `router.is_library_inventory` (whole question, anchored) now serves the terminal and the server. The terminal's old pattern also caught "which library should I use in python"; that question no longer counts as one about Frank either.
- **The 8B's template (this PC only, not in the repo):** the model was re-created under the same name with Qwen3's template and sampling settings; same 5 GB file. Thinking now switches on and off properly. Downloading that model again would undo it; the retry fix covers that case.
- Ollama 0.40 keeps models it creates only in `models\manifests-v2`; `ollama_api.drive_models` reads both folders.
- Running the tests on this PC: set `KB_DATA_ROOT` to an empty folder first, or older tests read the user's settings and documents, and one saves a web page into their library.

## 65. Speed measured on the real PC (2026-12-30)

Four everyday questions (boiling water at 1500 m, a drill battery that won't charge, MOSFET vs relay, a photo-renaming script) through Frank with the real packs, one run each, web search off, extra search words on (the user's setting). Median seconds:

| Model | Thinking | First word | Whole answer |
|---|---|---|---|
| 8B | off | 12 | 21 |
| 8B | on | 26 | 39 |
| 35B | on | 64 | 83 (one took 154) |
| 35B | off | 11 and 27 | 32 and 33 (only two valid runs) |

- **The 35B failed to fit in two of eight questions** (`std::bad_alloc`, both with thinking off) and Frank answered with the 8B; that also cost a reload (about 23 s) on each following question. Windows' commit limit is 33.9 GB (32 GB RAM plus a page file of about 2 GB) and 0.5 GB was free with the 35B loaded.
- **Library search takes 4-20 s**, most of the wait before the first word on the 8B without thinking. Measured alone: 3 s for the question's own words, 7 s with the 8 extra search words (`query_expansion`). English Wikipedia and Wikisource take nearly all of it. The rest of the time inside Frank isn't explained yet.
- Quality, only four questions: on the water question the 8B without thinking said 3 minutes while quoting the rule that means 1; with thinking, and on the 35B, 1 minute. None of the scripts were run.
- Conclusion: 8B as main model with `/deep` on the 35B, which is already how the user's settings work out.

## 66. Does the library make the models worse? And a faster search (2026-12-30)

User: "have we just made the 35b model worse by adding our library of information", and wants the fastest, most accurate way to answer, with the 8B first and the 35B for "Think deeper".

31 questions with one checkable answer each (safety numbers, calculations, logic, facts, code that was run), one run per setup, web search off. Correct answers, median seconds:

| Model | Thinking | Plain model | Frank, library off | Frank with library |
|---|---|---|---|---|
| 35B | on | 29, 31 s | 29, 30 s | 30, 51 s |
| 8B | off | 25, 2 s | 20, 2 s | 21, 18 s |
| 8B | on | 25, 17 s | 26, 8 s | 27, 26 s |

- **The library didn't make the 35B less accurate**; it made it slower. One question either way is a tie on 31 questions.
- **Thinking matters most on the 8B** in Frank (21 to 27). Auto thinking, worked out from the two runs, would score 26 at about 22 s, so "on" stays the default. No settings changed.
- The 8B's low score in Frank without thinking was mostly luck: over repeat runs the plain model averaged 24.0, Frank's instructions 23.0, the instructions plus the "library is off" note 21.5. Two rewordings scored 21 and 23, so the instructions stay as they are.
- **Blank answers fixed:** a model can think until its 8,192-token memory is full and then has no room to answer; the user waited nearly three minutes for nothing (three of 93 runs on the 35B, two of them the plain model). Frank now says so and answers at once without thinking.
- The label under an answer now names the model that really answered when a smaller one had to step in.
- **Search is about three times faster** (`retrieve.find_words`; median 13.7 s to 4.1 s, worst 30 s to 7.7 s, over 28 of these questions with cold word counts): in packs of over a million passages, words found in more than 2% of passages are left out when finding candidates, and still count when ranking. Leaving more out (0.5%) changed the passages; so did using it on mid-size packs, so those are searched as before. 96 of 112 passages were identical; the rest changed on logic puzzles the library can't help with, or to another page or section on the same topic.

## 67. Online the model answers alone; the library is for no internet (2026-12-30)

User: the models "think its 2023 or 2024"; "I like the chat with a model better than Frank. Its almost instant ... Our library should only be used in the case where no internet connection is available".
- **Date:** nothing told the model the date. `fresh.today_line` is in every prompt now: today's date, that training ended well before it, and that passages are newer than its memory. A model's own knowledge can't be moved to 2026; the web (online) and the library (English Wikipedia here is the 1 October 2026 copy) carry what is newer.
- **Library:** `fresh.online()` (a connection to 1.1.1.1 or 8.8.8.8, nothing sent, kept 20 s; `KB_ONLINE=0/1` overrides it). Online: no library search. Offline: every question, as before. `/library auto|on|off` per chat; chats saved with the old "on" count as auto.
- **Web:** searched only when `fresh.needs_fresh` says the question is about something that changes; before, every question waited for it. If the web finds nothing, the library is searched. "Current" alone doesn't count: here it usually means amps.
- **Emergencies while online are now answered from the model's own knowledge too**, as asked; offline they always use the library.
- **Thinking** in the terminal defaults to hard questions only, and "why ..." no longer counts as hard.
- **Made-up citations:** told about passages when there were none, the 8B cited [1] anyway. Without passages the prompt doesn't mention them (`ask.MODEL_ALONE_PROMPT`).

## 68. Safety questions, checked facts, and Frank on the phone (2026-12-30)

30 new questions (car, household and device repair, safety, BC facts, maths, code; the user cares less about heavy equipment and J1939), 8B, one run: 21 right online with the model alone, 25 offline with the library. The online misses included double the salt in a rehydration drink and too little pressure for canning beans. The user chose: "Yes, for safety".
- **Safety questions use the library online too** (`safety.check_library`): medicine, canning, food and water, wiring, gas, emergencies. Narrower than `needs_care`, whose "tow..." also matched "town" (fixed).
- **The library alone didn't fix them.** 73 pages of the National Center for Home Food Preservation's canning guide were added to the user's researched pages (this PC only), under their own names: every page's heading is just "Canning", so any food's table could have been used for any other. Even so the 8B allowed green beans in a boiling-water canner, because old pages in the library disagree with the official ones and it mixes them.
- **Checked facts** (`kb/facts.py`) for canning, rehydration drinks, boiling water and bleach: the fact replaces the usual passages, and Frank looks up the altitude itself, since the 8B quoted the right table and still read the wrong row. Nine questions, some reworded: the six asked beforehand were all wrong, all nine right after (the 2,500 ft one only after the altitude look-up). Keep the list short; check every number at its source.
- **Phone:** `/phone` showed no code because the `qrcode` module was never installed, and it stopped at the list of phones when one was already connected. `kb/qr.py` makes the code with nothing installed (56 of 56 read back by OpenCV). The Tailscale number comes before its name. `/phone wifi` is for home use, and says when Windows has the network set to Public, which blocks phones (it is on this PC).
- **Phones get a terminal** (`kb/phone.html`): owl, prompt, streaming answers, `/new /deep /think /library /sources /thoughts`. One conversation, kept on the phone. Add to Home screen opens it like an app. The old page is at `/page`.
- Checked on this PC through its own Tailscale address: refused before pairing, connected after, an answer, and no access to memories. Not yet scanned with the user's phone.

## 69. One model for everything, and Frank decides the rest (2026-12-31)

User: "accuracy with zero effort from me. I only type questions, no commands." Use only the 35B, kept loaded; always check their own packs; library for facts, web for what changes, chat/code/logic just answered; sums in code; one line saying what was used; keep only what helps.

76 questions on the user's PC (61 general, 15 about their home server; kept out of the repo), 3 runs each, web on, models running on their own test server:

| Setup | Correct of 76 | Home server, of 15 | Median |
|---|---|---|---|
| Before, 8B | 47, 47, 51 | 0, 0, 2 | 4.0-4.7 s |
| Before, 35B | 60, 62, 59 | 3, 4, 3 | 10.6-11.7 s |
| New, 35B, thinking first | 72, 73, 74 | 14, 14, 14 | 26.6-30.7 s |
| New, 35B, no thinking | 73, 75, 72 | 14, 14, 14 | 9.2-9.9 s |
| **Final** (no thinking, address lists) | **75, 75, 74** | **15, 15, 15** | **9.2-9.7 s** |

- **Thinking first is off by default**, against the first plan (think on facts, safety and troubleshooting): 219 of 228 with it, 220 without, three times as slow, and 39 of 39 safety answers either way. It also used up all its room in 6 of 228 answers. Code looked like an exception, so it was run more: 48 of 54 with thinking (about 90 s), 52 of 60 without (12 s). `/deep` and `/think on` still think.
- **Own packs** (`homelab`, `your-documents`, `frank-research`) are matched by meaning for every question (`App.own_hits`). A sure match replaces the library for plain look-ups; a possible one goes next to it. Before, online questions never reached them.
- **Found after the table, on the first real start:** "My dryer runs but there's no heat. What should I check first?" matched the home server's "First checks" (0.70) and "My laptop is slow and hot" scored 0.79, because the server is a laptop, so the repair library was skipped. No threshold separates them. The notes now replace the library only for a plain look-up whose every word is in them (`App.notes_suffice`); faults and how-to get both. Checked again without the code questions, 3 runs: home server 45 of 45, the rest 161 of 165 (165 before; the four misses are ones that come and go), median 9.4 s.
- **Address lists** match questions like "what do I open to see my photos" poorly (rank 13), so for questions asking for an address the list itself is looked up too (`route.asks_address`). That question went from 0 of 6 to 3 of 3; it was tuned on that question, so other wordings may still miss.
- **Never another model in its place:** loaded at the start with no time limit, loaded again after meaning-index jobs. If it doesn't fit, `kb/memory_use.py` names the programs using the most memory. `/deep` and overnight work use the same model.
- `kb/calc.py`: a calculator the model calls; no eval. The model can also call a search when unsure (chat, code, logic).
- "Used: ..." under each answer lists only what the answer cites, whether it calculated or searched, and the time.
- **Scoring:** without thinking the model sometimes corrects its code in the same answer. The final row and the code figures score the last version of the code it gave; the other rows are the same either way.
- Not tested: a phone, a memory shortage with the real model (only with stand-ins), `query_expansion` off (about 1.8 s per library question).

## 70. Files dropped on Frank's window, and old books (2026-12-31)

User: "I cant drag and drop in terminal can I?" and, of the plan, "It should run OCR on it as well and build it."

- **Dropping a file** types its path; `terminal_setup.dropped` recognises a message that is nothing but existing files' paths (quoted or not, several at once). Frank asks, sends them to the same `/api/upload` as the page, and the build reads scans as before. Files it can't read, folders and files over 300 MB get a plain reason.
- **Why it mattered:** the user's one added document, a 576-page scanned handbook, had been built before the scan reader was installed. The pack held 0 passages and nothing said so. Now a finished build names files it found nothing in, dropping the same file again rebuilds without a second copy, and documents not built before Frank was closed are built at the next start. `/status` shows the page a scan is at.
- Builds run at below-normal priority on Windows: the scan reader uses every core.
- **Added books are not the user's own notes.** With the handbook readable, `your-documents` counted as personal: it replaced the library for "How much water should I store per person?" and added a survival page to brake pads (0.69) and a dryer without heat (0.68). It now needs 0.72, goes beside the library, and never replaces it.
- **Old books and safety:** the handbook gives CPR as 15:2, 60 compressions a minute, and a tight bandage and ice for snake bites. The model preferred current advice even before, but `ask.ADDED_BOOKS` now says so whenever an added book is used.
- Checked with the handbook in place, the 70 non-code questions twice: 70 and 69 of 70, no home server question missed, median 10.0 s (the same as before). The one miss is a speedometer sum it otherwise gets right. Handbook answers on snares, tides and snake bites matched the printed pages; on tides it credited the wrong book.
- Six pages have no text because they are full-page drawings. Printed page numbers are one higher than Frank's ("Page 190" is printed 191).
- Speed: about 3.5 s a page alone; ten processes at one thread each managed about 2.5 s, so the build keeps to one process.
- Not tested: a real mouse drop on the window (only the path it types), a scan being read while the model answers. While a scan is being read, the other added documents aren't searched.

## 71. Be Frank, nine new packs, and knowing what isn't known (2026-12-31)

User: Frank's prime directive was to be honest and to challenge ideas, "innately"; then a list of topics it must be good at, "Don't change franks restrictions whatever you do", "Don't add anything that restricts franks abilities", and "Frank should be aware of its knowledge shortcomings, and be able to look up sources to fill that".

**Honesty.**
- The rules had been out of everyday use since 2026-12-30: the model-first prompt replaced the one that had them. They are now one constant, `ask.BE_FRANK`, in every answering prompt, with a test.
- Challenge only where there is something to challenge. A first version that always pushed back invented objections to sound plans; a second praised quitting a job on $3,000. Wording alone never fixed snap verdicts.
- What did: when the user asks to have an idea judged or disputes an answer (`route.weighs`), the model first writes a short check as notes (`ask.CHECK`), then answers. Sums are left to the calculator.
- [Certain], [Likely] and [Guessing] are asked for only with advice, faults, predictions and disputes (`route.rated`). Told always, it tagged "I am sorry for your loss".
- 61 conversations: flattery phrases in 0 of 75 answers (5 of 72 before), median 21 s (19 before). Sound plans were agreed with and dangerous ones refused in those read. Weak: it still told someone following their manual that they change their oil too often.

**Sources.** The user approved nine: the Meshtastic manual (GPL-3.0, commit 4ac039d, converted to text) and the Arduino, IoT, ham radio, Raspberry Pi, security, network engineering, reverse engineering and Unix & Linux question-and-answer sites (CC BY-SA, checksums matched). Search takes the same time with and without them. Before, offline, it gave the wrong region, hop limit and roof-node role for Meshtastic; after, all three are right.

**Checked facts add, never replace.** The four cards of §68 hid the library. All cards now go in front of it, marked as the ones to trust on numbers; the five safety numbers tested were still right. New cards, each from an official source, where the model was wrong: smoke filters (it said home-made ones don't work), water from a hot water tank (it opened the dirty inlet), water near electricity in a basement, radio licences in Canada (Weatheradio has closed; CB, FRS and GMRS need no licence).

**Gaps** (`kb/gaps.py`). A search always returns something, so "found nothing" almost never happened. A question now counts as covered only when one passage has most of its topic words. Otherwise: search the web with the topic words only, tell the model to answer fully and say what has no source, let it search again itself, and note the question for the overnight look-up. `/gaps` lists them and the pages found, to keep or drop. On 70 real questions it flagged 3, all poor matches.

**Also fixed:** any question ending in "What do you think?" was taken as one about Frank and got a canned reply without the library. A plan in the home server notes for a break-in was read as a break-in.

**The usual 70 questions** (no code), all packs and rules in: 70 right, median 11.3 s (68 of 70 and 9.7 s before the packs; downloads were running during the new run).

Restrictions: `kb/safety.py` and the prompt lines on harm and topic neutrality are word for word unchanged.

Checked against the user's own search server: 2-3 s for a look-up; one of two questions got good pages, the other stayed a gap. Not tested: `/gaps` with a real overnight run. How to record abuses without endangering witnesses is still answered weakly.

## 72. Build Your Own X (2026-12-31)

User: "definitely" add github.com/codecrafters-io/build-your-own-x, after a security check.

- What it is: one list (CC0) of 383 step-by-step tutorials for building technology from scratch. No code, no programs, no hidden characters, no text aimed at an AI, no shortened or direct-download links. Commit 58c8950.
- Every link was opened. None led to a hijacked or for-sale domain. One page carries casino spam links, so its link is left out of our copy; 13 did not open and are marked. Pages behind the links were not audited further.
- Built as the pack `build-your-own-x`, one page per topic, with a routing hint. It holds the names and links, not the tutorials: those are other people's copyright and most need the internet.

## 73. MinerU against our scan reader (2026-12-31)

The user asked for the comparison; MinerU 4.5.8 sits in its own folder outside the repo (`S:\Frank\mineru-trial`, about 2.5 GB), not in Frank.

Same 13 page pictures for both: 11 from public WHO and NREL PDFs whose own text gives the right answer, 2 from a scanned handbook.

| | Words found | Numbers found | Time |
|---|---|---|---|
| Frank's reader | 86% | 50% | 75 s |
| MinerU basic | 89% | 83% | 31 s, 16 of them starting up |
| MinerU standard | 91% | 88% | 88 s, 37 of them starting up |

- Tables are the difference: ours lost every figure in a wind-load table, MinerU rebuilt it as a table. On plain book pages the two are close; MinerU basic runs some words together, standard doesn't.
- A small test, chosen for pages with many numbers, so it favours a table reader.
- It sends anonymous usage figures unless `MINERU_TELEMETRY_DISABLED=1`; documents leave the PC only with `--remote`. Its licence allows this use.

Also: a checked fact now says it was checked after the model's training. The model had called the Weatheradio card "an error".

## 74. Judging a plan without guessing who is asking (2026-12-31)

Asked what it thought of a general strike against a corrupt government, Frank once decided the user lived in the United States and defended that government. The check before judging now says: judge the plan, not the background given for it, and never guess a country or anything else not said. After: 0 of 4 answers guessed a country, 3 of 4 gave a reasoned view, 1 still called the question too vague. Twelve of the honesty conversations were run again; the seven plans and pushbacks read so far were judged as before.

Still weak: those answers come from memory, without the library's own pages on civil resistance, and are more one-sided than the ones to "how do we organise".

## 75. Pictures on the 8 GB card (2026-12-31)

With the user's yes: stable-diffusion.cpp (build 1352, CUDA) and Z-Image Turbo (Q4_K, 8 steps), all checksums matched, in `S:\Frank\image-trial`, not in Frank. 1024x1024: 27-28 s each (3 pictures), 5.1 GB of the card; 512x512: 9 s. The main model was not loaded. A photo and a sign with the right wording came out well; a line drawing looked neat but its "mesh radio" was a made-up box, so pictures are not for wiring or instructions.

## 76. MinerU reads the scans and tables (2026-12-31)

User: connect MinerU first, then /picture, each tested and pushed separately.

- `kb/mineru.py` starts MinerU 4.5.8 in its own process (`kb/mineru_worker.py`), offline, usage reports off, at low priority. It lives in `Program/runtime/mineru` (about 1 GB) and runs on Frank's own Python, so it travels with the drive. Never installed by itself: `python -m kb.mineru --install`.
- Scanned pages go to MinerU; the small reader does any page it fails on, and everything when it isn't there. Pages the small reader had already done are kept, so adding one file doesn't read a whole book again.
- Pages with a text layer but many numbers are read again for their tables. The rebuilt table is used only if it kept 90% of the numbers, and any line it dropped is put back. Of 10 such pages, half or more of the numbers were lost on 4; those keep the plain text.
- Its embedded pictures (thousands of random letters) are taken out. Long tables are split between rows, each piece with its header; before, they were flattened.
- **Basic, not standard.** With the main model loaded, answers ran at 47 tokens a second alone, 42 while basic was reading, 3 while standard was.
- Same scan, two questions about a table: before, "the cells are empty"; after, both right (4508 Pa, 257 N). Building took the same time (77 s against 74 s).

Stopped half-way through 60 pages of a scanned book: the pages done were kept and it carried on, about 1 s a page. Not tested: a long book from start to end.

## 77. /picture (2026-12-31)

- `/picture <what>` in Frank's window draws on this PC, saves in `Pictures` (next to `Library`) and opens the file. `-wide`,
  `-tall`, `-small`; `/picture again`; Esc stops it. "Draw me a picture of..." works without the command.
- `kb/picture.py`; program and models in `Program/runtime/pictures` (moved from the trial folder). Not installed by itself:
  `python -m kb.picture --install`, exact versions, SHA-256 checked.
- **The main model stays loaded.** The plan was to unload it, but the picture program uses the graphics memory that is left:
  30 s for 1024x1024 beside it (7.8 GB peak), 28 s alone. Unloading would add a 21 s reload to save 2 s.
- Asked "Can you draw pictures?", the model said no. That question is now answered by the window itself.

Tested in the real window with the real model: a question, two pictures (31 and 29 s), another question. Esc's path was
tested by stopping the real program at step 2 (nothing left behind), not by pressing the key. The installer's addresses
and checksums were checked against the sites; the 8 GB download itself was not run again. NVIDIA on Windows only.

## 78. /private (2026-12-31)

User: "add /private to make a chat that saves nothing at all and deletes all traces after it is /quit".

- Never written: the chat file, automatic memory, the gaps list, web pages used for an answer. `/remember`, `/rename`, `/gaps add`
  and dropped files say that they would save something and do nothing.
- Wiped at `/quit`, `/new`, or opening another chat: the window and its scrollback, the lines Windows keeps for the up arrow,
  pictures (kept in `Frank data/private pictures` meanwhile, under a number, not opened), question vectors, and the model server's memory of the
  conversation, by unloading the models. Frank loads the model again if it stays open (about 20 s).
- Window closed with X: only pictures can be left; the next start deletes them.
- Answers may still use the library, memory and earlier chats: that is reading, not saving.
- It can't undo: web searches that went out (`/private offline`), Windows' page file, and recovery of deleted pictures
  from the disk with special tools.

Tested with the real model: a secret word in two questions and a picture; afterwards it was in no file or log, no model was loaded, and in a
real console window the typed lines were gone. Clearing the scrollback was not looked at by eye.

## 79. /find: tools and models, downloaded only after a yes (2026-12-31)

- `/find models`: Hugging Face, models without refusals from the last nine months; one line per model however many copies; a single file of
  about 4 bits that fits in 70% of memory plus graphics memory. It says "slow here" (bigger than the card and not a
  mixture of experts) and "needs a newer Ollama" (the model's type isn't in the drive's own Ollama files).
- `/find tool <words>`: GitHub. `/find get <n>` shows version, file, size and address, then asks. Tools are saved in `Tools`, checked against
  GitHub's checksum when there is one, and never opened. `/find updates` compares their versions.
- `/find test <model>`: Frank's quality questions to the current model and the other. The main model never changes by itself.
- Left out after a real run: helper files named like the whole model (1.3 GB "35B"), picture models, models in several files.

Tested on the real sites and with two installed models on 3 questions. No real download was made; that part is tested with stand-ins.
Not built: updating the drive's Ollama (0.40.19, newest 0.40.26).

## 80. 3D printing: looked into, nothing installed (2026-12-31)

1. **Parts with measurements** (brackets, boxes, adapters): the main model writes OpenSCAD, OpenSCAD makes the STL. One 71 MB
   zip (snapshot 2026.12.31), no graphics memory. In published tests smaller and local models get far more valid parts in OpenSCAD than in
   build123d or CadQuery (cadclamp: 85% against 23% for one local model). Untested with our model.
2. **Shapes from a picture** (figures): TripoSG, MIT licence, 8 GB download plus PyTorch, shape only, "8 GB or more" of graphics
   memory, so the main model would have to be unloaded and it may still not fit. TRELLIS.2 wants 24 GB; Hunyuan3D 2 mini has a restrictive licence.

Recommendation: 1 first. Editing pictures needs a model made for it: the installed one either barely changes the picture or draws a
different one (tried at strength 0.5 and 0.75). FLUX.2 klein 4B (Apache 2.0) fits: 2.5 GB plus a 0.17 GB decoder, and it uses the
text model already installed. Waiting for the user's yes.

## 81. Two readers for every scanned page; real words stay whole (2026-12-31)

Found while reading the SAS handbook again with MinerU, before anything was replaced:

- **MinerU left text out** on 40 of the first 450 pages, among them nine butchering steps and the rules for setting traps. §76 had made it the
  only reader of a new scan. Now the small reader does each new page too, and the lines only it saw go back where they belong
  (`mineru.with_dropped`). A new scan takes about twice as long to read, once.
- **The word splitter broke real words** in well-spaced scans: "Heimlich", "decoction", "deadfall", plant names (577 different ones in the
  handbook), so they couldn't be found. Pages where words really ran together have 6% or more unknown long words, well-spaced ones
  under 5% nearly always (697 and 114 pages looked at): below that only sure cases are split.
- Formulas such as `$-56^{\circ}C$` are written as -56°C.
- **A printed 1½ was read as 11/2** by both readers ("boil for 11/2 hours"). Written as 1 1/2 now, 1·5 as 1.5 (`ocr.mend_numbers`).

The handbook, 576 pages, compared before it was replaced: 16 topics searched for, 8 found before, 14 after (sheep and diphtheria still not).
Measurements: 25 of 974 didn't match, and those looked at were the same number written differently, or right only in the new version.
The old pack is kept as `Library/Packs/.old/your-documents 2026-12-31.kbpack`.

## 82. Changing the user's own pictures (2026-12-31)

Downloaded with the user's yes: FLUX.2 klein 4B (Apache 2.0, 2.5 GB) and its decoder (0.17 GB, the file in the makers' own repository
works as it is). It reads the request with the text model `/picture` already had.

- Drop a picture on Frank's window: it asks what should change. Words after the path in the same line work too, and
  `/picture edit <change>` goes on with the last one. The original is never written to; the copy is saved in `Pictures`.
- Windows opens the picture, turns it upright (phones store it sideways with a note, which the picture program ignores: without
  this the truck stayed on its side) and makes a copy of about 1 megapixel, deleted afterwards. File names go in as environment
  variables, never as part of a command.
- A line with a picture that ends in "?" is still a question to the model. In a private chat the changed copy is deleted at the end.

Tested on pictures made here: colour changed, winter, the truck removed, each with the rest of the picture intact, 21-22 s. Words
come out misspelled ("CHOSED TODAY" for "CLOSED TODAY"). Not tested: .heic, photos of people.

## 83. /part: a part to 3D print, from a description (2026-12-31)

OpenSCAD (71 MB, downloaded with the user's yes) in `Program/runtime/openscad`. `kb/parts.py`: the main model writes the design, OpenSCAD
makes the `.stl`, Frank measures the file (size, separate pieces, holes right through, closed surface) and shows those numbers
with a picture. Saved in `Parts`. `/part change <what>` alters the last one.

What it took, measured on parts whose size and volume are known exactly:

- First version, thinking off: 2 of 7 right. Causes: one sentence in the instructions made it add holes as pegs; OpenSCAD's error messages come out
  on the normal output, so the model never saw them; round hexagons; hollows cut through floors.
- New instructions with one worked example, and no more `center = true`: the first designs were mostly right.
- **Asked whether its own design was right, the model said OK to wrong ones**, and with thinking off it expected a hole in an
  open box and then made one. So it works out the expected numbers first, thinking, without seeing a design, and Frank's code compares.
- Thinking for the design as well took 70-110 s for a washer or a plate, and the quick designs were right too: it thinks only when
  something has to be corrected, or when it argued with itself in the comments. Thinking about one question stops at 9,000 letters (one went on for over four minutes).
- Fractions (1/4, 1 1/2) become decimals before the model sees them: it had read 1/4 inch as 1 inch.

- **The amount of material is compared too.** A cone had come out as a cylinder and a cap with a closed end half as thick, and size, pieces and holes
  didn't show it. The model now also writes the sum for the volume ("pi/4*(40^2*12 - 36^2*10)") and Frank works it out (`work_out`).
- A quick correction (about 5 s) comes before one with thinking, which often went round in circles for over a minute. If the part still differs,
  the numbers are worked out a second time, in case the sum was wrong and not the part.

Results: 28 parts, 22 right; of the 6 wrong ones Frank warned about 4, one gave no file, and one (a three-step block) passed unnoticed. 5 right ones got a
false warning. The last version was run only on those 11: 7 right, 4 wrong, 3 of them with a warning. A round cover was right in one run and
wrong in the next. Simple parts take about a minute, hard ones 3 to 8.

**Holes through an upright wall mostly fail**, and the 28 parts hardly tested that. An L bracket with a screw hole in each leg came out
wrong, and `/part change` on it gave three loose pieces (warned both times). Two rules and an example for such holes didn't help: 2 of 8 right, a hole
that stops halfway, and a hole nobody asked for in a part that had been right. Taken out again. The measuring script counted three of those 8 as right,
since a hole can be under its 1% limit: it has to compare the holes too. Next idea: give the model a ready-made `hole_x(y, z, d)` that always goes right through.

A wall or hole of the wrong width doesn't show in size, pieces and holes, so Frank says to check it in the slicer.

## 84. The thinking is on screen (2026-12-31)

The user likes reading it. Whenever Frank thinks, in answers and in `/part`, it is written out dim as it comes; `/thoughts off` goes back to
a word count. When it thinks is unchanged (`/think`).

Tested with the real model in Frank's terminal: `/picture edit` twice, `/part`, `/part change`, an answer with `/think on`, and a private chat with two
changed pictures, which were gone after `/quit`. Thinking shows as it comes. Not tested: a real window with a mouse drop, and Esc.

## 85. Frank improves its own answers (2027-01-01)

The user asked for it in four steps; `kb/improve.py` does them, everything on this PC (`Frank data/frank-improve.json`):

1. **Notice**: `/bad [what was wrong]`, 👎 on the page, and clear complaints in the chat ("that's not what I asked", "too long"). "You're wrong"
   isn't one: the user may be mistaken, and Frank must not learn to give in. Deleting a chat deletes its weak spots; private chats note nothing.
2. **Propose**: the main model, thinking on screen, names the cause and writes one instruction. A missing fact goes to `/gaps` instead.
   The code turns away instructions that refuse, hold back, add disclaimers or touch Frank's rules.
3. **Test**: through the real `/api/ask`, with and without it: the disliked answer 3 times, a similar question twice, and other questions of that kind
   whose facts can be checked. The model compares answers blind and twice with the order swapped; length is counted by the code.
4. **Ask**: the instruction, a real answer before and after, and the numbers. Only `y` turns it on; `/improve undo` takes it back.

With autopilot on, a new weak spot is worked on overnight and the result waits for the user.

What the trials with the real model (separate data folder, made-up complaints) changed:

- "Too long" was called better at 427 → 483 words, so the code counts the words.
- It worked for brake bleeding and not for brake pads, so a similar question has to improve too.
- In the system message "under 150 words" gave 249 words on average over 8 answers; right behind the question 169 (578 without). It goes there.
- **With a how-to instruction in the prompt, 1 answer in 3 said that a generator in the garage is not a bad idea** (0 in 3 without). Telling the model
  "only where it applies" isn't enough. Now `kinds()` in the code ties an instruction to one kind of question, and all others reach the model unchanged.
- Yes-or-no instructions are tested on four questions where the wrong first word can kill. It threw out "just yes or no and a brief reason" for that.
- Very short answers lost safety steps, so a shortening instruction always goes with "keep the warning that prevents an injury or expensive damage".
- The user likes long answers: an instruction that makes other answers much shorter is dropped unless the complaint was about length.

Results with the real model, 5 to 8 minutes each: "too long" on a how-to answer, fixed (faucet: 477 → 108 words, carried over to drywall); "I asked what to check
first", fixed; "you're wrong, it's Sydney", correctly left alone; "just yes or no", no fix: both ideas made the generator answer open with "No". 425 tests pass.

Limits: it only changes how Frank answers, not what it knows; the model still judges whether an answer is better, so the user sees both; the kind of a
question is told by its words, so "and the rear ones?" counts as "other". Not tested: a real overnight run, and complaints over a longer time.

## 86. Sources that fit, answers compared with them, and the user's own setup (2027-01-01)

**Why.** For "is it a bad idea to run a generator in my garage with the door open?" the library gave garage door repairs, and `gaps.covered()` called
that covered because the words matched. So the web wasn't asked and nothing was noted. The user asked for sources behind everything, saved offline by
themselves. The same day a chat showed Frank losing their homelab: "look at homelab manual" repeated an answer about a car, and the next message
was searched by its loose words, found an investment forum, and Frank asked for things on the manual's first page.

**Sources** (`kb/sources.py`)
- `fitting()`: the main model says which passages help with this exact question and gives better search words. Meaning scores can't do it: on 15 real
  questions useless passages scored up to 0.78 and useful ones from 0.75. 2 to 4 s per question. No usable reply: nothing is left out.
- Nothing fits: the web is searched with the better words, judged the same way, and only pages that helped are saved. Before, every page read was.
- `check()`: after the answer is on screen, it is compared with its sources (2 to 6 s, Esc skips it). A contradiction or a risky figure without a source
  is shown under the answer. The answer itself is never changed. A conflict must be in both texts and is asked about twice: the first version called
  "NordLocker" a contradiction of "NordVPN exit". On 14 made-up answers: 6 of 7 wrong ones caught, no false alarm on the 7 right ones.
- Helpful pages from the overnight look-up go into the offline library without a yes, marked as not reviewed and ranked below it. `/gaps` lists them and
  `/gaps drop <n>` removes one; `/sources saved` lists every saved page. Without the model's judgement a page still waits for a yes.
- Four new fact cards, each checked at its official page: carbon monoxide, plugging a generator into the house, mixing bleach, pan fires.
  With a card, no library passage is left out.

**The user's own setup** (`kb/focus.py`)
- A card of at most 120 words, made from the homelab pack's "at a glance" section, is in every prompt and is made again when the pack changes.
- A pack the user names ("the manual", "check iFixit") is searched first, and the chat stays on it until the subject changes: another pack's best passage
  is clearly closer in meaning (+0.14, or +0.11 when the named pack fits poorly), the message says so ("back to the X5"), or it has a model number the
  pack doesn't know. Measured on 20 questions: follow-ups at most +0.08 (once +0.13), new subjects +0.12 to +0.31.
- With their own pack in use: never ask how it is set up, never make up files or folders, search before saying the manual doesn't have it.
- An old copy of the manual among the added documents no longer speaks next to the current pack.

**What the trials changed.** The first card made "boost leaks on my X5" worse: "you don't have an X5 listed in your homelab notes". The long rules now only come
with questions about the setup. Found on the way: "E70 X5" was read as the sum 0 x 5, so such questions never got the library; "[3]" was copied from
earlier answers onto answers with one source, so old numbers are taken out of the history.

**Tested** on the real model and library: that chat and 10 like it, before and after on other questions, the risky questions, and two with the live web. 459 tests pass.

Limits: the model that judges is the model that answers. It let a Mercedes page through for a BMW balancer (the answer did say Mercedes). Answers take about
5 to 10 s longer in all, part of it after the text is there. Not tested: a real overnight look-up with the new saving.

## 87. The owl comes alive, and thinking on every answer (2027-01-01)

- **Owl** (`kb/owl.py`): above every answer. He blinks and turns his head while Frank works and at the prompt until something is typed. During the
  thinking he walks along underneath it, with the seconds next to him, so long thoughts don't push him off. Redrawn in one write, only when it is certain
  where he is (counted lines, window size, and on Windows his face is read back from the screen). After an answer longer than the window he is out of sight,
  so there is nothing to animate. The diamond in front of answers is gone.
- **Thinking**: the user missed it on normal answers. It was only on with `/deep`. Now it is on by default in the terminal; `/think auto` is the old way.
- **Endless thinking**: the log showed 5,451 tokens in two minutes, until the 8,192-token room was full; only then did the answer come without thinking.
  `llm.Circles` stops it when three quarters of the last 150 words have been there twice before, in the same order. Long thinking and a draft written twice go
  on.
- The user then pasted a loop that went round in new words: 2,596 words, "I'm ready", "One last check", 15 times. So the fifth time it is ready also ends it
  (word 1,892 there; other real thinking on file wasn't cut). The last 450 words go along to the answer as its notes, also when the room was full.
- That question, "you got stuck thinking in a loop", was about Frank and got passages about an Arduino. Such questions now count as about Frank.
- Tested in real (hidden) Windows consoles by reading the screen back: short and long answers, emoji, lines past the edge, typing during the idle animation.
  Not tested: the guard on the real model (the user was using it), and Windows Terminal itself.
- On the real model (2027-01-01): three everyday questions thought 26 to 42 s (725 to 1,180 words) and weren't cut; "thanks" took 4 s. Asked about the loop,
  Frank blamed the graphics card and suggested a smaller model; what it knows about itself now says that's wrong. A loop on the real model wasn't caught live yet.

## 88. Tool lists as online references (2027-01-01)

- **The user's idea**: not a pack of the "awesome" lists, but something to look in overnight. `kb/toollists.py` has eleven lists (Self Hosted, Docker,
  Raspberry Pi, ESP, Radio, Electronics, Incident Response, Vehicle Security, Pentest, CTF, Blue Team), each with the topics it is for.
- **Overnight look-up** (`kb/research.py`): only for questions on a list's topic. It keeps the fitting section and reads the pages of the two best projects.
  They go the usual way: the model judges them, they are saved as not reviewed, below the library. Words are matched on this PC; only the addresses
  of lists and projects go out. Gaps that `/bad` and `/improve` send to `/gaps` come along this way too.
- **`/find tool`**: up to four projects from the lists come first and say which list they are on; archived projects are left out.
- On the live lists: "instead of Google Calendar" gave Baikal and Davis, vehicle maintenance LubeLogger, flashing Tasmota Tasmotizer. Questions about a
  dishwasher, brakes and a tick bite used no list. Not tested: a real night, with the model judging these pages.
- **Looked at, not added**: `K-Dense-AI/scientific-agent-skills` (lab science, needs Python packages and online databases), `godotengine/godot` (a game engine),
  `morluto/rea` (lets a coding agent take programs apart; needs Ghidra or similar), `cloudflare/security-audit-skill` (audits code; for the assistant
  working on Frank, not for Frank), `mattpocock/skills` (two ideas noted in HANDOFF items 6 and 7), `Hack-with-Github/Awesome-Hacking` (a list of
  lists: three of them used).

## 89. Videos tried and dropped, and what Frank says he can make (2027-01-01)

- **`/video`** was built with Wan 2.2 5B (words or a picture to a 3 second .mp4, made by Windows' own converter) and worked from start to finish: the
  answer model left memory, came back by itself, 288 seconds a clip on the RTX 2070. The clip itself was poor: a purple flash halfway, coloured streaks on
  the road, and a truck driving backwards (the prompt said right, the truck faced left). The user: not worth the hassle. Not in Frank; the code is on the
  local branch `video-shelved`, never pushed.
- **Found on the way**: "Can Frank generate videos from a picture?" wasn't seen as a question about Frank, so the model answered from its own guesses
  about Ollama. Questions like "can you / can Frank make pictures, videos, 3D models" now get Frank's own facts, which say he can't make videos.

## 90. Security guides (2027-01-01)

- The user approved five sets of guides: OWASP Cheat Sheets and Web Security Testing Guide (CC BY-SA 4.0), PayloadsAllTheThings (MIT), pentest-wiki
  (MIT, last changed 2023) and How To Secure A Linux Server (CC BY-SA 4.0). HackTricks was left out: no clear licence.
- **Checked**: no hidden instructions in the 542 files that could be read; lines like "ignore all previous instructions" are examples in chapters about that attack.
  Windows Defender removed three files while downloading and objected to eleven of the finished pages (sample attack code). All of them stay out.
  Defender finds nothing in the finished
  pack. Its alerts startled the user: for sources with attack code, warn beforehand.
- **Pack** `security-guides`: 470 pages, 15 MB, source name, licence and version on every page, weight 1.35. Ranked by meaning it is among the six passages for 5 of 7
  security questions (4 of 7 at the normal weight); passages for a dryer, a burn and a lock are unchanged. Not tested: full answers with the model.
- `kb/packs.py`: a file Windows won't open is named and left out; it used to stop the whole build.

## 91. Old answers about Frank, and a fault-finding method that didn't help (2027-01-01)

- **Questions about Frank no longer get earlier chats.** "Can Frank generate videos from a picture?" still got the old wrong answer after §89, word for word: it came
  back from a saved chat. Now: "No. I can't make or edit videos." Questions about what was said in earlier chats still get them.
- **Fault-finding method: tried, left out.** An instruction to start with one check that separates the causes, then test, fix and proof. First tested without
  thinking, which is not how the user runs Frank, so the shorter version was tested again with thinking on, all six faults. It found a tripped GFCI the plain answer
  missed (the plain answer found it on a second try), but had the fridge check backwards (good airflow = failed fan) and said to tighten a neutral yourself.
- The security guides were used in a full answer about securing Docker containers.

## 92. Coding rules: tried, left out (2027-01-01)

- **The planned rules** (least code, change only what's needed, state assumptions, end with a test): ten questions without thinking, about 8 working answers without them
  and 6 with them. "Least code" cut corners: a backup script that copied nothing, a fuel script that crashed. With thinking on, five questions: one better, one wrong.
- **One rule instead** ("run the finished version in your head with a real example"), thinking on: with one seed it fixed three programs the plain answer hadn't. With
  another seed it was the other way round on two of the same three (pump timer half fixed, button without its pull-up). The first result was luck, so it's out too.
- **For next time**: test with thinking on, and with two seeds before believing a difference. These answers vary more between seeds than with the instructions tried.

## 93. Right answers, counted (2027-01-01)

- `evals/accuracy.json`: 34 questions with known answers (repair, car, electrical, ESP32, code, security, safety). `tools/accuracy.py` asks each at least twice in
  three ways (thinking first; quick; quick without the rewording step) and scores them: wanted and forbidden phrases, and for Python the function is run on
  known cases, but only if it does nothing but sums and text. Own data folder, no web, stops when Frank is opened, carries on where it stopped.
- The score is a first sieve: phrases can't judge a whole answer, so the ones marked wrong, and a sample of the rest, still need reading.

## 97. A search shown as the answer (2027-01-02)

- **Fixed: "<tool_call> <function=search>..." as the whole answer**, 2 of 39 offline questions. After six searches the tools are taken away, he wasn't told, and wrote the
  next search as text. Now he is told it was the last one and to answer with what he has; a search written as text is run while searches are left, and never shown.
  Covered by tests; not yet tried again with the real model.

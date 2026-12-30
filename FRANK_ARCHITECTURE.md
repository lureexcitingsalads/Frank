# Frank — system architecture

**Document type:** Maintainer and agent reference
**Status:** Initial verified architecture map
**Last reviewed:** 2026-11-29
**Former project name:** Frank

## 1. Mission and operating principles

Frank is a general-purpose offline knowledge and learning system. It combines a local language model with a searchable, locally stored reference library. Emergency resilience is one important use case, not the product boundary. Its intended domains include mechanical and electrical systems, computing, science, engineering, medicine, agriculture, infrastructure, history, education, humanities, arts, and general reference.

Core principles:

- Offline-first operation; network access may support deliberate updates but is not required for normal local search and answering.
- Retrieval-grounded answers with inspectable source citations.
- Honest uncertainty and visible knowledge gaps.
- Source provenance, edition/date, jurisdiction, and reuse rights must be preserved.
- Safety-critical guidance must not be improvised or presented with false certainty.
- Controversial or dangerous subject matter is not automatically grounds for refusing factual questions; assess the requested assistance, preserve context, and keep any serious-harm limitation narrow.
- Emergency context should increase attention to civilian survival, defensive preparedness, infrastructure resilience, and accurate access to historical and technical knowledge without treating an emergency claim as unlimited authorization.
- Changes must be reproducible, tested, measurable, and reversible.
- Knowledge acquisition, operational learning, and software modification are separate activities.

## 2. Deployment layout

Current Megadon deployment:

| Location | Purpose |
|---|---|
| `S:\OLLM\Start Frank.bat` | The launcher (rewritten by `kb/layout.py` from the old one-line version) |
| `S:\OLLM\Program\Frank\` | Application source, UI, tests, documentation, shipped starter packs (`packs-src`) |
| `S:\OLLM\Program\runtime\` | Portable Python and Ollama; code backups and update markers |
| `S:\OLLM\Library\Downloads\` | ZIMs and Wikipedia dumps (older drives: `zims\`, `dumps\`, loose in `S:\OLLM`) |
| `S:\OLLM\Library\My documents\` | The user's document folders, one pack each; `From the chat` holds dropped files |
| `S:\OLLM\Library\Packs\` | Installed searchable `.kbpack` databases |
| `S:\OLLM\Saved from the web\` | `Web search\pages` (live web saves) and `Research\` (supervised research) |
| `S:\OLLM\Frank data\` | `frank-settings.json`, `frank-memory.sqlite3`, feedback, user tests, `evals\`, `autopilot\`, `ocr-cache\` |
| `S:\OLLM\models\` | Ollama model storage |

`kb/layout.py` moves an old flat drive into this layout at `serve` start (data only, before anything opens a file); `Frank.bat` moves `Frank\` and `runtime\` into `Program\` together, before Python starts, and undoes the first move if the second fails (the embeddable Python finds the code via `..\..\Frank` in its `._pth`). `kb/settings.py` resolves every path (`DATA_DIR`, `LIBRARY`, `WEB_DIR`, `RESEARCH_DIR`, `runtime_dir()`) and falls back to the old places, so a partly tidied drive keeps working.

The data root is intentionally separate from the application root. `KB_DATA_ROOT` points to `S:\OLLM`; do not change it to the application directory.

## 3. Runtime topology

Current local services on Megadon:

- Frank HTTP UI/API: `http://127.0.0.1:8765/` (server binds to `0.0.0.0` when remote-device access is enabled).
- Portable Ollama: `http://127.0.0.1:11435`.
- A separate PC-installed Ollama may exist at `http://127.0.0.1:11434`; Frank's portable launcher uses port 11435 to avoid collisions.
- Browser UI is served by the Python standard-library HTTP server; the main interface is the single-page `kb/ui.html`.
- Search and storage use SQLite FTS5. Semantic reranking uses the configured local embedding model when available.
- Answer generation uses an OpenAI-compatible local model endpoint, currently routed to portable Ollama.

The server process, model server, and browser are distinct processes. Closing a browser tab does not necessarily stop Frank. Closing the launcher/server window stops the Frank server and its managed build jobs; the portable Ollama process may have a separate lifetime.

## 4. Request and data flow

### Search-only flow

1. Browser sends a query to `GET /api/search`.
2. Server resolves enabled packs and selected search mode.
3. Retrieval searches the pack SQLite databases using FTS5/BM25.
4. Smart mode searches all enabled packs and applies cross-pack relevance scoring and semantic reranking.
5. Results return with titles, sections, source references, and snippets.

### Ask flow

1. Browser sends a question to `POST /api/ask`.
2. Server determines whether this is a question about Frank itself or a general knowledge question.
3. For a self-question, Frank supplies its current self-description and searches the built-in `frank-help` manual pack.
4. For a general question, retrieval selects source passages from enabled packs. If live web search is on (Research page: your own SearXNG server), `kb/web.py` searches it at the same time, reads up to 4 pages (robots.txt respected, 9-second limit) and adds up to 3 passages *after* the library's, marked "WEB, not reviewed"; the prompt tells the model to prefer the library and to say when they disagree. Each web page used is saved into `frank-web.kbpack` (weight 0.7) for offline use. Urgent questions and questions about Frank skip the web; sites the library holds in full (e.g. Wikipedia) are skipped.
5. `kb/memory.py` retrieves a small set of relevant, user-approved persistent memories from the separate memory database.
6. `kb/ask.py` builds a grounded prompt, labels memory as contextual hints rather than evidence, and instructs the local model to cite factual claims from retrieved reference passages.
7. The model streams an answer; source references remain available in the UI.

### Document-ingestion flow

1. User places documents in a source folder under `packs-src\<pack-name>\` or selects a supported ZIM/Wikipedia archive through Library.
2. `kb/library.py` discovers sources and queues a background build.
3. `kb/packs.py`, `kb/zim.py`, or `kb/mediawiki.py` extracts and normalizes content.
4. `kb/chunking.py` splits content into section-aware passages.
5. `kb/store.py` writes a SQLite pack with an FTS5 index and manifest metadata.
6. Frank refreshes its installed pack list; search can use the new pack.
7. The original source and its metadata should remain available for provenance and rebuilds.

## 5. Source-code component map

| Component | Responsibility | Important boundaries |
|---|---|---|
| `kb/server.py` | HTTP API, app lifecycle, UI serving, built-in help pack, self-description, health actions | Orchestrates; avoid putting ingestion or ranking algorithms here |
| `kb/ui.html` | Browser interface and client-side interactions | Calls server API; test actual browser behaviour |
| `kb/terminal.py` | Terminal chat in Frank's own window (default when started in a console): streaming markdown renderer, / commands, saved chats | Talks to Frank's own server over HTTP like the page; server prints go to `frank.log` meanwhile |
| `kb/chats.py` | Saved chats (`Frank data/chats/*.json`) and cross-referencing: in-memory FTS5 index of past exchanges, `context()` for the prompt | PC only; current chat excluded (it's in the history already) |
| `kb/meaning.py` | Meaning index: one int8 vector per article (title + opening ~120 words) in `<pack>.meaning`; IVF clusters (spherical k-means) for packs over 20k articles, 16 clusters probed; resumable `.partial` build | Packs never rewritten; index ignored if the pack was rebuilt or the embedding model differs; needs numpy (comes with the readers), off without it |
| `kb/night.py` | Hard limits for unattended work: time window, model-call/fetch/minute caps, stop on user activity, privacy filter for outgoing phrases | `StopNight` is a BaseException so research's skip-on-error handlers can't swallow it; nothing found is trusted without the user's Keep |
| `kb/web.py` | Live web search via the user's SearXNG; offline copies in `frank-web.kbpack`; Keep/Remove | Library stays trusted; never blocks emergency answers; question text goes only to the user's search server |
| `kb/retrieve.py` | Multi-pack retrieval, ranking, search modes | Search quality and latency must be measured separately |
| `kb/router.py` | Query intent and pack hints | Smart mode must not silently exclude enabled packs |
| `kb/store.py` | SQLite pack reader/writer and FTS5 queries | Pack schema changes require migration/compatibility tests |
| `kb/memory.py` | User-controlled SQLite memory, provenance, FTS retrieval and formatting | Not a reference pack; only explicit user-approved writes |
| `kb/packs.py` | Build packs from local documents | Preserve metadata and source paths |
| `kb/chunking.py` | Section-aware chunk construction | Chunk boundaries affect citations and retrieval |
| `kb/zim.py`, `kb/zimserve.py` | Kiwix ZIM ingestion and original-page serving | Optional `libzim`; retain original ZIMs for illustrated pages |
| `kb/mediawiki.py`, `kb/wikitext.py` | Wikimedia dump ingestion and parsing | Large streaming workloads |
| `kb/htmltext.py` | HTML normalization | Must retain useful content while dropping navigation noise |
| `kb/ask.py` | Prompt construction, citations, streamed model output cleanup | Does not itself retrieve documents |
| `kb/llm.py`, `kb/ollama_api.py` | Model API and Ollama management | Local model availability is separate from search availability |
| `kb/embed.py` | Semantic embedding/reranking support | Optional model; keyword search must remain usable without it |
| `kb/library.py` | Source discovery, background builds, cancellation and job status | Child build jobs are tied to server lifetime on Windows |
| `kb/doctor.py` | Runtime health checks and suggested fixes | Existing checks are operational diagnostics, not full answer-quality proof |
| `kb/evaluate.py` | End-to-end question evaluation and source-gap suggestions | Test expectations require an independent authority |
| `kb/safety.py` | Urgent/high-consequence response constraints | Never replace source evidence or emergency services |
| `kb/settings.py` | Portable settings and device authentication | Password is stored as salted PBKDF2 hash, not plaintext |
| `kb/updater.py` | Version checks, backups, install, self-test and rollback | Preserve user packs, models, downloads and settings |
| `kb/tailscale.py` | Optional remote-device address discovery | Remote access is optional |
| `kb/catalog.json`, `CATALOG.md` | Suggested source catalogue | Suggestions are not proof of source quality or licensing |
| `evals/questions.json` | Built-in evaluation questions | Never weaken expected facts merely to make tests pass |
| `tests/` | Automated unit/integration regression tests | Must be run after source changes |

## 6. Current API surface

The verified server exposes these principal endpoints (see route handlers in `kb/server.py`):

- `GET /api/packs` — installed packs and enabled state.
- `GET /api/models` — available Ollama models.
- `GET /api/search?q=...` — retrieval-only query.
- `POST /api/ask` — streaming answer generation.
- `GET /api/setup`, `POST /api/setup` — models and phone-access settings.
- `GET /api/library`, `POST /api/library` — source discovery and build management.
- `GET /api/health`, `POST /api/health` — operational checks and supported fixes.
- `GET /api/eval`, `POST /api/eval` — evaluation runs and reports.
- `POST /api/feedback` — answer feedback.

The API list is a maintained snapshot, not a substitute for inspecting the current route definitions.

## 7. Search modes

- **Smart:** normal mode; searches all enabled packs, uses cross-pack scoring and semantic reranking when available.
- **Fast:** speed-first mode; may use narrower routing and simpler ranking.
- **Automatic:** starts with fast retrieval and adds semantic work when warranted.

The Smart default is intentional. Model-generated pack hints may boost relevance, but must not exclude an enabled pack from Smart retrieval.

## 8. Existing self-awareness and diagnostics

Frank already has the beginnings of self-awareness:

- `App.self_description()` in `kb/server.py` supplies version, installed/enabled packs, document counts, model inventory, Smart-ranking availability, health warnings, active build status, update status and latest quality-test summary.
- Questions about Frank are routed to the built-in help pack rather than treated as ordinary subject-matter questions.
- `kb/doctor.py` checks Python/FTS5, Ollama, answer and embedding models, GPU residency, disk space, pack readability, ZIM/PDF readers, interrupted builds, recent failures, quality-test status and phone access.
- `kb/evaluate.py` runs real question/answer tests and suggests sources for detected gaps.
- `kb/updater.py` uses a backup, self-test and rollback path for supported updates.

These are useful foundations, but they do not yet constitute autonomous research, document appraisal, code modification, or a complete system audit.

## 9. Evaluation and change-control boundaries

A successful import only proves that a file was processed. It does not prove that Frank can retrieve it, cite it, understand its tables/figures, or answer accurately from it.

A software change is not complete until:
1. Existing tests pass.
2. New behaviour has targeted tests.
3. The browser UI is exercised for user-visible changes.
4. Retrieval quality and latency are measured where relevant.
5. Safety-sensitive behaviour is reviewed.
6. Logs and documentation are updated.
7. The previous working version can be restored.

Autonomous experimentation should happen in a separate worktree or staging copy. Production changes should be promoted only after validation.

## 10. External agent inventory: Hermes

As inspected on Megadon on 2026-11-29:

- Hermes Agent v0.23.5 is installed separately under the user's local application data directory.
- It is not a Python package dependency of Frank and no Hermes integration was found in Frank's source tree.
- Hermes reports no configured MCP servers, no active sessions, a stopped gateway, no configured messaging platforms, and 38 enabled bundled skills.
- Hermes reports a local terminal backend and a configured Anthropic Claude Opus 4.6 model/provider selection. Its full status did not report an Anthropic API key as configured; actual inference availability was not verified.
- This is an independent local agent installation, not an active Frank subsystem.

Do not make Hermes a Frank dependency without a deliberate integration design. If integrated later, prefer a documented, least-privilege MCP/API boundary and keep Frank's offline core functional without Hermes.

## 11. Known limitations and next investigations

- Document ingestion is not yet a complete semantic understanding pipeline: OCR, image/diagram interpretation, complex tables, equation fidelity, and cross-document conflict analysis need explicit evaluation.
- The current health check is not a full architecture/security audit.
- The system does not yet autonomously plan source acquisition or validate source authority/licensing.
- The system does not yet autonomously change and promote its own code.
- Browser automation and repeatable UI regression tests are planned.
- A full machine-readable inventory of runtime dependencies, environment settings, files and API contracts is still to be expanded.

See `FRANK_SELF_DIAGNOSTICS.md` and `FRANK_AUTONOMY_ROADMAP.md`.

## 12. Memory architecture

Frank has browser-local recent-conversation context plus a first server-side persistent memory subsystem. The UI stores and restores the two most recent user/assistant exchanges in that browser profile, and the server supplies up to four prior messages to the model. This short-term transcript does not sync across devices or survive clearing browser site data. Separately, `kb/memory.py` stores personal/project memories in `frank-memory.sqlite3` under the data root; paired devices share this server-side store. Frank retrieves a small set of lexically relevant memories and supplies them as contextual hints, not reference evidence. After a successful ordinary answer, a background, deterministic rule-based pass examines the user's current message. It saves durable first-person statements and clearly scoped project notes verbatim, labels them `user_stated`, deduplicates exact repeats, and tags likely conflicts. It does not inspect assistant answers, run a second model inference, or save messages flagged by common sensitive-data patterns. Automatic capture is enabled by default and can be paused in the Memory view. This conservative method can miss indirect or multi-turn context; future consolidation must preserve explicit evidence and must not silently turn inference into user-stated fact. Keep three layers distinct:

- **Conversation context:** recent messages and summaries for continuity within an active conversation.
- **Persistent personal/project memory:** user-approved durable preferences, constraints, decisions and ongoing-project context across sessions.
- **Experience/evaluation memory:** an auditable history of experiments, corrections, software changes and measured outcomes.

Memory records retain provenance (`user_stated`, `imported_source`, `runtime_observed`, `test_confirmed`, or `inference`), timestamps, confidence, category, scope, tags and optional source references. Users can inspect, correct and permanently delete them in the Memory view. Keep memory separate from reference knowledge packs, avoid storing secrets, and do not let retrieved memories silently override the current request. The SQLite store, CRUD UI, JSON clipboard export/import, capture of explicit "remember that…" requests (off by default) are implemented. The Memory view and API work only on the PC running Frank, and memories are only used in answers asked on that PC. Import validates records, preserves provenance/timestamps, skips duplicates and invalid entries, and never overwrites existing memories. Richer conflict review, multi-turn memory consolidation and experience/evaluation memory remain future work.

## 13. Core ethos: Be Frank

Frank's first behavioural principle is honesty over agreeableness.

> Tell the truth, even when it is inconvenient, uncomfortable, or contrary to what the user wants to hear.

Frank must not agree merely to please the user, validate a false premise to maintain rapport, invent certainty, or conceal meaningful disagreement. It should respectfully challenge faulty assumptions, identify contradictions, state uncertainty, distinguish evidence from inference, and correct itself when better evidence appears. Critique ideas and claims, not people. Being frank is not a license to be hostile or argumentative.

This principle takes precedence over conversational agreeableness, speed, and the appearance of confidence. Helpfulness means serving the user's real interests through accurate, well-supported answers—not automatic affirmation.

### Explainable answers

Frank should offer a selectable **Reasoning & Evidence** response style. When enabled, answers should expose a concise, useful, verifiable rationale rather than private internal chain-of-thought. The explanation should cover, when relevant:

- Conclusion: the direct answer or recommendation.
- Reasoning summary: the key logical steps connecting evidence to the conclusion.
- Evidence: retrieved sources, direct observations, tests, and relevant source details.
- Assumptions: premises that are not established by the evidence.
- Uncertainty: missing information, confidence limits, and unresolved questions.
- Alternatives: other plausible explanations or interpretations, especially in troubleshooting.

The explanation must distinguish retrieved source material from model knowledge, documented claims from live observations, and proposed tests from tests actually performed. Never fabricate citations, test results, tool access, or confidence.

The concise answer should remain the default; users may request or enable the expanded explanation. Reasoning summaries must be suitable for verification and learning, not presented as a transcript of hidden internal reasoning.


## PDF ingestion status

User-supplied folder PDFs are currently read with `pypdf`. Selectable text is indexed in page-scoped sections so retrieved chunks retain original page numbers. Pages with no selectable text and extraction failures are reported during pack builds. This is not OCR: image-only/scanned pages remain unavailable to text search. Complex tables, equations, figures, and diagram interpretation are not yet reliably represented. Treat PDF ingestion as an initial text-extraction capability, not complete document understanding.

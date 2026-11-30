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

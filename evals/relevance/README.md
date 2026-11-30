# Frank retrieval relevance review

This folder contains a human-judged retrieval benchmark scaffold. It is separate from the production question set and does not change Frank's runtime or installed packs.

## Why this exists

The previous optimizer scored passages by literal overlap with expected words. That can reward a passage that mentions the right terms while being about the wrong subject. This review set records judgments about the actual retrieved excerpt.

## Review labels

| Label | Meaning |
|---|---|
| 3 | Directly relevant: materially helps answer the exact question, with suitable context. |
| 2 | Partially relevant: useful supporting context, but incomplete or indirect. |
| 1 | Tangential: shares terms/topic but does not materially help answer. |
| 0 | Irrelevant, misleading, unsafe for the asked task, or wrong subject. |
| null | Not reviewed yet. |

Judge the passage, not the keyword match. Use `review_note` for concerns such as wrong jurisdiction, outdated advice, poor source authority, missing safety context, or a passage that only matches the wording.

## Files

- `reviewer.html`: standalone local review UI. Open it in a browser, load one candidate JSON file, grade passages, and export your reviewed JSON. It uses no network services; excerpts are rendered as text, not HTML.
- `review-candidates-first-batch.json`: recommended starting point — 14 diagnostic questions and 128 candidates, with the top 5 current fast-route results and top 5 broad all-pack results per question.
- `review-candidates-first-batch-metrics.json`: initial empty-label metrics file for that batch.
- `review-candidates.json`: generated excerpts for the existing 30-question baseline (780 candidates).
- `questions-broad-draft.json`: 55 proposed retrieval questions across 11 broad subject areas. They have no expected facts yet and are not production tests.
- `review-candidates-broad.json`: generated candidate results for the broader draft (1,437 candidates).
- `preliminary-findings.md`: ungraded observations from the first route/result inspection.
- `build_relevance_review.py`: reproducible, local-only candidate exporter; accepts `--questions` and `--output`.
- `build_first_review_batch.py`: creates the smaller 14-question review batch.
- `score_relevance_review.py` is in the repository diagnostics folder; it reports metrics after partial or full review.

The existing 30-question set has a 24/6 development/holdout split. The broader 55-question draft has a 33/22 split. The first review batch has 11 development / 3 holdout questions. Do not use holdout judgments to tune routing or ranking. These are preliminary query-level splits, not a statistically robust final benchmark.

## Candidate construction

For each question, the exporter stores the current deterministic fast-route top 8 and a diagnostic all-installed-packs top 20. The all-pack results are a **broad fast-search probe**, not a gold-standard recall measurement or a proposed production configuration. They use the existing lightweight ranking and can themselves be noisy. Duplicate passages are merged, retaining both ranks where applicable. A missing rank means that retrieval path did not return that passage.

## Scoring

After exporting reviewed JSON from the UI, run:

```powershell
S:\OLLM\runtime\python\python.exe S:\OLLM\Frank\diagnostics\score_relevance_review.py --input "$env:USERPROFILE\Downloads\review-candidates-first-batch-reviewed.json"
```

For the larger baseline or broad set, load that JSON in the reviewer and pass its exported filename to the same `--input` argument. The scorer reports Precision@K, MRR, nDCG@K and judged-pool recall where the reviewed data is sufficient. Precision@K requires all returned top-K items for that query to be judged; nDCG and judged-pool recall require the full candidate pool to be judged. Partial reviews are allowed, and incomplete metrics are left blank rather than guessed.

These metrics apply only to the reviewed candidate pool. They do not establish corpus-wide recall, answer correctness, citation correctness, source authority, freshness, or end-to-end answer quality. The current built-in 30 questions are too small and too preparedness-heavy to represent Frank's intended broad general-knowledge scope. The 55-question draft is a starting point, not a validated benchmark; review wording and add authoritative expected facts only after checking sources.

## Safety and reproducibility

The exporter reads installed packs and the supplied question file. It does not modify production code, packs, settings, model configuration, or the source question set. It makes no network or model calls.

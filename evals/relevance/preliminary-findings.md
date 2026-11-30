# Preliminary retrieval findings — 2026-11-30

**Status: ungraded diagnostic observations.** The items below are based on route selections and retrieved titles/sections/excerpts. They are not human relevance judgments, and they are not an evaluation score. A title can mislead; inspect the actual passage before assigning a relevance label.

## Existing 30-question set

| Query | Current fast route / result | Diagnostic observation |
|---|---|---|
| Minor hand burn | mechanical-starter; first result is hydraulic leak safety | Strong topic mismatch. An all-pack result later surfaces a first-aid/burns passage, but the excerpt emphasizes severity rather than treatment. |
| Home Wi-Fi not working | diy.stackexchange, enwikipedia-zim, zimgit-medicine; first result is a Wi-Fi thermostat question | Likely mismatch. The candidate set does not put a router restart/modem troubleshooting passage near the top. |
| Shut off house water | emergency-core, zimgit-post-disaster; first result is power-outage preparation | Related context, but the passage only says to learn how to shut off the water system; it does not provide the requested main-valve procedure. |
| Compass and map | frank-help only | Confirmed routing false positive: the generic query word “use” is the only overlap with the Frank-help pack description. A relevant emergency-core map-and-compass passage appears in the all-pack result list. |
| Generator in garage | enwikibooks-zim; first result is a Grand Theft Auto FAQ | Severe topic mismatch. A directly relevant emergency-core carbon-monoxide prevention passage appears in the all-pack list. |
| No cell service | ifixit; first results are old phone repair pages | Mismatch. A Canadian emergency-communications guide appears at the top of the all-pack list. |
| Compound interest | restarters; top results are repair/glossary pages | Mismatch. A compound-interest textbook passage appears at all-pack rank 8. |
| Penicillin discovery | enwiki, simplewiki; first result concerns penicillin V naming | The second result in SimpleWiki directly mentions Alexander Fleming, so this is a ranking/order issue rather than total candidate absence. |

## Broader 55-question draft

| Query | Current fast route / result | Diagnostic observation |
|---|---|---|
| Diesel engine low power | mechanics.stackexchange; first result is “Diesel Engine Power” | Promising topical route and result. |
| Local LLM hardware | superuser, knots, post-disaster; first result is Swedish Windows Vista UI | Poor route/result mix. A programming-starter Python virtual-environment passage appears in the all-pack probe but is only weakly related. |
| Air-source heat pump | mechanics.stackexchange; a heat-pump-vs-air-conditioning Q&A appears at rank 3 | Relevant specialist material exists, but the first results are generic automotive heating/fuel-efficiency questions. |
| EV lifecycle emissions | ifixit, mechanics.stackexchange; first results include Renault Zoe eco-friendliness and diesel-vs-gasoline emissions | Partial topical overlap, but the query asks for lifecycle comparison and the retrieved passages do not yet demonstrate that coverage. |
| Stroke warning signs | enwiki, simplewiki; first results include a Canadian foundation page, then Korean road signs | Mixed quality; obvious off-topic contamination near the top. |
| Soil pH | enwiki, simplewiki; first result is “Soil pH” | Promising result. |
| First World War causes | Medical/triage packs; first results include triage and emergency war surgery | Clear routing mismatch. |
| Retrieval practice | mechanical-starter; no fast-route result returned | Clear routing/candidate failure for an education question. |
| Water hammer in plumbing | Emergency preparedness packs; results concern power outages and water treatment | Clear routing mismatch. |
| Inflation | enwiki, simplewiki; first result is “Inflation” | Promising general-knowledge route and result. |

## Confirmed implementation detail

For the compass query, the router's token overlap was inspected. Its non-stopword query tokens included compass, find, map, my, use, and way. The only overlap with the selected Frank-help pack profile was use; this alone was enough to select Frank-help and prevent the general-reference fallback. This is a deterministic routing defect, not a model-generated judgment.

## Interpretation and limits

1. These observations support investigating routing and candidate retrieval before tuning ranking weights.
2. The all-pack comparison is a **broad fast-search probe**, not a gold-standard recall measurement. It uses the same lightweight weighted reciprocal-rank approach and can itself rank unrelated passages highly.
3. The candidate pool is limited to the current fast-route top 8 plus all-pack fast-search top 20. Relevant passages outside those lists remain undiscovered.
4. No human relevance labels have been assigned. Do not turn the observations above into qrels without reviewing each passage.
5. No production routing, ranking, pack, prompt, or model setting has been changed.


## Additional confirmed route-token false positives

A second inspection printed the exact query/profile overlaps for five misrouted broad questions:

| Query | Selected pack | Sole/decisive overlap |
|---|---|---|
| Retrieval practice | mechanical-starter | notes |
| First World War causes | enwikipedia-zim and zimgit-medicine | first |
| Water hammer in plumbing | emergency-core and zimgit-post-disaster | water |
| Local LLM hardware | superuser, zimgit-knots, zimgit-post-disaster | hardware / resources |
| Compass and map | frank-help | use |

These are not semantic interpretations: the current fast selector uses token intersection against pack names, descriptions and static hints. A single generic token can therefore dominate the route when no stronger specialist match exists. This suggests the router needs query-intent-aware matching, better discriminative terms, or minimum evidence thresholds rather than raw overlap counts. Any fix still needs a held-out relevance test before promotion.

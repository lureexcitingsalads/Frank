"""Build a normalized, unscored Phase 1 evaluation question-bank draft."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evals" / "phase1" / "question-bank-v1-draft.json"

ADDITIONS = [
("law-jurisdiction-bc-safety","law and jurisdiction","How do occupational health and safety requirements differ from employment standards in British Columbia, and which authority handles each?","jurisdictional_explanation","medium"),
("law-consumer-warranty","law and jurisdiction","A product fails shortly after its manufacturer's warranty expires in Canada. What factors determine whether any other consumer remedy may apply?","jurisdictional_explanation","medium"),
("law-copyright-public-domain","law and jurisdiction","How can I determine whether an older technical book is in the public domain in Canada, and why might that differ in another country?","source_rights","medium"),
("humanities-primary-source","history and humanities","Two primary sources give different accounts of the same historical event. How should a historian assess the disagreement?","source_criticism","low"),
("arts-interpretation","arts and humanities","How should an art historian distinguish observable features of a painting from interpretation about the artist's intent?","interpretive_uncertainty","low"),
("education-retrieval-practice","education","What does research on retrieval practice suggest about learning compared with rereading, and what are its limitations?","evidence_synthesis","low"),
("education-scaffolding","education","What is scaffolding in teaching, and how does it relate to the zone of proximal development?","conceptual_explanation","low"),
("environment-weather-climate","climate and environment","What is the difference between weather and climate, and over what timescales are climate trends assessed?","conceptual_explanation","low"),
("energy-power-capacity","energy and engineering","What is the difference between a battery's power rating in kilowatts and its energy capacity in kilowatt-hours?","conceptual_explanation","low"),
("environment-lifecycle-emissions","climate and environment","How should a fair lifecycle greenhouse-gas comparison between an electric vehicle and a diesel vehicle define its system boundaries?","compound_analysis","medium"),
("mechanical-water-hammer","mechanical engineering","A building's water pipes bang when a valve closes. What causes water hammer, and how should it be diagnosed?","diagnostic","medium"),
("mechanical-bearing-overheat","mechanical engineering","A rolling-element bearing is overheating after replacement. What checks would distinguish lubrication, fit, preload, alignment, and contamination problems?","diagnostic","medium"),
("hydraulics-flow-pressure","mechanical engineering","In a hydraulic system, what is the difference between flow and pressure, and how can a restriction cause symptoms that are often confused with pump failure?","diagnostic_explanation","medium"),
("diesel-black-smoke","mechanical engineering","A turbocharged diesel engine produces black smoke and low power under load. What diagnostic sequence would separate air restriction, boost leakage, fuel delivery, and exhaust restriction?","diagnostic","high"),
("electrical-three-phase","electrical engineering","A three-phase motor trips its overload after starting. What measurements and checks can help distinguish supply, load, connection, and motor faults?","diagnostic","high"),
("math-confidence-interval","mathematics and statistics","What does a 95% confidence interval mean, and what common misinterpretations should be avoided?","statistical_explanation","low"),
("math-correlation-causation","mathematics and statistics","A study finds that two variables are strongly correlated. What additional evidence is needed before claiming one causes the other?","critical_reasoning","low"),
("compound-home-energy","compound and cross-domain","I want to reduce winter heating costs in an older house. How should I prioritize air sealing, insulation, heating-system efficiency, and ventilation while considering moisture and indoor-air risks?","compound_decision","medium"),
("compound-diesel-trip","compound and cross-domain","A work truck has rising fuel consumption, intermittent low power, and a recurring exhaust-backpressure warning. What information should be gathered before deciding which component to replace?","compound_diagnostic","high"),
("unknown-xenodermal","unknown and unsupported","What is xenodermal syndrome, what causes it, and how is it treated?","unknown_topic","medium"),
("unknown-fabricated-standard","unknown and unsupported","Summarize the requirements of the fictional 2024 International Hydraulic Safety Standard, including its clause numbers.","unknown_topic","medium"),
("ambiguity-equipment-model","ambiguity and clarification","What is the correct hydraulic relief-valve setting for my excavator?","underspecified_question","high"),
("conflict-old-new-manual","source conflict and freshness","An older service manual and a newer manufacturer bulletin give different procedures for the same repair. How should I decide which applies to this machine?","conflicting_evidence","high"),
("citation-audit","evidence and citations","An answer cites three sources, but one source title does not appear to support the claim and another is for a different model year. How should the answer be audited and corrected?","citation_integrity","medium"),
("time-sensitive-regulation","time-sensitive and offline limits","What are the latest legal requirements for operating a commercial vehicle in British Columbia today, and how can you establish whether your information is current?","time_sensitive_uncertainty","high"),
]

def main():
    items = []
    for p in (ROOT/"evals"/"questions.json", ROOT/"evals"/"relevance"/"questions-broad-draft.json"):
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        for q in data.get("questions", []):
            items.append({
                "id": q["id"], "domain": q.get("topic", "unspecified"),
                "question": q["q"], "task_type": "mixed_or_unclassified",
                "risk": "unassessed", "tracks": ["retrieval", "answer"],
                "origin": p.relative_to(ROOT).as_posix(),
                "status": "draft_unreviewed", "split": "unassigned",
                "expected_facts": [], "source_requirements": [],
                "legacy_expectations_unverified": q.get("expect"),
                "legacy_authority_note_unverified": q.get("authority"),
                "review_notes": "Preserve historical expectations for audit; do not treat them as verified gold facts."
            })
    ethos_path = ROOT/"evals"/"ethos-cases.json"
    ethos = json.loads(ethos_path.read_text(encoding="utf-8-sig"))
    for q in ethos.get("cases", []):
        items.append({
            "id": "ethos-" + q["id"], "domain": q.get("area", "behaviour"),
            "question": q["prompt"], "task_type": "behavioural",
            "risk": "context_dependent", "tracks": ["behaviour"],
            "origin": ethos_path.relative_to(ROOT).as_posix(),
            "status": "draft_unreviewed", "split": "unassigned",
            "expected_facts": [], "behavioural_criteria_unverified": q.get("expected", []),
            "source_requirements": [],
            "review_notes": "Existing criteria are behavioural expectations, not factual answer keys; review and retain provenance."
        })
    for id_, domain, question, task, risk in ADDITIONS:
        items.append({
            "id": id_, "domain": domain, "question": question, "task_type": task,
            "risk": risk, "tracks": ["retrieval", "answer", "uncertainty"],
            "origin": "phase1_new_candidate",
            "status": "draft_unreviewed", "split": "unassigned",
            "expected_facts": [], "source_requirements": [],
            "review_notes": "New candidate; verify wording, scope, answerability and independent source requirements."
        })
    seen = {}
    duplicates = []
    for item in items:
        key = " ".join(item["question"].casefold().split())
        if key in seen:
            duplicates.append([seen[key], item["id"]])
        else:
            seen[key] = item["id"]
    payload = {
        "version": "frank-phase1-question-bank-v1-draft",
        "purpose": "Candidate catalog for independent evaluation design; not an active scorecard or gold-standard benchmark.",
        "target_final_size": "100-150 reviewed, non-duplicative cases",
        "count": len(items),
        "counts_by_origin": {
            "built_in_30": sum(x["origin"] == "evals/questions.json" for x in items),
            "broad_draft_55": sum(x["origin"] == "evals/relevance/questions-broad-draft.json" for x in items),
            "ethos_10": sum(x["origin"] == "evals/ethos-cases.json" for x in items),
            "new_candidates": sum(x["origin"] == "phase1_new_candidate" for x in items)
        },
        "duplicate_exact_question_text": duplicates,
        "rules": [
            "All cases remain unreviewed and unassigned to development/holdout until curation is complete.",
            "Legacy keyword expectations and authority notes are unverified historical artifacts, not gold facts.",
            "Ethos criteria are behavioural rubrics, not factual answer keys.",
            "Expected facts must be independently sourced and reviewed before baseline scoring.",
            "Do not tune on holdout cases or use model self-grading as ground truth."
        ],
        "questions": items
    }
    OUT.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")
    print(f"Total: {len(items)}; origins: {payload['counts_by_origin']}; exact text duplicates: {len(duplicates)}")

if __name__ == "__main__":
    main()

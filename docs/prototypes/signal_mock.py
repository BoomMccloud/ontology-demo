"""Copy ontology.db to a local database and add mock theses to the copy through the worker.

    uv run python docs/prototypes/signal_mock.py
    uv run python docs/prototypes/signal_data.py --db ontology-signal.db

The source is opened read-only and the copy (ignored by git) is replaced on every run. Every company, theme,
event and view is the stored one. Only the theses, catalysts and evidence links are mock, and each is a real
job, so it passes the same checks as a person's. They are dated 1 Sep 2026, so stored events can match them.
No LLM is called.
"""

import sqlite3
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.services.processing import ProcessingService
from stock_ontology.worker import Worker

ROOT = Path(__file__).resolve().parents[2]
COPY = ROOT / "ontology-signal.db"
ADDED = datetime(2026, 9, 1, 9, 0, tzinfo=UTC)
APPLE, TSMC = "ent_apple_abb7c1", "ent_tsmc_4985c8"
EDGE, PACKAGING = "thm_edge_ai_and_on_device_pr_1b9146", "thm_advanced_semiconductor_p_cf6d55"

# event, by_date, settle_by, polarity, outcome, reason, matched event, (grade, records), evidence on the outcome
THESES = [
    {
        "company": APPLE, "theme": EDGE, "statement": "Apple Intelligence will drive an iPhone upgrade cycle",
        "sentiment": "positive",
        "catalysts": [
            {
                "event": "Apple launches a foldable iPhone", "by_date": "2026-09-30", "settle_by": "2026-11-30",
                "polarity": "support", "outcome": "September-quarter iPhone revenue grows more than 10%",
                "reason": "A new form factor gives owners a reason to upgrade",
                "match": "evt_apple_launches_iphone_18_7f2b91",
                "grade": ("followed", ["evt_apple_reports_q4_fy2026__709806"]),
            },
            {
                "event": "Apple announces a partner model for Siri AI", "by_date": "2026-12-31", "settle_by": "2027-10-31",
                "polarity": "support", "outcome": "iPhone units grow more than 5% in FY27",
                "reason": "A capable assistant needs newer silicon",
                "match": "evt_apple_partners_with_goog_61bd49",
                "evidence": [("vw_wedbush_highlights_edge__4e9a47", "supports")],
            },
            {
                "event": "Apple guides gross margin below 47%", "by_date": "2026-11-15", "settle_by": "2027-04-30",
                "polarity": "detract", "outcome": "Apple raises iPhone prices",
                "reason": "Memory inflation is passed on to buyers",
            },
        ],
        "evidence": [
            ("vw_morgan_stanley_construct_f29463", "supports"),
            ("vw_barclays_bearish_outlier_fde692", "contradicts"),
            ("evt_apple_reports_q4_fy26_fi_d31d13", "contradicts"),
        ],
    },
    {
        "company": APPLE, "theme": EDGE, "statement": "Apple Intelligence will not shorten the replacement cycle",
        "sentiment": "negative",
        "catalysts": [{
            "event": "Apple delays a Siri AI feature", "by_date": "2027-02-28", "settle_by": "2027-07-31",
            "polarity": "support", "outcome": "iPhone units stay at or below +5% in FY27",
            "reason": "Buyers wait for features that aren't there",
        }],
        "evidence": [
            ("vw_barclays_bearish_outlier_fde692", "supports"),
            ("vw_wedbush_highlights_edge__4e9a47", "contradicts"),
        ],
    },
    {
        "company": TSMC, "theme": EDGE, "statement": "On-device AI packaging ramps TSMC WMCM pricing power",
        "sentiment": "positive",
        "catalysts": [{
            "event": "TSMC announces a wafer price increase", "by_date": "2027-01-31", "settle_by": "2027-04-30",
            "polarity": "support", "outcome": "Gross margin reaches 67%",
            "reason": "Scarce capacity lets TSMC raise prices",
        }],
        "evidence": [
            ("evt_tsmc_issues_q4_2026_guid_ea7d8e", "supports"),
            ("evt_u_s_bis_halts_tsmc_advan_433d60", "contradicts"),
        ],
    },
    {
        "company": TSMC, "theme": PACKAGING, "statement": "CoWoS supply stays short through 2027",
        "sentiment": "positive",
        "catalysts": [],
        "evidence": [("vw_trendforce_projects_pers_040aef", "supports")],
        "settle": ("accept", "Mock reason"),
    },
]


def no_llm(_settings):
    raise RuntimeError("signal_mock.py never calls an LLM")


def main():
    for old in (COPY, Path(f"{COPY}-wal"), Path(f"{COPY}-shm")):
        old.unlink(missing_ok=True)
    source = OntologyDB(ROOT / "ontology.db", read_only=True)
    target = sqlite3.connect(COPY)
    source.conn.backup(target)
    target.close()
    source.close()
    with tempfile.TemporaryDirectory() as empty:
        settings = Settings.from_env(db_path=COPY, data_dir=empty)
        service, clock = ProcessingService(settings), {"now": ADDED}
        worker = Worker(settings, llm_factory=no_llm, clock=lambda: clock["now"])

        def run(kind, **params):
            ref = service.submit_claim(kind, params)
            worker.run_once(scan=False)
            status = service.get_status(ref.job_id)
            if status["state"] != "succeeded":
                raise SystemExit(f"{kind} {status['state']}: {status.get('error')}")
            return status["result"]

        for t in THESES:
            clock["now"] = ADDED
            about = {"theme_id": t["theme"], "company_ids": [t["company"]]}
            thesis = run("claim.thesis.add", **about, statement=t["statement"], sentiment=t["sentiment"])["thesis_ids"][0]
            fields = ("event", "by_date", "settle_by", "polarity", "outcome", "reason")
            ids = [run("claim.catalyst.add", thesis_id=thesis, **{k: c[k] for k in fields})["catalyst_id"] for c in t["catalysts"]]
            clock["now"] = datetime.now(UTC)
            for catalyst, c in zip(ids, t["catalysts"], strict=True):
                if "match" in c:
                    run("claim.event.match", catalyst_id=catalyst, event_id=c["match"])
                if "grade" in c:
                    run("claim.prediction.grade", catalyst_id=catalyst, followed=c["grade"][0], node_ids=c["grade"][1])
                for node, polarity in c.get("evidence", []):
                    run("claim.evidence.link", thesis_id=thesis, catalyst_id=catalyst, node_id=node, polarity=polarity)
            for node, polarity in t["evidence"]:
                run("claim.evidence.link", thesis_id=thesis, node_id=node, polarity=polarity)
            if "settle" in t:
                run("claim.thesis.settle", thesis_id=thesis, status=t["settle"][0], reason=t["settle"][1])
    print(f"{len(THESES)} mock theses in {COPY.name}")


if __name__ == "__main__":
    main()

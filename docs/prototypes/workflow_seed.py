"""Build a local database holding the demo records, without notes or an LLM.

This script is the only copy of the demo records: the theses, catalysts and their starting state, and the
ontology records behind them. To see them, run it and open the app with `ONTOLOGY_TODAY=2027-02-01`.

    uv run python docs/prototypes/workflow_seed.py

It writes `ontology-workflow.db` (ignored by git), replaced on every run, for checking the claim workflow
against the ontology apart from extraction:

- The ontology records (companies, people, themes, events, views and their edges) are written straight
  through `OntologyDB` with the shipped registry, so each one passes the same registry and facet checks
  as an extracted one. They are mock, made up for the demo. The rules they follow are in
  `docs/architecture/ontology.md` and `docs/architecture/claims.md`.
- The theses, catalysts, matches, grades and evidence links are real worker jobs, as a PM's are.
  Catalysts are added on 1 Nov 2026; everything after happens on the demo date, 1 Feb 2027.
"""

from __future__ import annotations

import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.models import Edge, Node
from stock_ontology.registry import load_registry
from stock_ontology.services.processing import ProcessingService
from stock_ontology.worker import Worker

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "ontology-workflow.db"
REGISTRY = ROOT / "ontology_registry.json"
ADDED = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
DEMO = datetime(2027, 2, 1, 9, 0, tzinfo=UTC)
DOC = "mock/workflow_seed"

# id: (name, facets)
COMPANIES = {
    "ent_apple": ("Apple", {"sector": "Technology", "ticker": "AAPL"}),
    "ent_samsung": ("Samsung", {"sector": "Technology", "ticker": "005930.KS"}),
    "ent_tsmc": ("TSMC", {"sector": "Semiconductors", "ticker": "TSM"}),
    "ent_groq": ("Groq", {"sector": "Semiconductors"}),
    "ent_cerebras": ("Cerebras", {"sector": "Semiconductors"}),
}
INSTITUTIONS = {"inst_cirp": "CIRP", "inst_techinsights": "TechInsights", "inst_morgan_stanley": "Morgan Stanley"}
PEOPLE = {
    "per_erik_woodring": ("Erik Woodring", {"role": "Analyst", "organization": "Morgan Stanley", "accuracy": "high"}),
    "per_unrated_contact": ("Unrated contact", {"role": "Contact", "organization": "Unknown"}),
}
THEMES = {"thm_edge_ai": ("Edge AI", "accelerating"), "thm_sram_latency": ("SRAM Latency", "emerging")}

# id: (event_type, day, name, about, sentiment)
EVENTS = {
    "ev_siri_gate": ("news", "2026-11-20", "Apple limits new Siri AI features to iPhone 18 / A20 Pro", ["ent_apple", "thm_edge_ai"], "positive"),
    "ev_carrier_promo": ("news", "2026-12-12", "US carriers launch holiday family-plan iPhone offers", ["ent_apple", "thm_edge_ai"], "positive"),
    "ev_eu_delay": ("news", "2026-11-28", "Apple confirms Siri AI delay in the EU and China", ["ent_apple", "thm_edge_ai"], "negative"),
    "ev_retail_check": ("meeting", "2026-12-15", "Verizon and Best Buy retail check on iPhone upgrades", ["ent_apple", "thm_edge_ai"], "positive"),
    "ev_q1_earnings": ("earnings", "2027-01-28", "Apple Q1 FY27 earnings: iPhone units +11%, fleet age 37 months", ["ent_apple", "thm_edge_ai"], "positive"),
    "ev_ios203_default": ("news", "2027-01-25", "iOS 20.3 lets users pick a third-party default assistant", ["ent_apple", "thm_edge_ai"], "mixed"),
    "ev_cirp_survey": ("news", "2027-01-25", "CIRP survey: 68% use a standalone AI app daily", ["ent_apple", "thm_edge_ai"], "negative"),
    "ev_battery_test": ("news", "2027-01-29", "TechInsights lab test: A20 Pro AI battery drain 4%", ["ent_apple", "thm_edge_ai"], "positive"),
    "ev_groq_benchmark": ("news", "2027-01-09", "Groq publishes an LPU latency benchmark", ["ent_groq", "thm_sram_latency"], "positive"),
    "ev_groq_channel": ("meeting", "2027-01-22", "Packaging supplier call: Groq gross margin about 52%", ["ent_groq", "thm_sram_latency"], "negative"),
    "ev_groq_q4_earnings": ("earnings", "2027-02-01", "Groq Q4 FY26: 54% gross margin guide, 65% target withdrawn", ["ent_groq", "thm_sram_latency"], "negative"),
    "ev_tsmc_ramp": ("meeting", "2026-11-20", "TSMC supplier call on WMCM packaging ramp", ["ent_tsmc", "thm_edge_ai"], "positive"),
    "ev_cerebras_pilot": ("news", "2026-11-18", "Cerebras signs a customer inference pilot", ["ent_cerebras", "thm_sram_latency"], "positive"),
}
# id: (view_type, as_of, name, about, sentiment)
VIEWS = {
    "vw_build_rumor": ("rumor", "2027-01-30", "Forwarded message: 10% iPhone 18 build cut", ["ent_apple", "thm_edge_ai"], "negative"),
    "vw_ms_note": ("analyst_report", "2027-01-31", "Morgan Stanley supply-chain note: builds on plan", ["ent_apple"], "positive"),
    "vw_groq_initiation": ("analyst_report", "2027-01-10", "Broker initiates Groq at buy", ["ent_groq"], "positive"),
    "vw_groq_pm_margin": ("pm_view", "2027-02-01", "PM: Groq margin story is broken", ["ent_groq"], "negative"),
    "vw_groq_pm_demand": ("pm_view", "2027-02-01", "PM: Groq demand still real", ["ent_groq"], "positive"),
}
# (from, relation, to, extra facets)
EDGES = [
    ("ev_cirp_survey", "AUTHORED_BY", "inst_cirp", {}),
    ("ev_cirp_survey", "CONTRADICTS", "thm_edge_ai", {}),
    ("ev_battery_test", "AUTHORED_BY", "inst_techinsights", {}),
    ("ev_q1_earnings", "CONTRADICTS", "vw_build_rumor", {}),
    ("vw_build_rumor", "AUTHORED_BY", "per_unrated_contact", {}),
    ("vw_ms_note", "AUTHORED_BY", "per_erik_woodring", {}),
    ("vw_ms_note", "CONTRADICTS", "vw_build_rumor", {}),
    ("per_erik_woodring", "WORKS_AT", "inst_morgan_stanley", {"role": "Analyst"}),
    ("ent_apple", "EXPOSED_TO", "thm_edge_ai", {"sentiment": "positive"}),
    ("ent_samsung", "EXPOSED_TO", "thm_edge_ai", {"sentiment": "positive"}),
    ("ent_tsmc", "EXPOSED_TO", "thm_edge_ai", {"sentiment": "positive"}),
    ("ent_groq", "EXPOSED_TO", "thm_sram_latency", {"sentiment": "positive"}),
    ("ent_cerebras", "EXPOSED_TO", "thm_sram_latency", {"sentiment": "positive"}),
]

# The demo theses and catalysts. `start`: the state at the start, set by real jobs on the demo date.
THESES: list[dict[str, Any]] = [
    {
        "key": "Apple Bull", "company": "ent_apple", "theme": "thm_edge_ai", "sentiment": "positive",
        "statement": "Apple Intelligence will drive an iPhone upgrade cycle",
        "catalysts": [
            {"key": "cat_gate", "polarity": "support", "event": "Apple limits new Siri AI features to iPhone 18 / A20 Pro",
             "by_date": "2026-11-30", "outcome": "Replacement cycle shortens below 40 months", "settle_by": "2027-01-31",
             "reason": "Feature gating forces the installed base onto new silicon",
             "match": "ev_siri_gate", "grade": ("followed", ["ev_q1_earnings"])},
            {"key": "cat_holiday", "polarity": "support", "event": "US carriers launch holiday family-plan iPhone offers",
             "by_date": "2026-12-31", "outcome": "iPhone units beat +5% baseline", "settle_by": "2027-01-31",
             "reason": "Subsidized multi-line promos pull upgrades into Q1",
             "match": "ev_carrier_promo", "evidence": [("ev_retail_check", "supports"), ("ev_q1_earnings", "supports")]},
            {"key": "cat_delay", "polarity": "detract", "event": "Apple confirms a Siri AI delay in the EU or China",
             "by_date": "2026-12-31", "outcome": "International unit demand slips", "settle_by": "2027-03-31",
             "reason": "Regional unavailability removes a key upgrade reason", "match": "ev_eu_delay"},
            {"key": "cat_battery", "polarity": "detract", "event": "Apple issues a fix, throttle, or advisory on AI battery drain",
             "by_date": "2027-01-31", "outcome": "Buyers delay upgrades or turn AI off", "settle_by": "2027-04-30",
             "reason": "Thermal and battery issues kill daily utility"},
            {"key": "cat_bull_ios", "polarity": "detract", "event": "Apple enables third-party default AI assistant in iOS",
             "by_date": "2027-02-28", "outcome": "iPhone units stay at or below +5%", "settle_by": "2027-07-31",
             "reason": "Standalone assistants work as well on older iPhones"},
        ],
        "evidence": [("ev_battery_test", "supports"), ("ev_cirp_survey", "contradicts"), ("vw_build_rumor", "contradicts")],
    },
    {
        "key": "Apple Bear", "company": "ent_apple", "theme": "thm_edge_ai", "sentiment": "negative",
        "statement": "Apple Intelligence will not shorten the replacement cycle",
        "catalysts": [
            {"key": "cat_bear_ios", "polarity": "support", "event": "Apple enables third-party default AI assistant in iOS",
             "by_date": "2027-02-28", "outcome": "Standalone AI apps substitute for OS upgrades", "settle_by": "2027-07-31",
             "reason": "Equal third-party access removes OS lock-in"},
        ],
        "evidence": [("ev_cirp_survey", "supports")],
    },
    {
        "key": "Samsung", "company": "ent_samsung", "theme": "thm_edge_ai", "sentiment": "positive",
        "statement": "Galaxy AI subscription monetization offsets smartphone plateau",
        "catalysts": [
            {"key": "cat_samsung", "polarity": "detract", "event": "Samsung announces a paid tier for Galaxy AI",
             "by_date": "2027-03-31", "outcome": "Upgrade demand softens across mid and high tiers", "settle_by": "2027-09-30",
             "reason": "Paywalling core AI features lowers consumer pull"},
        ],
        "evidence": [],
    },
    {
        "key": "TSMC", "company": "ent_tsmc", "theme": "thm_edge_ai", "sentiment": "positive",
        "statement": "On-device AI packaging ramps TSMC WMCM pricing power",
        "catalysts": [
            {"key": "cat_tsmc", "polarity": "support", "event": "Second mobile customer books WMCM packaging at TSMC",
             "by_date": "2027-06-30", "outcome": "Advanced mobile packaging ASP rises", "settle_by": "2027-12-31",
             "reason": "Multi-customer demand tightens WMCM capacity"},
        ],
        "evidence": [],
    },
    {
        "key": "Groq", "company": "ent_groq", "theme": "thm_sram_latency", "sentiment": "positive",
        "statement": "LPU inference margins justify fab expansion",
        "catalysts": [
            {"key": "cat_groq_gm", "polarity": "detract", "event": "Groq guides gross margin below 60%",
             "by_date": "2027-02-15", "outcome": "Long-term margin target is withdrawn", "settle_by": "2027-05-31",
             "reason": "Packaging and HBM inflation breaks unit economics"},
        ],
        "evidence": [("ev_groq_channel", "contradicts")],
    },
]
CATALYST_FIELDS = ("event", "by_date", "polarity", "outcome", "settle_by", "reason")


def no_llm(_settings: Settings) -> Any:
    raise RuntimeError("workflow_seed.py never calls an LLM")


def write_ontology(path: Path) -> int:
    """Write the ontology records straight through `OntologyDB` with the shipped registry."""
    db = OntologyDB(path, registry=load_registry(REGISTRY))
    at = ADDED

    def node(node_id: str, node_type: str, name: str, facets: dict[str, Any]) -> None:
        db.upsert_node(Node(id=node_id, node_type=node_type, name=name, summary=f"Mock record: {name}.",
                            facets=facets, source_doc_id=DOC, created_at=at, updated_at=at))

    edges = list(EDGES)
    for node_id, (name, facets) in COMPANIES.items():
        node(node_id, "entity", name, {"entity_type": "company", **facets})
    for node_id, name in INSTITUTIONS.items():
        node(node_id, "entity", name, {"entity_type": "institution"})
    for node_id, (name, facets) in PEOPLE.items():
        node(node_id, "entity", name, {"entity_type": "person", **facets})
    for node_id, (name, stage) in THEMES.items():
        node(node_id, "theme", name, {"stage": stage})
    for node_id, (event_type, day, name, about, sentiment) in EVENTS.items():
        node(node_id, "event", name, {"event_type": event_type, "status": "occurred", "event_date": day, "sentiment": sentiment})
        edges += [(node_id, "RELATES_TO", target, {}) for target in about]
    for node_id, (view_type, day, name, about, sentiment) in VIEWS.items():
        node(node_id, "view", name, {"view_type": view_type, "as_of": day, "sentiment": sentiment})
        edges += [(node_id, "RELATES_TO", target, {}) for target in about]
    for n, (source, relation, target, facets) in enumerate(edges):
        db.upsert_edge(Edge(id=f"edge_seed_{n:03d}", from_id=source, to_id=target, relation=relation,
                            facets={"basis": "extracted", **facets}, source_doc_id=DOC, created_at=at))
    db.close()
    return len(edges)


def write_claims(path: Path) -> dict[str, str]:
    """Add the theses and catalysts, and set their starting state, through real worker jobs."""
    ids: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as empty:
        settings = Settings.from_env(db_path=path, data_dir=empty)
        service, clock = ProcessingService(settings), {"now": ADDED}
        worker = Worker(settings, llm_factory=no_llm, clock=lambda: clock["now"])

        def run(kind: str, **params: Any) -> dict[str, Any]:
            ref = service.submit_claim(kind, params)
            worker.run_once(scan=False)
            status = service.get_status(ref.job_id)
            if status["state"] != "succeeded":
                raise SystemExit(f"{kind} {params}: {status['state']}: {status.get('error')}")
            return status["result"]

        for t in THESES:
            clock["now"] = ADDED
            about = {"theme_id": t["theme"], "company_ids": [t["company"]]}
            ids[t["key"]] = run("claim.thesis.add", **about, statement=t["statement"], sentiment=t["sentiment"])["thesis_ids"][0]
            for c in t["catalysts"]:
                ids[c["key"]] = run("claim.catalyst.add", thesis_id=ids[t["key"]], **{k: c[k] for k in CATALYST_FIELDS})["catalyst_id"]
        clock["now"] = DEMO
        for t in THESES:
            for c in t["catalysts"]:
                if "match" in c:
                    run("claim.event.match", catalyst_id=ids[c["key"]], event_id=c["match"])
                if "grade" in c:
                    run("claim.prediction.grade", catalyst_id=ids[c["key"]], followed=c["grade"][0], node_ids=c["grade"][1])
                for node_id, polarity in c.get("evidence", []):
                    run("claim.evidence.link", thesis_id=ids[t["key"]], catalyst_id=ids[c["key"]], node_id=node_id, polarity=polarity)
            for node_id, polarity in t["evidence"]:
                run("claim.evidence.link", thesis_id=ids[t["key"]], catalyst_id=None, node_id=node_id, polarity=polarity)
    return ids


def seed(path: Path) -> tuple[int, dict[str, str]]:
    """Replace `path` with the seeded database. Returns the edge count and the claim IDs by demo key."""
    for old in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
        old.unlink(missing_ok=True)
    return write_ontology(path), write_claims(path)


def main() -> None:
    edges, ids = seed(DB)
    nodes = len(COMPANIES) + len(INSTITUTIONS) + len(PEOPLE) + len(THEMES) + len(EVENTS) + len(VIEWS)
    theses = sum(1 for t in THESES)
    catalysts = sum(len(t["catalysts"]) for t in THESES)
    print(f"{DB.name}: {nodes} nodes, {edges} edges, {theses} theses, {catalysts} catalysts")
    for key, value in ids.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()

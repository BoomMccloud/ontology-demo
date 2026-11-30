"""Copy ontology.db to a local mock database and add mock theses to the copy through the worker.

    uv run python docs/prototypes/mock_theses.py --theme <theme id> [--count 50]
    uv run python docs/prototypes/theme_data.py --db ontology-mock.db --out docs/prototypes/theme-data-mock.js

The source is opened read-only. The copy (ignored by git) is replaced on every run. Theses and
catalysts are real jobs, so they pass the same checks as a person's. No LLM is called.
"""

import argparse
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.services.processing import ProcessingService
from stock_ontology.worker import Worker

ROOT = Path(__file__).resolve().parents[2]
COPY = ROOT / "ontology-mock.db"


def no_llm(_settings):
    raise RuntimeError("mock_theses.py never calls an LLM")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", required=True)
    parser.add_argument("--count", type=int, default=50)
    args = parser.parse_args()
    for old in (COPY, Path(f"{COPY}-wal"), Path(f"{COPY}-shm")):
        old.unlink(missing_ok=True)
    source = OntologyDB(ROOT / "ontology.db", read_only=True)
    target = sqlite3.connect(COPY)
    source.conn.backup(target)
    target.close()
    companies = sorted(
        row["company"]["id"] for row in source.find_theme_companies(args.theme)["companies"]
        if any(x["via"] == "direct" and x["relation"] == "EXPOSED_TO" for x in row["links"])
    )
    source.close()
    # Two exposed companies get no thesis, and the last of the rest gets only settled ones.
    companies = companies[:-2] or companies
    with tempfile.TemporaryDirectory() as empty:
        settings = Settings.from_env(db_path=COPY, data_dir=empty)
        service, worker = ProcessingService(settings), Worker(settings, llm_factory=no_llm)

        def run(kind, params):
            ref = service.submit_claim(kind, params)
            worker.run_once(scan=False)
            status = service.get_status(ref.job_id)
            if status["state"] != "succeeded":
                raise SystemExit(f"{kind} {status['state']}: {status.get('error')}")
            return status["result"]

        for i in range(args.count):
            at = i % len(companies)
            kind = (i // len(companies)) % 4
            status = ["in", "out"][kind % 2] if at == len(companies) - 1 else ["candidate", "candidate", "in", "out"][kind]
            thesis = run("claim.thesis.add", {
                "theme_id": args.theme, "company_ids": [companies[at]], "statement": f"Mock thesis {i + 1}",
                "status": "in" if status == "in" else "candidate", "reason": "Mock reason" if status == "in" else "",
            })["thesis_ids"][0]
            run("claim.catalyst.add", {
                "thesis_id": thesis, "event": f"Mock event {i + 1}", "polarity": ["support", "detract"][i % 2],
                "by_date": (date.today() + timedelta(days=i * 4 - 3)).isoformat(), "outcome": "Mock outcome", "reason": "Mock reason",
            })
            if status == "out":
                run("claim.thesis.edit", {"thesis_id": thesis, "status": "out", "reason": "Mock reason"})
    print(f"{args.count} mock theses in {COPY.name}")


if __name__ == "__main__":
    main()

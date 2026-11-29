"""Write theme-data.js for theme-page.html from the ontology database. Reads only.

    uv run python docs/prototypes/theme_data.py [--db ontology.db] [--out docs/prototypes/theme-data.js]

Every value is a stored row or computed from one. Nothing is written in advance.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from stock_ontology.db import OntologyDB
from stock_ontology.vocab import is_synthesized_edge

STATUS = {"candidate": "Open", "in": "Accept", "out": "Reject"}


def company_of(node):
    facets = node["facets"]
    return {"id": node["id"], "name": node["name"], "ticker": facets.get("ticker") or ""}


def record_of(node, created):
    facets = node["facets"]
    source = facets.get("source")
    return {
        "id": node["id"],
        "kind": node["node_type"],
        "type": facets.get("event_type") or facets.get("view_type") or "",
        "status": facets.get("status") or "" if node["node_type"] == "event" else "",
        "name": node["name"],
        "summary": node["summary"],
        "date": facets.get("event_date") or facets.get("as_of") or "",
        "added": created,
        "source": source.get("file_path", "") if isinstance(source, dict) else "",
        "companies": [],
    }


def theme_of(db, node, created):
    data = db.find_theme_companies(node.id)
    records = {}
    for item in db.get_incident_edges(node.id):
        other = item["neighbor"]
        # A synthesized edge is consensus inference, not a record about the theme.
        if is_synthesized_edge(item.get("facets")) or other["node_type"] not in ("event", "view"):
            continue
        if other["facets"].get("view_type") != "consensus":
            records.setdefault(other["id"], record_of(other, created.get(other["id"], "")))
    companies = {}
    for row in data["companies"]:
        company = company_of(row["company"])
        exposure = next((x for x in row["links"] if x["via"] == "direct" and x["relation"] == "EXPOSED_TO"), None)
        company["exposed"] = exposure is not None
        company["exposure"] = (exposure or {}).get("exposure_sentiment") or ""
        companies[company["id"]] = company
        # A company named as a record's author is not what the record is about.
        for link in row["links"]:
            record = records.get(link.get("via_node_id"))
            if record and link["entity_relation"] == "ABOUT" and company["id"] not in record["companies"]:
                record["companies"].append(company["id"])
    theses = []
    for row in db.claims.list_theses(node.id):
        if row["company_id"] not in companies:
            found = db.get_node(row["company_id"])
            companies[row["company_id"]] = {
                "id": row["company_id"], "name": found.name if found else row["company_id"],
                "ticker": (found.facets.get("ticker") or "") if found else "", "exposed": False, "exposure": "",
            }
        theses.append({
            "id": row["id"], "company": row["company_id"], "statement": row["statement"],
            "status": STATUS.get(row["status"], row["status"]), "reason": row["reason"], "updated": row["updated_at"],
            "catalysts": [
                {k: c[k] for k in ("event", "by_date", "polarity", "outcome", "reason", "occurred", "followed")}
                for c in row["catalysts"]
            ],
        })
    return {
        "id": node.id, "name": node.name, "summary": node.summary, "stage": node.facets.get("stage") or "",
        "theses": theses, "companies": companies, "records": list(records.values()),
    }


def main():
    here = Path(__file__).resolve()
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(here.parents[2] / "ontology.db"))
    parser.add_argument("--out", default=str(here.parent / "theme-data.js"))
    args = parser.parse_args()
    db = OntologyDB(args.db, read_only=True)
    try:
        created = {r["id"]: r["created_at"] for r in db.conn.execute("SELECT id, created_at FROM nodes")}
        themes = [theme_of(db, n, created) for n in db.list_nodes(node_type="theme", limit=500)]
    finally:
        db.close()
    themes.sort(key=lambda t: t["name"].casefold())
    data = {"read": datetime.now(timezone.utc).isoformat(timespec="minutes"), "db": Path(args.db).name, "themes": themes}
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    Path(args.out).write_text(f"window.THEME_DATA = {text};\n", encoding="utf-8")
    for t in themes:
        print(f"{t['name']}: {len(t['theses'])} theses, {len(t['records'])} records, {len(t['companies'])} companies")


if __name__ == "__main__":
    main()

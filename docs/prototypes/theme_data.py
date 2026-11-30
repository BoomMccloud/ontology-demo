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
DETAIL_KEYS = ("rationale", "product_type", "product", "order", "area")


def company_of(node, consensus_by_company):
    facets = node["facets"]
    return {
        "id": node["id"],
        "name": node["name"],
        "ticker": facets.get("ticker") or "",
        "sector": facets.get("sector") or "",
        "consensus": consensus_by_company.get(node["id"]),
    }


def record_of(node, created, authors_by_node, corrob_by_node):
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
        "stance": facets.get("stance") or "" if node["node_type"] == "view" else "",
        "sentiment": facets.get("sentiment") or "",
        "conviction": facets.get("conviction") or "" if node["node_type"] == "view" else "",
        "companies": [],
        "theme_relations": [],
        "theme_rationale": "",
        "authors": authors_by_node.get(node["id"], []),
        "corroboration": corrob_by_node.get(node["id"], []) if node["node_type"] == "view" else [],
    }


def load_active_consensus(db):
    """Return {company_id: consensus_dict} for active company consensus views (no pillars)."""
    rows = db.conn.execute(
        """
        SELECT e.to_id AS company_id, n.id, n.summary, n.facets_json
        FROM edges e
        JOIN nodes n ON n.id = e.from_id
        WHERE e.relation = 'ABOUT'
          AND n.node_type = 'view'
          AND json_extract(n.facets_json, '$.view_type') = 'consensus'
          AND json_extract(n.facets_json, '$.status') = 'active'
        ORDER BY n.updated_at DESC, n.id
        """
    ).fetchall()
    out = {}
    for row in rows:
        cid = row["company_id"]
        if cid in out:
            continue
        facets = json.loads(row["facets_json"] or "{}")
        out[cid] = {
            "id": row["id"],
            "stance": facets.get("stance") or "",
            "support_strength": facets.get("support_strength") or "",
            "conviction": facets.get("conviction") or "",
            "summary": row["summary"] or "",
        }
    return out


def load_authors(db):
    """Return {node_id: [author_dict, ...]} from extracted AUTHORED_BY edges."""
    rows = db.conn.execute(
        """
        SELECT e.from_id, n.id, n.name, n.facets_json, e.facets_json AS edge_facets_json
        FROM edges e
        JOIN nodes n ON n.id = e.to_id
        WHERE e.relation = 'AUTHORED_BY'
          AND n.node_type = 'entity'
        ORDER BY n.name, n.id
        """
    ).fetchall()
    out = {}
    for row in rows:
        edge_facets = json.loads(row["edge_facets_json"] or "{}")
        if is_synthesized_edge(edge_facets):
            continue
        facets = json.loads(row["facets_json"] or "{}")
        etype = facets.get("entity_type") or ""
        if etype not in ("person", "institution"):
            continue
        entry = {
            "id": row["id"],
            "name": row["name"],
            "type": etype,
            "role": facets.get("role") or "",
            "organization": facets.get("organization") or "",
            "accuracy": facets.get("accuracy") or "" if etype == "person" else "",
        }
        items = out.setdefault(row["from_id"], [])
        if not any(x["id"] == entry["id"] for x in items):
            items.append(entry)
    return out


def load_corroboration(db):
    """Return {view_id: [corroboration_dict, ...]} for incoming extracted SUPPORTS/CONTRADICTS edges."""
    rows = db.conn.execute(
        """
        SELECT e.id, e.to_id, e.relation, e.from_id, e.facets_json, n_from.name AS from_name
        FROM edges e
        JOIN nodes n_to ON n_to.id = e.to_id
        JOIN nodes n_from ON n_from.id = e.from_id
        WHERE e.relation IN ('SUPPORTS', 'CONTRADICTS')
          AND n_to.node_type = 'view'
        ORDER BY e.relation, n_from.name, e.id
        """
    ).fetchall()
    out = {}
    for row in rows:
        edge_facets = json.loads(row["facets_json"] or "{}")
        if is_synthesized_edge(edge_facets):
            continue
        out.setdefault(row["to_id"], []).append({
            "id": row["id"],
            "relation": row["relation"],
            "from_id": row["from_id"],
            "from_name": row["from_name"],
        })
    return out


def load_company_links(db, company_ids):
    """Return deduplicated extracted BUY/COMPETE/OWNS edges between companies in the theme."""
    if len(company_ids) < 2:
        return []
    ids = sorted(company_ids)
    placeholders = ", ".join("?" for _ in ids)
    rows = db.conn.execute(
        f"""
        SELECT id, from_id, to_id, relation, facets_json
        FROM edges
        WHERE relation IN ('BUY', 'COMPETE', 'OWNS')
          AND from_id IN ({placeholders})
          AND to_id IN ({placeholders})
          AND from_id != to_id
        ORDER BY relation, from_id, to_id, id
        """,
        tuple(ids) + tuple(ids),
    ).fetchall()
    grouped = {}
    for row in rows:
        facets = json.loads(row["facets_json"] or "{}")
        if is_synthesized_edge(facets):
            continue
        rel = row["relation"]
        a, b = row["from_id"], row["to_id"]
        key = (min(a, b), max(a, b), rel) if rel == "COMPETE" else (a, b, rel)
        entry = grouped.get(key)
        if entry is None:
            entry = {
                "id": row["id"],
                "from": key[0] if rel == "COMPETE" else a,
                "to": key[1] if rel == "COMPETE" else b,
                "relation": rel,
                "details": [],
            }
            grouped[key] = entry
        for k in DETAIL_KEYS:
            val = facets.get(k)
            if isinstance(val, str):
                text = val.strip()
                if text and text not in entry["details"]:
                    entry["details"].append(text)
    return list(grouped.values())


def load_all_companies(db, consensus_by_company):
    """Return sorted list of all entity:company nodes with their extracted theme exposures."""
    exp_rows = db.conn.execute(
        """
        SELECT e.from_id AS company_id, e.to_id AS theme_id, e.facets_json AS edge_facets_json,
               t.name AS theme_name, t.facets_json AS theme_facets_json
        FROM edges e
        JOIN nodes t ON t.id = e.to_id
        WHERE e.relation = 'EXPOSED_TO'
          AND t.node_type = 'theme'
        ORDER BY t.name, e.id
        """
    ).fetchall()
    themes_by_co = {}
    for row in exp_rows:
        edge_facets = json.loads(row["edge_facets_json"] or "{}")
        if is_synthesized_edge(edge_facets):
            continue
        theme_facets = json.loads(row["theme_facets_json"] or "{}")
        items = themes_by_co.setdefault(row["company_id"], [])
        if not any(x["id"] == row["theme_id"] for x in items):
            items.append({
                "id": row["theme_id"],
                "name": row["theme_name"],
                "stage": theme_facets.get("stage") or "",
                "exposure": edge_facets.get("sentiment") or "",
            })

    co_rows = db.conn.execute(
        """
        SELECT id, name, facets_json
        FROM nodes
        WHERE node_type = 'entity'
          AND json_extract(facets_json, '$.entity_type') = 'company'
        ORDER BY name COLLATE NOCASE, id
        """
    ).fetchall()
    out = []
    for row in co_rows:
        facets = json.loads(row["facets_json"] or "{}")
        out.append({
            "id": row["id"],
            "name": row["name"],
            "ticker": facets.get("ticker") or "",
            "sector": facets.get("sector") or "",
            "consensus": consensus_by_company.get(row["id"]),
            "themes": themes_by_co.get(row["id"], []),
        })
    return out


def load_adjacent_candidates(db, company_ids, all_companies_by_id):
    """Return 1-hop BUY/COMPETE/OWNS company neighbors outside this theme."""
    if not company_ids:
        return []
    ids = sorted(company_ids)
    placeholders = ", ".join("?" for _ in ids)
    rows = db.conn.execute(
        f"""
        SELECT e.id, e.from_id, e.to_id, e.relation, e.facets_json
        FROM edges e
        WHERE e.relation IN ('BUY', 'COMPETE', 'OWNS')
          AND (
            (e.from_id IN ({placeholders}) AND e.to_id NOT IN ({placeholders}))
            OR
            (e.to_id IN ({placeholders}) AND e.from_id NOT IN ({placeholders}))
          )
        ORDER BY e.relation, e.id
        """,
        tuple(ids) * 4,
    ).fetchall()
    grouped = {}
    for row in rows:
        facets = json.loads(row["facets_json"] or "{}")
        if is_synthesized_edge(facets):
            continue
        from_in = row["from_id"] in company_ids
        cand_id = row["to_id"] if from_in else row["from_id"]
        anchor_id = row["from_id"] if from_in else row["to_id"]
        if cand_id not in all_companies_by_id:
            continue
        direction = "anchor_to_cand" if from_in else "cand_to_anchor"
        detail = ""
        for k in DETAIL_KEYS:
            val = facets.get(k)
            if isinstance(val, str) and val.strip():
                detail = val.strip()
                break
        entry = grouped.setdefault(cand_id, {"id": cand_id, "via": [], "_seen": set()})
        key = (anchor_id, row["relation"], direction)
        if key not in entry["_seen"]:
            entry["_seen"].add(key)
            entry["via"].append({
                "id": row["id"],
                "anchor": anchor_id,
                "relation": row["relation"],
                "direction": direction,
                "detail": detail,
            })
    out = []
    for entry in grouped.values():
        entry.pop("_seen", None)
        out.append(entry)
    out.sort(key=lambda x: (-len(x["via"]), all_companies_by_id[x["id"]]["name"].casefold()))
    return out


def theme_of(db, node, created, consensus_by_company, authors_by_node, corrob_by_node, node_meta, all_companies_by_id):
    data = db.find_theme_companies(node.id)
    records = {}
    for item in db.get_incident_edges(node.id):
        other = item["neighbor"]
        edge_facets = item.get("facets") or {}
        # A synthesized edge is consensus inference, not a record about the theme.
        if is_synthesized_edge(edge_facets) or other["node_type"] not in ("event", "view"):
            continue
        if other["facets"].get("view_type") != "consensus":
            rec = records.get(other["id"])
            if rec is None:
                rec = record_of(other, created.get(other["id"], ""), authors_by_node, corrob_by_node)
                records[other["id"]] = rec
            rel = item.get("relation") or ""
            if rel and rel not in rec["theme_relations"]:
                rec["theme_relations"].append(rel)
            if rel in ("SUPPORTS", "CONTRADICTS") and not rec["theme_rationale"]:
                rat = edge_facets.get("rationale")
                if isinstance(rat, str) and rat.strip():
                    rec["theme_rationale"] = rat.strip()
    for rec in records.values():
        rec["theme_relations"].sort()

    companies = {}
    for row in data["companies"]:
        company = company_of(row["company"], consensus_by_company)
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
                "id": row["company_id"],
                "name": found.name if found else row["company_id"],
                "ticker": (found.facets.get("ticker") or "") if found else "",
                "sector": (found.facets.get("sector") or "") if found else "",
                "consensus": consensus_by_company.get(row["company_id"]),
                "exposed": False,
                "exposure": "",
            }
        cats = []
        for c in row["catalysts"]:
            ev_id = c.get("event_id") or ""
            ev_info = node_meta.get(ev_id) if ev_id else None
            cat_dict = {
                "id": c["id"],
                "event": c["event"],
                "by_date": c["by_date"],
                "settle_by": c.get("settle_by") or "",
                "polarity": c["polarity"],
                "outcome": c["outcome"],
                "reason": c["reason"],
                "occurred": c["occurred"],
                "followed": c["followed"],
                "event_id": ev_id,
            }
            if ev_info:
                cat_dict["event_name"] = ev_info["name"]
                cat_dict["event_date"] = ev_info["date"]
            cats.append(cat_dict)
        theses.append({
            "id": row["id"], "company": row["company_id"], "statement": row["statement"],
            "status": STATUS.get(row["status"], row["status"]), "reason": row["reason"], "updated": row["updated_at"],
            "catalysts": cats,
        })
    return {
        "id": node.id, "name": node.name, "summary": node.summary, "stage": node.facets.get("stage") or "",
        "theses": theses, "companies": companies,
        "links": load_company_links(db, companies.keys()),
        "adjacent_candidates": load_adjacent_candidates(db, set(companies.keys()), all_companies_by_id),
        "records": list(records.values()),
    }


def main():
    here = Path(__file__).resolve()
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(here.parents[2] / "ontology.db"))
    parser.add_argument("--out", default=str(here.parent / "theme-data.js"))
    args = parser.parse_args()
    db = OntologyDB(args.db, read_only=True)
    try:
        created = {}
        node_meta = {}
        for r in db.conn.execute("SELECT id, name, facets_json, created_at FROM nodes"):
            created[r["id"]] = r["created_at"]
            facets = json.loads(r["facets_json"] or "{}")
            node_meta[r["id"]] = {
                "name": r["name"],
                "date": facets.get("event_date") or facets.get("as_of") or "",
            }
        consensus_by_company = load_active_consensus(db)
        authors_by_node = load_authors(db)
        corrob_by_node = load_corroboration(db)
        all_companies = load_all_companies(db, consensus_by_company)
        all_companies_by_id = {c["id"]: c for c in all_companies}
        themes = [
            theme_of(db, n, created, consensus_by_company, authors_by_node, corrob_by_node, node_meta, all_companies_by_id)
            for n in db.list_nodes(node_type="theme", limit=500)
        ]
    finally:
        db.close()
    themes.sort(key=lambda t: t["name"].casefold())
    data = {
        "read": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "db": Path(args.db).name,
        "all_companies": all_companies,
        "themes": themes,
    }
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    Path(args.out).write_text(f"window.THEME_DATA = {text};\n", encoding="utf-8")
    for t in themes:
        print(f"{t['name']}: {len(t['theses'])} theses, {len(t['records'])} records, {len(t['companies'])} companies, {len(t['links'])} links, {len(t['adjacent_candidates'])} adj")


if __name__ == "__main__":
    main()

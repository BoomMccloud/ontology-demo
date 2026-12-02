"""Write signal-data.js for ontolog-signal.html from the ontology database. Reads only.

    uv run python docs/prototypes/signal_data.py [--db ontology.db] [--out docs/prototypes/signal-data.js]

Every value is a stored row or computed from one, and keeps its record's id. Empty fields are left out.
"""

import argparse
import json
from datetime import date, datetime
from pathlib import Path

from stock_ontology.db import OntologyDB
from stock_ontology.vocab import is_synthesized_edge

STATUS = {"open": "Undecided", "accept": "Accept", "reject": "Reject"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def day(value):
    """A stored YYYY-MM-DD date as the page writes it, or "" when it isn't a full date."""
    try:
        d = date.fromisoformat((value or "")[:10])
    except ValueError:
        return ""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def load_nodes(db):
    return {
        r["id"]: {"id": r["id"], "type": r["node_type"], "name": r["name"], "summary": r["summary"] or "",
                  "facets": json.loads(r["facets_json"] or "{}"), "created": r["created_at"]}
        for r in db.conn.execute("SELECT id, node_type, name, summary, facets_json, created_at FROM nodes ORDER BY id")
    }


def load_edges(db):
    out = {}
    for r in db.conn.execute("SELECT from_id, to_id, relation, facets_json FROM edges ORDER BY id"):
        facets = json.loads(r["facets_json"] or "{}")
        out.setdefault(r["relation"], []).append((r["from_id"], r["to_id"], is_synthesized_edge(facets)))
    return out


def is_record(node):
    return node["type"] in ("event", "view") and node["facets"].get("view_type") != "consensus"


def author(node):
    accuracy = node["facets"].get("accuracy")
    return f"{node['name']}, accuracy {accuracy}" if accuracy else node["name"]


def load_records(nodes, edges, companies):
    about, authors, backed, against = {}, {}, {}, {}
    for a, b, synthesized in edges.get("ABOUT", []):
        if b in companies and not synthesized and b not in about.setdefault(a, []):
            about[a].append(b)
    for a, b, synthesized in edges.get("AUTHORED_BY", []):
        if not synthesized and nodes[b]["type"] == "entity" and author(nodes[b]) not in authors.setdefault(a, []):
            authors[a].append(author(nodes[b]))
    for relation, into in (("SUPPORTS", backed), ("CONTRADICTS", against)):
        for a, b, synthesized in edges.get(relation, []):
            if not synthesized and is_record(nodes[a]) and is_record(nodes[b]):
                into.setdefault(b, []).append(a)
    out = []
    for n in nodes.values():
        if not is_record(n):
            continue
        f, source = n["facets"], n["facets"].get("source")
        # An event's `period` is the shared Period: `{start, end}`, each a year, a month or a day as the note wrote it.
        stored = f.get("period") if isinstance(f.get("period"), dict) else {}
        period = [day(stored.get(end)) or (stored.get(end) or "") for end in ("start", "end")]
        record = {
            "id": n["id"], "title": n["name"], "text": n["summary"],
            "rec": f"{n['type']}:{f.get('event_type') or f.get('view_type')}",
            "date": day(f.get("event_date") or f.get("as_of")), "added": day(n["created"]),
            "cos": about.get(n["id"], []), "status": f.get("status") if n["type"] == "event" else "occurred",
            "sentiment": f.get("sentiment"), "who": "; ".join(authors.get(n["id"], [])),
            "note": source.get("file_path") if isinstance(source, dict) else "",
            "period": period if all(period) else None,
            "backed": sorted(set(backed.get(n["id"], []))), "against": sorted(set(against.get(n["id"], []))),
        }
        out.append({k: v for k, v in record.items() if v or k in ("date", "cos", "backed", "against", "text")})
    return out


def load_consensus(nodes, edges, companies):
    """Each company's consensus views, oldest first, the active one last. PM views are left out."""
    is_view = {i for i, n in nodes.items() if n["facets"].get("view_type") == "consensus"}
    support = {"SUPPORTS": {}, "CONTRADICTS": {}}
    for relation, into in support.items():
        for a, b, _ in edges.get(relation, []):
            if b in is_view and is_record(nodes[a]) and nodes[a]["facets"].get("view_type") != "pm_view":
                into.setdefault(b, set()).add(a)
    older = {a: b for a, b, _ in edges.get("SUPERSEDES", []) if a in is_view and b in is_view}
    versions, chains = {}, {}
    for a, co, _ in edges.get("ABOUT", []):
        if a not in is_view or co not in companies or nodes[a]["facets"].get("status") != "active":
            continue
        chain, seen, at = [], set(), a
        while at and at not in seen:
            seen.add(at)
            chain.insert(0, at)
            at = older.get(at)
        chains[co] = chain
        for v in chain:
            f = nodes[v]["facets"]
            versions[v] = {
                "co": co, "stance": (f.get("stance") or "").capitalize(), "text": nodes[v]["summary"],
                "strength": f.get("support_strength") or "", "conviction": f.get("conviction") or "",
                "as_of": day(f.get("as_of")), "pillars": f.get("pillars") or [],
                "sup": sorted(support["SUPPORTS"].get(v, ())), "con": sorted(support["CONTRADICTS"].get(v, ())),
            }
    return versions, chains


def load_themes(nodes, edges, records, theses):
    related = {}
    for a, b, synthesized in edges.get("RELATES_TO", []):
        if not synthesized:
            related.setdefault(b, set()).add(a)
    out = {}
    for n in nodes.values():
        if n["type"] != "theme":
            continue
        members = [a for a, b, synthesized in edges.get("EXPOSED_TO", [])
                   if b == n["id"] and not synthesized and nodes[a]["facets"].get("entity_type") == "company"]
        members += [t["co"] for t in theses if t["theme"] == n["id"]]
        latest = [r for r in records if r["id"] in related.get(n["id"], ()) and r["date"]]
        latest.sort(key=lambda r: (nodes[r["id"]]["facets"].get("event_date") or nodes[r["id"]]["facets"].get("as_of"), r["id"]))
        out[n["id"]] = {
            "name": n["name"], "stage": n["facets"].get("stage") or "", "view": n["summary"],
            "companies": sorted(set(members), key=lambda i: nodes[i]["name"].casefold()),
            "latest": latest[-1]["title"] if latest else "",
        }
    return dict(sorted(out.items(), key=lambda x: x[1]["name"].casefold()))


def load_claims(db):
    theses, evidence = [], []
    for company in [r[0] for r in db.conn.execute("SELECT DISTINCT company_id FROM claim_theses ORDER BY 1")]:
        for t in db.claims.company_theses(company):
            theses.append({
                "id": t["id"], "co": t["company_id"], "theme": t["theme_id"], "text": t["statement"],
                "sentiment": t["sentiment"], "status": STATUS[t["status"]], "reason": t["reason"], "upd": day(t["updated_at"]),
                "cats": [{
                    "id": c["id"], "p": c["polarity"], "name": c["event"], "event": c["event"], "by": day(c["by_date"]),
                    "settle": day(c["settle_by"]), "outcome": c["outcome"], "why": c["reason"], "occ": c["occurred"],
                    "fol": c["followed"], "evt": c["event_id"], "added": day(c["created_at"]), "upd": day(c["updated_at"]),
                } for c in t["catalysts"]],
            })
    if any(r[0] == "claim_evidence" for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")):
        evidence = [[r["thesis_id"], r["catalyst_id"], r["node_id"], r["polarity"], r["basis"]] for r in db.conn.execute(
            "SELECT thesis_id, catalyst_id, node_id, polarity, basis FROM claim_evidence ORDER BY rowid")]
    return theses, evidence


def main():
    here = Path(__file__).resolve()
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(here.parents[2] / "ontology.db"))
    parser.add_argument("--out", default=str(here.parent / "signal-data.js"))
    args = parser.parse_args()
    db = OntologyDB(args.db, read_only=True)
    try:
        nodes, edges = load_nodes(db), load_edges(db)
        companies = {
            i: {"name": n["name"], "sector": n["facets"].get("sector") or "", "ticker": n["facets"].get("ticker") or ""}
            for i, n in nodes.items() if n["facets"].get("entity_type") == "company"
        }
        records = load_records(nodes, edges, companies)
        theses, evidence = load_claims(db)
        versions, chains = load_consensus(nodes, edges, companies)
        themes = load_themes(nodes, edges, records, theses)
    finally:
        db.close()
    today = datetime.now().date()
    covered = list(dict.fromkeys(t["co"] for t in theses))
    data = {
        "db": Path(args.db).name, "today": day(today.isoformat()), "companies": companies, "themes": themes,
        "sources": records, "versions": versions, "cons": chains, "theses": theses, "ev": evidence,
        "favs": [["companies", c] for c in covered],
    }
    Path(args.out).write_text("window.SIGNAL_DATA = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";\n", encoding="utf-8")
    print(f"{len(companies)} companies, {len(themes)} themes, {len(records)} records, {len(chains)} with consensus, "
          f"{len(theses)} theses, {len(evidence)} evidence links -> {args.out}")


if __name__ == "__main__":
    main()

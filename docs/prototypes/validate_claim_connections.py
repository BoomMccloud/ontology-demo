"""Check Part 2 and Part 4 of demo-data-model.md against the real schema and registry.

Throwaway database, no LLM, no project data touched. Run:
    uv run python docs/prototypes/validate_claim_connections.py
Nothing here is product code. `settle_by` and `claim_evidence` are the planned parts the schema doesn't have yet.
"""
from __future__ import annotations

import itertools
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from stock_ontology.db import OntologyDB
from stock_ontology.models import Edge, Node
from stock_ontology.registry import load_registry

ROOT = Path(__file__).resolve().parents[2]
TODAY = "2027-02-01"
SUGGEST = True  # stands in for the similarity check, which isn't built
LABEL = {"candidate": "Open", "in": "Accept", "out": "Reject"}  # today's stored values and their new names
EVIDENCE = """(json_extract(n.facets_json,'$.status')='occurred' AND n.node_type='event'
    OR json_extract(n.facets_json,'$.view_type') IN ('analyst_report','channel_check','rumor'))"""


# --- the table, as code. Reads rows only.
def rows(db, sql, *a):
    return [dict(r) for r in db.conn.execute(sql, a)]


def eligible(db, c):
    """C4: events reached by event --ABOUT--> the thesis's company, filtered by registry facets."""
    out = []
    for e in rows(db, """SELECT n.id, n.name, n.created_at, json_extract(n.facets_json,'$.event_date') d
        FROM nodes n JOIN edges a ON a.from_id=n.id AND a.relation='ABOUT' AND a.to_id=?
        WHERE n.node_type='event' AND json_extract(n.facets_json,'$.event_type') IN ('news','earnings','meeting')
        AND json_extract(n.facets_json,'$.status')='occurred'""", c["company_id"]):
        if e["d"] and c["created_at"][:10] <= e["d"] <= c["by_date"]:
            out.append(e["id"])
    return out


def basis(db, c):
    """C6 on a catalyst: external records ABOUT the company, dated on or after the matched event."""
    return [x["id"] for x in rows(db, f"""SELECT n.id FROM nodes n
        JOIN edges a ON a.from_id=n.id AND a.relation='ABOUT' AND a.to_id=? JOIN nodes ev ON ev.id=? WHERE {EVIDENCE}
        AND coalesce(json_extract(n.facets_json,'$.event_date'), json_extract(n.facets_json,'$.as_of'))
            >= json_extract(ev.facets_json,'$.event_date') ORDER BY n.id""", c["company_id"], c["event_id"])]


def by_hand(db):
    """Computed label: graded, and no linked record agrees with the grade."""
    return [c["id"] for c in rows(db, "SELECT * FROM claim_catalysts WHERE followed<>'open'")
            if not rows(db, "SELECT 1 FROM claim_evidence WHERE catalyst_id=? AND polarity=?", c["id"], "supports" if c["followed"] == "followed" else "contradicts")]


def fresh(db, thesis_id):
    """New evidence on a thesis: links to the thesis itself that no Accept or Reject has taken in."""
    return {(x["node_id"], x["polarity"]) for x in rows(db, "SELECT * FROM claim_evidence WHERE thesis_id=? AND catalyst_id IS NULL AND basis='suggested'", thesis_id)}


def settle(db, thesis_id, status):
    """A PM's own action on the company page. Nothing asks for it."""
    db.conn.execute("UPDATE claim_evidence SET basis='confirmed' WHERE thesis_id=? AND catalyst_id IS NULL", (thesis_id,))
    db.conn.execute("UPDATE claim_theses SET status=?, reason='r' WHERE id=?", (status, thesis_id))


def is_event(db, n):
    return bool(rows(db, "SELECT 1 FROM nodes WHERE id=? AND node_type='event'", n))


def questions(db):
    qs = []
    for c in rows(db, """SELECT c.*, t.company_id FROM claim_catalysts c JOIN claim_theses t ON t.id=c.thesis_id WHERE t.status='candidate'"""):
        past = c["by_date"] < TODAY
        if c["occurred"] == "open":
            ev = eligible(db, c)
            if past or (ev and SUGGEST):
                ans = [("Occurred", {"occurred": "occurred", "event_id": e}) for e in ev]
                if past:
                    ans.append(("Did not occur", {"occurred": "did_not_occur"}))
                qs.append(("Past due" if past else "Event match", c["id"], [*ans, ("Leave waiting", {})]))
        elif c["occurred"] == "occurred":
            # A new link that disagrees with the grade asks the outcome question again.
            against = {"followed": "contradicts", "did_not_follow": "supports"}.get(c["followed"])
            links = rows(db, "SELECT * FROM claim_evidence WHERE catalyst_id=?", c["id"])
            new = [x["node_id"] for x in links if x["basis"] == "suggested" and is_event(db, x["node_id"])]
            if against and any(x["polarity"] == against and x["node_id"] in new for x in links):
                qs.append(("Outcome again", c["id"], [("Came true", {"followed": "followed"}),
                           ("Did not come true", {"followed": "did_not_follow"}), ("Back to waiting", {"followed": "open"})]))
            both = (("Came true", "followed"), ("Did not come true", "did_not_follow"))
            if c["followed"] == "open" and new:
                qs += [("Outcome", c["id"], [("Yes, it came true", {"followed": "followed", "node_id": n}), ("No, it did not", {"followed": "did_not_follow", "node_id": n}), ("Leave waiting", {})]) for n in new]
            elif c["followed"] == "open" and c["settle_by"] < TODAY:
                ans = [(k, {"followed": v, "node_id": n}) for k, v in both for n in basis(db, c)]
                ans += [] if links else [(k + ", by hand", {"followed": v}) for k, v in both]
                qs.append(("Outcome", c["id"], [*ans, ("Leave waiting", {})]))
    return qs


def apply(db, q, write):
    write = dict(write)
    if not write:
        return
    if q[0] == "Outcome" and "node_id" in write:  # The verdict and its evidence are one write. The answer sets the polarity.
        db.conn.execute("DELETE FROM claim_evidence WHERE catalyst_id=? AND node_id=?", (q[1], write["node_id"]))
        db.conn.execute("INSERT INTO claim_evidence SELECT thesis_id, id, ?, ?, 'confirmed' FROM claim_catalysts WHERE id=?",
                        (write.pop("node_id"), "supports" if write["followed"] == "followed" else "contradicts", q[1]))
    if q[0] in ("Outcome", "Outcome again"):  # every link on the catalyst has now been seen
        db.conn.execute("UPDATE claim_evidence SET basis='confirmed' WHERE catalyst_id=?", (q[1],))
    db.conn.execute(f"UPDATE claim_catalysts SET {','.join(k + '=?' for k in write)} WHERE id=?", (*write.values(), q[1]))


# --- fixtures, written through the app's own node and edge checks
def node(db, i, t, name, created=None, **f):
    kw = {"created_at": datetime.fromisoformat(created).replace(tzinfo=UTC)} if created else {}
    db.upsert_node(Node(id=i, node_type=t, name=name, summary=name, facets=f, **kw))


def open_db(path):
    db = OntologyDB(path, embedding_dim=8, read_only=False, registry=load_registry(ROOT / "ontology_registry.json"))
    db.conn.execute("ALTER TABLE claim_catalysts ADD COLUMN settle_by TEXT NOT NULL DEFAULT '2026-12-31'")
    db.conn.execute("""CREATE TABLE claim_evidence (thesis_id TEXT NOT NULL REFERENCES claim_theses(id) ON DELETE CASCADE,
        catalyst_id TEXT REFERENCES claim_catalysts(id) ON DELETE CASCADE, node_id TEXT NOT NULL REFERENCES nodes(id),
        polarity TEXT NOT NULL CHECK(polarity IN ('supports','contradicts')),
        basis TEXT NOT NULL CHECK(basis IN ('suggested','confirmed')))""")
    for c in ("Apple", "Groq", "Samsung", "Verizon"):
        node(db, c.lower(), "entity", c, entity_type="company", sector="Technology")
    for t in ("Edge AI", "SRAM latency"):
        node(db, t[:4].lower().strip(), "theme", t, stage="accelerating")
    return db


def event(db, i, name, about, date=None, kind="news", status="occurred", created="2027-01-30"):
    f = {"event_type": kind, "status": status, **({"event_date": date} if date else {})}
    node(db, i, "event", name, created, **f)
    db.upsert_edge(Edge(id="e_" + i, from_id=i, to_id=about, relation="ABOUT", facets={"basis": "extracted"}))


def note_view(db, i, name, about, as_of=None, kind="channel_check"):
    node(db, i, "view", name, "2027-01-31", view_type=kind, stance="neutral", **({"as_of": as_of} if as_of else {}))
    db.upsert_edge(Edge(id="e_" + i, from_id=i, to_id=about, relation="ABOUT", facets={"basis": "extracted"}))


def thesis(db, i, co, text, theme="edge", status="candidate"):
    db.conn.execute("INSERT INTO claim_theses VALUES(?,?,?,?,?,'',?,?)", (i, theme, co, text, status, "2026-09-01", "2026-09-01"))


def cat(db, i, t, event_text, by, pol, outcome, occ="open", ev=None, fol="open", added="2026-09-01", settle_by="2026-12-31", upd="2026-09-02"):
    db.conn.execute("INSERT INTO claim_catalysts VALUES(?,?,?,?,?,'why',?,?,?,?,?,?,?)",
                    (i, t, event_text, by, pol, outcome, occ, ev, fol, added, upd, settle_by))


fails: list[str] = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""))
    if not ok:
        fails.append(name)


# 1. Values in the table are exactly the values the schema allows.
def vocab():
    sql = (ROOT / "src/stock_ontology/db/schema.py").read_text()
    got = {k: set(re.findall(r"'(\w+)'", re.search(rf"{k} IN \(([^)]*)\)", sql)[1])) for k in ("occurred", "followed", "polarity")}
    got["status"] = set(re.findall(r"'(\w+)'", re.search(r"status IN \(('candidate'[^)]*)\)", sql)[1]))
    want = {"occurred": {"open", "occurred", "did_not_occur"}, "followed": {"open", "followed", "did_not_follow"},
            "polarity": {"support", "detract"}, "status": {"candidate", "in", "out"}}
    check("1 table values equal schema values", got == want)


# 2. Combinations of two catalysts and new evidence on one thesis.
def states():
    bad, n, answers, stuck, unsure, loud, about = [], 0, 0, [], [], [], []
    legal = [("open", "open"), ("did_not_occur", "open"), ("occurred", "open"), ("occurred", "followed"), ("occurred", "did_not_follow")]
    with tempfile.TemporaryDirectory() as t, open_db(Path(t) / "x.db") as db:
        event(db, "ev", "An act", "apple", "2026-10-01")
        for i in ("a", "b", "x", "y", "z"):
            event(db, "note_" + i, "Event " + i, "apple", "2027-01-31", kind="fact")
        db.conn.commit()
        for st, (a, b), (pa, pb), bya, new, again in itertools.product(LABEL, itertools.product(legal, legal),
                itertools.product(("support", "detract"), repeat=2), ("2026-12-31", "2027-06-30"),
                ((), ("supports",), ("contradicts",), ("supports", "contradicts")), (False, True)):
            if again and a[1] == "open":
                continue
            n += 1

            def load():
                db.conn.execute("DELETE FROM claim_theses")
                thesis(db, "t", "apple", "s", status=st)
                for i, (o, f), pol, by in (("a", a, pa, bya), ("b", b, pb, "2026-12-31")):
                    cat(db, i, "t", "e", by, pol, "o", o, "ev" if o == "occurred" else None, f)
                    if f != "open":
                        db.conn.execute("INSERT INTO claim_evidence VALUES('t',?,?,?,'confirmed')", (i, "note_" + i, "supports" if f == "followed" else "contradicts"))
                if again:
                    db.conn.execute("INSERT INTO claim_evidence VALUES('t','a','note_z',?,'suggested')", ("contradicts" if a[1] == "followed" else "supports",))
                for k, pol in zip("xy", new, strict=False):
                    db.conn.execute("INSERT INTO claim_evidence VALUES('t',NULL,?,?,'suggested')", ("note_" + k, pol))
            load()
            if st != "candidate" and questions(db):
                loud.append(questions(db)[0])
            about += [q for q in questions(db) if q[1] == "t"]
            for q in questions(db):
                if not any(k.startswith(("Leave", "Back")) for k, _ in q[2]):
                    unsure.append(q)
                for label, write in q[2]:
                    answers += 1
                    load()
                    try:
                        apply(db, q, write)
                    except sqlite3.IntegrityError as exc:
                        bad.append(f"{label}: {exc}")
                        continue
                    left = {x[:2] for x in questions(db)}
                    if q[0] == "Outcome again" and q[:2] in left:
                        stuck.append((q, label))
            db.conn.rollback()
    check("2 schema accepts every offered answer", not bad, f"{answers} answers over {n} combinations" if not bad else bad[0])
    check("2 a settled thesis and its catalysts ask nothing", not loud, str(loud[:1]) if loud else "")
    check("2 every question can be left undecided", not unsure, str(unsure[:1]) if unsure else "")
    check("2 nothing asks about a thesis, whatever the evidence", not about, str(about[:1]) if about else "")
    check("2 an answer settles the question until new evidence", not stuck, f"{len(stuck)}: {stuck[:2]}" if stuck else "")


# 2b. Q1 was great, Q3 isn't selling.
def story():
    with tempfile.TemporaryDirectory() as t, open_db(Path(t) / "x.db") as db:
        event(db, "act", "An act", "apple", "2026-10-01")
        event(db, "q1", "Q1: units up 11%", "apple", "2027-01-28", kind="earnings")
        event(db, "q3", "Q3: units down 20%", "apple", "2027-07-28", kind="earnings")
        event(db, "n4", "Q4 recovered", "apple", "2027-10-30", kind="earnings")
        note_view(db, "weak", "A rumor", "apple", "2027-10-30", kind="rumor")
        event(db, "fix", "Q1 was restated", "apple", "2027-11-30")
        thesis(db, "t", "apple", "s")
        cat(db, "c", "t", "e", "2026-12-31", "support", "Units grow in Q1", "occurred", "act")
        ask = lambda kind: next((q for q in questions(db) if q[0] == kind), None)  # noqa: E731
        labels = lambda q: [k for k, _ in q[2]] if q else None  # noqa: E731
        def answer(kind, label, **w):
            q = ask(kind)
            apply(db, q, w or dict(q[2])[label])
        def new(node_id, pol, catalyst=None):
            db.conn.execute("INSERT INTO claim_evidence VALUES('t',?,?,?,'suggested')", (catalyst, node_id, pol))
        verdict = lambda: rows(db, "SELECT followed FROM claim_catalysts")[0]["followed"]  # noqa: E731
        answer("Outcome", "", followed="followed", node_id="q1")
        check("2b grading Q1 asks nothing, and adds nothing to the thesis", not questions(db) and not fresh(db, "t"))
        new("q3", "contradicts")
        check("2b Q3 is shown as new evidence and asks nothing", fresh(db, "t") == {("q3", "contradicts")} and not questions(db))
        check("2b Q3 leaves the Q1 grade alone", verdict() == "followed")
        settle(db, "t", "out")
        check("2b a PM's Reject takes the evidence in", not fresh(db, "t"))
        new("n4", "supports")
        check("2b once settled, a Q4 recovery asks nothing", not questions(db))
        check("2b but the page can show it", fresh(db, "t") == {("n4", "supports")})
        db.conn.execute("UPDATE claim_theses SET status='candidate'")
        check("2b reopening asks nothing about the thesis", not questions(db))
        new("weak", "contradicts", "c")
        check("2b a rumor never asks about the grade", not ask("Outcome again"))
        new("fix", "contradicts", "c")
        check("2b restating Q1 asks about the grade", labels(ask("Outcome again")) == ["Came true", "Did not come true", "Back to waiting"])
        answer("Outcome again", "Did not come true")
        check("2b reversing the grade settles it", verdict() == "did_not_follow" and not questions(db))
        cat(db, "h", "t", "e", "2026-12-31", "support", "o", "occurred", "act")
        q = next(x for x in questions(db) if x[:2] == ("Outcome", "h"))
        apply(db, q, dict(q[2])["Came true, by hand"])
        check("2b a grade by hand is labeled", by_hand(db) == ["h"])
        db.conn.execute("INSERT INTO claim_evidence VALUES('t','h','n4','supports','confirmed')")
        cat(db, "k", "t", "e", "2026-12-31", "support", "o", "occurred", "act")
        new("q1", "supports", "k")
        new("q3", "contradicts", "k")
        apply(db, ("Outcome", "k", []), {"followed": "followed", "node_id": "q1"})
        check("2b grading with mixed links doesn't ask about the grade again", not [x for x in questions(db) if x[:2] == ("Outcome again", "k")])
        db.conn.execute("DELETE FROM claim_catalysts WHERE id='k'")
        check("2b a later record that agrees clears the label", by_hand(db) == [])


# 3. What the framework forbids: does the database refuse it?
def guards():
    with tempfile.TemporaryDirectory() as t, open_db(Path(t) / "x.db") as db:
        event(db, "good", "g", "apple", "2026-10-01"); event(db, "fact", "f", "apple", "2026-10-01", kind="fact")
        event(db, "rum", "r", "apple", "2026-10-01", status="rumored"); event(db, "other", "o", "samsung", "2026-10-01")
        event(db, "old", "o", "apple", "2026-01-01"); event(db, "undated", "u", "apple"); event(db, "late", "l", "apple", "2027-01-15")
        thesis(db, "t", "apple", "s"); cat(db, "c", "t", "e", "2026-12-31", "support", "o"); db.conn.commit()
        c = rows(db, "SELECT c.*,t.company_id FROM claim_catalysts c JOIN claim_theses t ON t.id=c.thesis_id")[0]
        check("3 only the valid event is offered", eligible(db, c) == ["good"], str(eligible(db, c)))
        def refused(sql, *a):
            try:
                db.conn.execute(sql, a)
            except sqlite3.IntegrityError:
                return True
            else:
                return False
            finally:
                db.conn.rollback()
        m = "UPDATE claim_catalysts SET occurred='occurred', event_id=? WHERE id='c'"
        for bad in ("fact", "rum", "other", "old", "undated", "late", "edge", "samsung"):
            print(f"     schema {'refuses' if refused(m, bad) else 'ACCEPTS'} a match to '{bad}'")
        db.conn.execute("UPDATE claim_catalysts SET occurred='occurred', event_id='good'")
        print(f"     schema {'refuses' if refused("UPDATE claim_catalysts SET followed='followed', occurred='occurred', event_id='good'") else 'ACCEPTS'} a verdict with no evidence")
        for what, sql in (("occurred with no event", "UPDATE claim_catalysts SET occurred='occurred'"),
                          ("followed before occurred", "UPDATE claim_catalysts SET followed='followed'"),
                          ("a status outside the list", "UPDATE claim_theses SET status='maybe'")):
            check(f"3 schema refuses {what}", refused(sql))
        try:
            db.upsert_edge(Edge(id="x", from_id="good", to_id="fact", relation="SUPPORTS", facets={"basis": "extracted"}))
            ok = False
        except ValueError:
            ok = True
        check("3 registry refuses SUPPORTS into an event", ok)


# 4. Can each answer be traced back to a node?
def anchors():
    with tempfile.TemporaryDirectory() as t, open_db(Path(t) / "x.db") as db:
        fk = {(r["from"]) : r["table"] for tb in ("claim_catalysts", "claim_theses") for r in db.conn.execute(f"PRAGMA foreign_key_list({tb})")}
    for value, col in (("occurred", "event_id"), ("followed", "claim_evidence.node_id"), ("did_not_follow", "claim_evidence.node_id"), ("accept / reject", "claim_evidence.node_id"), ("did_not_occur", None)):
        print(f"     {value:15} " + (f"points at a node through {col} -> {fk.get(col, 'nodes')}" if col else "stores no node: it records an absence"))


# 5. Part 4's records, and Needs review on the demo date.
def demo():
    with tempfile.TemporaryDirectory() as t, open_db(Path(t) / "x.db") as db:
        for i, about, d, kind in (("ev_siri_gate", "apple", "2026-11-20", "news"), ("ev_carrier_promo", "apple", "2026-12-12", "news"),
                ("ev_eu_delay", "apple", "2026-11-28", "news"), ("ev_q1_earnings", "apple", "2027-01-28", "earnings"),
                ("ev_ios203_default", "apple", "2027-01-25", "news"), ("ev_cirp_survey", "apple", "2027-01-25", "fact"),
                ("ev_battery_test", "apple", "2027-01-29", "fact"), ("ev_old", "apple", "2026-10-31", "news"),
                ("ev_undated", "apple", None, "news"), ("ev_vz", "verizon", "2027-01-22", "earnings")):
            event(db, i, i, about, d, kind)
        for i, about, d, kind in (("vw_retail_check", "apple", "2026-12-15", "channel_check"), ("vw_build_rumor", "apple", "2027-01-30", "rumor"),
                ("vw_groq_channel", "groq", "2027-01-22", "channel_check"), ("vw_pm", "apple", "2027-01-30", "pm_view"),
                ("vw_cons", "apple", "2027-01-30", "consensus"), ("vw_undated", "apple", None, "analyst_report")):
            note_view(db, i, i, about, d, kind)
        for i, co in (("bull", "apple"), ("bear", "apple"), ("sam", "samsung"), ("grq", "groq")):
            thesis(db, i, co, i, "sram" if i == "grq" else "edge")
        add = {"added": "2026-11-01", "settle_by": "2027-01-31"}
        cat(db, "cat_gate", "bull", "e", "2026-11-30", "support", "o", "occurred", "ev_siri_gate", "followed", **add)
        cat(db, "cat_holiday", "bull", "e", "2026-12-31", "support", "o", "occurred", "ev_carrier_promo", **add)
        later = {"added": "2026-11-01", "settle_by": "2027-07-31"}
        cat(db, "cat_delay", "bull", "e", "2026-12-31", "detract", "o", "occurred", "ev_eu_delay", **later)
        cat(db, "cat_battery", "bull", "e", "2027-01-31", "detract", "o", **later)
        for i, th, pol, by in (("cat_bull_ios", "bull", "detract", "2027-02-28"), ("cat_bear_ios", "bear", "support", "2027-02-28"),
                               ("cat_samsung", "sam", "detract", "2027-03-31"), ("cat_groq_gm", "grq", "detract", "2027-02-15")):
            cat(db, i, th, "e", by, pol, "o", **later)
        for th, c, n, pol, b in (("bull", "cat_gate", "ev_q1_earnings", "supports", "confirmed"), ("bull", "cat_holiday", "vw_retail_check", "supports", "suggested"),
                ("bull", "cat_holiday", "ev_q1_earnings", "supports", "suggested"), ("bull", None, "ev_cirp_survey", "contradicts", "suggested"),
                ("bear", None, "ev_cirp_survey", "supports", "suggested"), ("bull", None, "ev_battery_test", "supports", "suggested"),
                ("bull", None, "vw_build_rumor", "contradicts", "suggested"), ("grq", None, "vw_groq_channel", "contradicts", "suggested")):
            db.conn.execute("INSERT INTO claim_evidence VALUES(?,?,?,?,?)", (th, c, n, pol, b))
        got = {q[:2]: list(dict.fromkeys(k for k, _ in q[2])) for q in questions(db)}
        want = {("Outcome", "cat_holiday"): ["Yes, it came true", "No, it did not", "Leave waiting"],
                ("Past due", "cat_battery"): ["Occurred", "Did not occur", "Leave waiting"],
                ("Event match", "cat_bull_ios"): ["Occurred", "Leave waiting"], ("Event match", "cat_bear_ios"): ["Occurred", "Leave waiting"]}
        check("5 New evidence is the five links in Part 4", sum(len(fresh(db, t)) for t in ("bull", "bear", "sam", "grq")) == 5 and fresh(db, "grq") == {("vw_groq_channel", "contradicts")})
        check("5 Needs review is the two items in Part 4, plus two matches once suggestions exist", got == want, str({k: got.get(k) for k in got.keys() ^ want.keys()} or ""))
        ev = {w["event_id"] for k, i, a in questions(db) if i == "cat_battery" for _, w in a if "event_id" in w}
        check("5 the battery test, the old event, the undated event and Verizon's own record are never a match", not ev & {"ev_battery_test", "ev_old", "ev_undated", "ev_vz"}, str(sorted(ev)))
        c = rows(db, "SELECT c.*, t.company_id FROM claim_catalysts c JOIN claim_theses t ON t.id=c.thesis_id WHERE c.id='cat_holiday'")[0]
        ok = basis(db, c)
        check("5 pm_view, consensus, undated and other-company records are never evidence", not set(ok) & {"vw_pm", "vw_cons", "vw_undated", "ev_undated", "ev_vz"}, str(ok))
        db.upsert_edge(Edge(id="o2", from_id="ev_vz", to_id="apple", relation="ABOUT", facets={"basis": "extracted"}))
        check("5 adding ABOUT Apple to Verizon's record makes it usable", "ev_vz" in basis(db, c))
        db.conn.execute("UPDATE claim_catalysts SET event_id='ev_carrier_promo', occurred='occurred' WHERE id='cat_groq_gm'")
        none = rows(db, "SELECT c.*, t.company_id FROM claim_catalysts c JOIN claim_theses t ON t.id=c.thesis_id WHERE c.id='cat_groq_gm'")[0]
        db.conn.execute("DELETE FROM edges WHERE to_id='groq'")
        db.conn.execute("UPDATE claim_catalysts SET settle_by='2027-01-31' WHERE id='cat_groq_gm'")
        q = next(x for x in questions(db) if x[:2] == ("Outcome", "cat_groq_gm"))
        check("5 with no record, only by hand or Leave waiting", basis(db, none) == [] and [k for k, _ in q[2]] == ["Came true, by hand", "Did not come true, by hand", "Leave waiting"])


# 6. Screen text: a fixed template filled from rows. Rename every stored value and only those may change.
TEXT = {
    "Event match": "Did this event occur: {event}? Yes links the event to it. {outcome} stays ungraded. {statement} stays {status}.",
    "Past due": "Did this event occur by {by_date}: {event}? Did not occur means {outcome} is never graded. {statement} stays {status}.",
    "Outcome": "Did this outcome follow by {settle_by}: {outcome}? Followed {polarity}s {statement}, which stays {status}.",
    "Outcome again": "New evidence disagrees with this grade: {outcome}. Did it follow? It bears on {statement}.",
}


def screen(db):
    out = []
    for kind, i, ans in questions(db):
        r = rows(db, "SELECT c.*, t.statement, t.status FROM claim_catalysts c JOIN claim_theses t ON t.id=c.thesis_id WHERE c.id=?", i)[0]
        r["status"] = LABEL[r["status"]]
        out.append(TEXT[kind].format_map(r))
        for label, w in ans:
            node_id = w.get("event_id") or w.get("node_id")
            out.append(label + (": " + rows(db, "SELECT name FROM nodes WHERE id=?", node_id)[0]["name"] if node_id else ""))
    return out


def text():
    with tempfile.TemporaryDirectory() as t, open_db(Path(t) / "x.db") as db:
        event(db, "ev", "alpha event", "apple", "2026-10-01")
        event(db, "n", "alpha note", "apple", "2027-01-31")
        for i in ("t", "u"):
            thesis(db, i, "apple", "alpha thesis " + i)
        cat(db, "a", "t", "alpha watch", "2026-12-31", "support", "alpha outcome")
        cat(db, "m", "t", "alpha later", "2027-06-30", "detract", "alpha result")
        cat(db, "b", "t", "alpha watch", "2026-12-31", "detract", "alpha outcome", "occurred", "ev")
        cat(db, "g", "u", "alpha watch", "2026-12-31", "support", "alpha outcome", "occurred", "ev", "followed")
        db.conn.execute("INSERT INTO claim_evidence VALUES('u','g','ev','supports','confirmed')")
        db.conn.execute("INSERT INTO claim_evidence VALUES('u','g','n','contradicts','suggested')")
        before = screen(db)
        check("6 all four question kinds are on screen", {q[0] for q in questions(db)} == set(TEXT))
        for sql in ("UPDATE nodes SET name=replace(name,'alpha','omega')", "UPDATE claim_theses SET statement=replace(statement,'alpha','omega')",
                    "UPDATE claim_catalysts SET event=replace(event,'alpha','omega'), outcome=replace(outcome,'alpha','omega')"):
            db.conn.execute(sql)
        check("6 screen text follows the records", screen(db) == [x.replace("alpha", "omega") for x in before] and "alpha" in str(before))
        names = [r["name"] for r in rows(db, "SELECT name FROM nodes")]
        check("6 no template names a company, theme, event or view", not any(x in v for x in names for v in TEXT.values()))
        TEXT["Outcome"] += " alpha thesis"
        check("6 the check catches text written by hand", screen(db) != [x.replace("alpha", "omega") for x in before])
        TEXT["Outcome"] = TEXT["Outcome"].removesuffix(" alpha thesis")


# 7. The prototype: its connection table, then its answers.
FACTS = {"catalyst": {"status": ["open", "accept", "reject"], "occurred": ["open", "occurred", "did_not_occur"], "followed": ["open", "followed", "did_not_follow"],
                      "by": ["ahead", "passed"], "suggested": ["none", "some"], "eligible": ["none", "some"], "settle": ["ahead", "passed"], "event_link": ["none", "some"], "against": ["none", "some"]}}


def possible(f):
    return ((f["occurred"] == "occurred" or (f["followed"] == "open" and f["event_link"] == "none")) and not (f["against"] == "some" and f["followed"] == "open") and not (f["event_link"] == "some" and f["followed"] != "open")
            and not (f["suggested"] == "some" and f["eligible"] == "none") and not (f["settle"] == "passed" and f["by"] == "ahead"))


def why_quiet(f):
    if f["status"] != "open":
        return "The thesis is settled"
    if f["occurred"] == "did_not_occur":
        return "The event did not occur, so the outcome is never graded"
    if f["occurred"] == "open":
        return "The event's date is ahead and no record is suggested"
    return "Waiting for an event that shows the result, or for the settle by date" if f["followed"] == "open" else "Graded, and no new event disagrees"


def all_states(table):
    many, hit, total = [], set(), 0
    for target, facts in FACTS.items():
        for vals in itertools.product(*facts.values()):
            f = dict(zip(facts, vals, strict=True))
            if not possible(f):
                continue
            total += 1
            got = [k for k, q in table["questions"].items() if q["target"] == target and "state" in q and all(f[a] == v for a, v in q["state"].items())]
            hit |= set(got)
            if len(got) > 1:
                many.append((f, got))
    check("7 every possible state asks one question or none", not many, f"{total} states" if not many else str(many[0]))
    check("7 every question has a state that asks it", hit == {k for k, q in table["questions"].items() if "state" in q})
    unknown = [(k, a, v) for k, q in table["questions"].items() for a, v in q.get("state", {}).items() if v not in FACTS.get(q["target"], {}).get(a, [])]
    check("7 every state is made of known values", not unknown, str(unknown or ""))
    check("7 nothing asks about a thesis", not [k for k, q in table["questions"].items() if "state" in q and (q["target"] == "thesis" or q["connection"] == "C7")])
    ends = {"C4": ("{event}", "by"), "C5": ("{outcome}", "settle")}
    odd = [k for k, q in table["questions"].items() if "state" in q and (q["connection"] not in ends or q["left"][1] != ends[q["connection"]][0] or "{" + ends[q["connection"]][1] + "}" not in q["left"][2] or not q.get("right"))]
    check("7 every question uses the Event or Prediction template", not odd, str(odd or ""))
    loose = [k for k, q in table["questions"].items() if "state" in q and not any(set(ch) <= {"label", "take"} or ch.get("set", {}).get("followed") == "open" for ch in q["choices"])]
    check("7 every question can be left undecided", not loose, str(loose or ""))


# The list to review, generated from the table.
def review(table):
    w = table["words"]
    names = {"status": "Thesis", "occurred": "Event", "followed": "Prediction", "by": "Event date", "suggested": "Suggested record", "eligible": "Eligible record", "settle": "Settle by", "event_link": "New event linked to the prediction", "against": "New event against the grade"}
    say = lambda a, v: f"{names[a]}: {w[a][v] if a in w else v.capitalize()}"  # noqa: E731
    def label(ch):
        return ch.get("label") or next(w[k][v] for k, v in ch["set"].items() if k in w) + ch.get("suffix", "")
    def does(ch):
        out = [f"{names[k]}: {w[k][v]}" for k, v in ch.get("set", {}).items() if k in names]
        out += ["Prediction: Never graded"] if ch.get("set", {}).get("occurred") == "did_not_occur" else []
        out += ["Event linked"] if "event_id" in ch.get("set", {}) else []
        out += ["Needs " + {"event": "an event", "records": "one or more records", "reason": "a reason"}[ch["need"]]] if "need" in ch else []
        out += [f"{'This record' if ch.get('record') else 'Records'}: {w['evidence'][ch['link']]}"] if "link" in ch else []
        out += ["No record"] if "suffix" in ch else []
        out += ["New evidence: Considered"] if "take" in ch else []
        out += ["Link: Considered"] if ch.get("set", {}).get("basis") else []
        out += ["Link: Removed"] if ch.get("delete") else []
        return ". ".join(out) or "Nothing changes"
    md = ["# Every question and its states", "", "Generated from the `connections` table in `ontolog-signal.html` by `validate_claim_connections.py --write`. Don't edit by hand.", "", "## Needs review", "",
          "A question is asked only in its state. Each possible state asks one question or none. Nothing asks about a thesis.", ""]
    for part, pick in (("state", lambda q: "state" in q), ("page", lambda q: "page" in q)):
        if part == "page":
            md += ["## Company page", "", "Actions a person starts. Nothing raises them.", ""]
        for n, (k, q) in enumerate(((k, q) for k, q in table["questions"].items() if pick(q)), 1):
            when = ". ".join(say(a, v) for a, v in q["state"].items()) if part == "state" else q["page"]
            md += [f"### {n}. {q['ask']}", "", f"`{k}`, {q['connection']}, {q['name']}", "", f"**Asked when:** {when}", "", "| Button | State it leads to |", "| --- | --- |"]
            md += [f"| {label(ch)}{' (only if the link agrees with the grade)' if ch.get('when') == 'agrees' else ' (only if an eligible record exists)' if ch.get('when') == 'records' else ' (only if no record is linked)' if ch.get('when') == 'nolinks' else ''} | {does(ch)} |" for ch in q["choices"]] + [""]
    md += ["## States that ask nothing", "", "| Why |", "| --- |"] + [f"| {k} |" for k in all_quiet(table)] + [""]
    path, text = ROOT / "docs/prototypes/questions.md", "\n".join(md)
    if "--write" in sys.argv:
        path.write_text(text)
    check("7 questions.md matches the table", path.exists() and path.read_text() == text)


def all_quiet(table):
    seen = {}
    for target, facts in FACTS.items():
        for vals in itertools.product(*facts.values()):
            f = dict(zip(facts, vals, strict=True))
            if possible(f) and not any(q["target"] == target and "state" in q and all(f[a] == v for a, v in q["state"].items()) for q in table["questions"].values()):
                seen[why_quiet(f)] = 1
    return seen


def check_table(table, html):
    sql = (ROOT / "src/stock_ontology/db/schema.py").read_text()
    stored = {k: set(re.findall(r"'(\w+)'", re.search(rf"{k} IN \(([^)]*)\)", sql)[1])) for k in ("occurred", "followed", "polarity")}
    stored |= {"status": {"open", "accept", "reject"}, "basis": {"suggested", "confirmed"}, "evidence": {"supports", "contradicts"}}
    check("7 the table's words cover exactly the stored values", {k: set(v) for k, v in table["words"].items()} == stored)
    bad = [(q, k, v) for q, d in table["questions"].items() for ch in d["choices"] for k, v in ch.get("set", {}).items()
           if k in stored and v not in stored[k] or k not in stored and k not in ("event_id", "reason")]
    check("7 every choice writes a stored column and value", not bad, str(bad or ""))
    bad = [q for q, d in table["questions"].items() for ch in d["choices"] if (ch.get("set", {}).get("occurred") == "occurred") != ("event_id" in ch.get("set", {}))]
    check("7 occurred always comes with an event", not bad, str(bad or ""))
    all_states(table)
    review(table)
    check("7 the table is the only place buttons are written", not re.search(r'data-a="(settle|hand|takein|basis|again|why|leave)"', html))


def prototype():
    html = (ROOT / "docs/prototypes/ontolog-signal.html").read_text()
    js = html[html.rindex("<script>") + 8:html.rindex("</script>")]
    table = html[html.index(">", html.index('id="connections"')) + 1:]
    table = table[:table.index("</script>")]
    check_table(json.loads(table), html)
    stub = """const any=new Proxy(function(){},{get:(t,k)=>k===Symbol.toPrimitive?()=>'':k===Symbol.iterator?[][Symbol.iterator]:k==='forEach'?()=>{}:k==='matches'?true:any,apply:()=>any,set:()=>true,construct:()=>any});
for(const k of ['document','matchMedia','addEventListener','history','location','scrollTo','innerHeight','scrollY'])globalThis[k]=any;globalThis.window=globalThis;globalThis.location={hash:''};
globalThis.document=new Proxy(any,{get:(t,k)=>k==='getElementById'?()=>({textContent:CONNECTIONS}):k==='querySelector'?()=>any:any[k]});
"""
    stub = f"const CONNECTIONS={json.dumps(table)};" + stub
    tail = """;fresh();const labs=q=>choices(q).map(x=>x.label);
const start=D.queue.map(q=>[q.type,q.id,q.cats.length,labs(q)]);
const el=c6=>canBack(thesisOf(c6),catOf(c6)).map(n=>n.id);
const generic=(()=>{fresh();TABLE.questions.made_up={connection:'C5',target:'catalyst',group:'outcome',name:'Made up',title:'{outcome}',ask:'{event}?',choices:[{set:{followed:'did_not_follow'},need:'reason',suffix:', tested',take:'catalyst'}]};
 const q=onCat('made_up','cat_delay'),ch=choices(q)[0];applyChoice(q,ch,{reason:'r'});delete TABLE.questions.made_up;return [ch.label,catOf('cat_delay').fol,view.toString()+applyChoice.toString()+choices.toString()+detail.toString()+step.toString()+choose.toString()]})();
const each=(()=>{const out={};for(const [id,i] of [['match-cat_bull_ios',0],['due_some-cat_battery',0],['due_some-cat_battery',1],['prediction_event-cat_holiday',0],['prediction_event-cat_holiday',1],['page_settle:bull',0],['page_settle:bull',1]]){fresh();const q=findQ(id),ch=choices(q)[i],t=tOf(q),c=q.cats[0]&&catOf(q.cats[0]);
 applyChoice(q,ch,{event:'ev_ios203_default',records:['vw_retail_check'],reason:'r'});sync();out[id+' '+ch.label]=[c?[c.occ,c.evt,c.fol,D.ev.filter(e=>e.c===c.id&&e.basis==='suggested').length]:[t.status,t.reason,newEv(t).length],D.queue.some(k=>k.id===id)]}return out})();
fresh();const order=D.queue.map(q=>recordOf(q)||'date'),groups=groupsOf(D.queue).map(g=>[g.n,g.qs.map(q=>q.id)]),rows=f=>(f().match(/class="change"/g)||[]).length,pickrows=eligible(catOf('cat_battery')).map(n=>[n.id,matchedTo(n,catOf('cat_battery')).length]);
const ev=rows(newEvidence),soon=rows(coming),card=(()=>{R={choose:{q:'due_some-cat_battery',i:0},open:[]};const h=step(findQ('due_some-cat_battery'));R={open:[]};return h})(),due=view(findQ('due_some-cat_battery')).b,home1=(()=>{R={tab:'home',v:'all',item:null,open:[]};return queue('')})(),recentRows=changed().map(c=>c[3]),texts=nodes().map(n=>n.text);
const custom=(()=>{fresh();const c=catOf('cat_holiday'),q=findQ('prediction_event-cat_holiday');applyChoice(q,choices(q)[0]);sync();return changed()[0].slice(0,4)})();
fresh();console.log(JSON.stringify({order,ev,soon,pickrows,cardrows:(card.match(/class="pickrow"/g)||[]).length,groups,due,lines:(home1.match(/class="q"/g)||[]).length,cards:(home1.match(/class="answers"/g)||[]).length,handwritten:recentRows.filter(x=>!texts.includes(x)),custom,start,generic,each,batt:canMatch(catOf('cat_battery')).map(n=>n.id),back:el('cat_holiday'),
 settled:(()=>{const t=D.theses[0];t.status='Accept';sync();return D.queue.filter(q=>q.thesis===t.id).length})(),
 text:(()=>{fresh();const before=JSON.stringify(D.queue.map(view));
  const k=o=>{for(const t of D.theses){t.text='[T]'+t.id;for(const c of t.cats){c.event='[E]'+c.id;c.outcome='[O]'+c.id}}for(const x of Object.values(D.sources)){x.text='[X]'+x.id;x.title='[S]'+x.id}};
  k();const now=JSON.stringify(D.queue.map(view));return [before!==now, (now.match(/Apple|iPhone|Siri|Groq|iOS|AI|Buyers|demand/g)||[]).length]})()}))"""
    run = subprocess.run(["node", "-e", stub + js + tail], capture_output=True, text=True, check=False)  # noqa: S603, S607
    if run.returncode:
        return check("7 prototype script runs", False, run.stderr.strip()[:600])
    got = json.loads(run.stdout.strip().splitlines()[-1])
    want = {"match-cat_bull_ios": {"Yes, this is it", "Leave waiting"}, "match-cat_bear_ios": {"Yes, this is it", "Leave waiting"},
            "due_some-cat_battery": {"Choose a record", "Did not occur", "Leave waiting"}, "prediction_event-cat_holiday": {"Yes, it came true", "No, it did not", "Leave waiting"}}
    have = {i: set(x) for _, i, _, x in got["start"]}
    check("7 prototype opens with Part 4's questions and the table's answers", have == want, "" if have == want else str(have))
    check("7 prototype asks each catalyst separately", all(n <= 1 for _, _, n, _ in got["start"]))
    check("7 prototype offers the same events as Part 2", sorted(got["batt"]) == ["ev_carrier_promo", "ev_eu_delay", "ev_ios203_default", "ev_q1_earnings", "ev_siri_gate"], str(got["batt"]))
    check("7 prototype offers dated external records after the event, about the company", not set(got["back"]) & {"ev_siri_gate", "ev_eu_delay", "vw_groq_channel"}, str(got["back"]))
    check("7 a connection added to the table works with no new code", got["generic"][:2] == ["Did not come true, tested", "did_not_follow"], str(got["generic"][:2]))
    named = [k for k in json.loads(table)["questions"] if re.search(rf"[\"']{k}[\"']", got["generic"][2])]
    check("7 the component names no question", not [k for k in named if k not in ("event", "thesis", "link")], str(named))
    want = {"match-cat_bull_ios Yes, this is it": [["occurred", "ev_ios203_default", "open", 0], False], "due_some-cat_battery Choose a record": [["occurred", "ev_ios203_default", "open", 0], False],
            "due_some-cat_battery Did not occur": [["did_not_occur", None, "open", 0], False], "prediction_event-cat_holiday Yes, it came true": [["occurred", "ev_carrier_promo", "followed", 0], False],
            "prediction_event-cat_holiday No, it did not": [["occurred", "ev_carrier_promo", "did_not_follow", 0], False],
            "page_settle:bull Accept": [["Accept", "r", 0], False], "page_settle:bull Reject": [["Reject", "r", 0], False]}
    check("7 each choice writes what Part 2 says and clears its question", got["each"] == want, "" if got["each"] == want else str({k: v for k, v in got["each"].items() if v != want.get(k)}))
    want = [["ev_ios203_default", ["match-cat_bull_ios", "match-cat_bear_ios"]], ["ev_q1_earnings", ["prediction_event-cat_holiday"]], [None, ["due_some-cat_battery"]]]
    check("7 Needs review is grouped by event, passed dates last, and the queue follows", got["groups"] == want and got["order"] == ["ev_ios203_default", "ev_ios203_default", "ev_q1_earnings", "date"], str(got["groups"]))
    check("7 the list has one line for each question, and the card shows one question", (got["lines"], got["cards"]) == (4, 1), str((got["lines"], got["cards"])))
    check("7 Past due counts its eligible events, and lists them on request, unmatched first then newest", [i for i, _ in got["pickrows"]] == ["ev_q1_earnings", "ev_ios203_default", "ev_carrier_promo", "ev_eu_delay", "ev_siri_gate"] and [m for _, m in got["pickrows"]] == [0, 0, 1, 1, 1] and got["cardrows"] == 5 and got["due"] == ["Records", "5 eligible", "3 already matched to another catalyst"], str((got["pickrows"], got["due"])))
    check("7 New evidence opens with four records, Coming up with two", (got["ev"], got["soon"]) == (4, 2), str((got["ev"], got["soon"])))
    check("7 Recently changed is record text, or a claim's current state", got["handwritten"] == [] and got["custom"] == ["1 Feb 2027", "Prediction", "apple", "iPhone units beat +5% baseline: Came true"], str((got["handwritten"], got["custom"])))
    check("7 prototype asks nothing on a settled thesis", got["settled"] == 0)
    check("7 prototype's question text follows its records", got["text"] == [True, 0], str(got["text"]))
    return None


vocab()
states()
story()
guards()
anchors()
demo()
text()
prototype()
print(f"\n{len(fails)} failed" + "".join(f"\n  - {f}" for f in fails))

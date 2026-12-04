"""Research view models: overview, companies, themes, and the entity, theme, and thesis pages."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from stock_ontology.i18n import (
    DEFAULT_LANGUAGE,
    translate,
    translate_enum,
)
from stock_ontology.models import resolve_item_sentiment
from stock_ontology.observations import measurable
from stock_ontology.services import GraphQueries, GraphStore, reconcile_sentiment
from stock_ontology.services.processing import AGREES, CATALYST_FIELDS, OPERATORS
from stock_ontology.vocab import (
    is_synthesized_edge,
)
from stock_ontology.web.search.views import build_search_filter_options
from stock_ontology.web.shared import (
    EventMark,
    event_marks,
    format_facet_pairs,
    format_source_citation,
    relationship_graph_view,
)

COMPANY_FACET_KEYS = (
    "ticker",
    "sector",
    "industry",
    "exchange",
    "market_cap",
    "headquarters",
)
PERSON_FACET_KEYS = ("role", "organization", "credibility", "title", "firm")
CONSENSUS_CORE_KEYS = {
    "view_type",
    "status",
    "sentiment",
    "support_strength",
    "conviction",
    "as_of",
    "pillars",
}


def is_company_entity(entity_type: str) -> bool:
    """The one rule for whether an entity belongs to Companies rather than Other Entities."""
    return entity_type == "company"


def _load_entities_split(
    db: GraphStore,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load and sort company entities separately from non-company entities."""
    all_entities = db.list_nodes(node_type="entity", limit=1000)
    companies: list[dict[str, Any]] = []
    other_entities: list[dict[str, Any]] = []

    for ent in all_entities:
        etype = str(ent.facets.get("entity_type", "entity"))
        if is_company_entity(etype):
            overview = db.get_entity_overview(ent.id)
            cons = overview["consensus"]
            companies.append(
                {
                    "id": ent.id,
                    "name": ent.name,
                    "summary": ent.summary,
                    "aliases": ent.aliases,
                    "ticker": ent.facets.get("ticker", ""),
                    "sector": ent.facets.get("sector", ""),
                    "facets": ent.facets,
                    "consensus": {
                        "sentiment": cons["facets"].get("sentiment", ""),
                        "conviction": cons["facets"].get("conviction", ""),
                        "support_strength": cons["facets"].get("support_strength", ""),
                        "as_of": cons["facets"].get("as_of", ""),
                        "summary": cons["summary"],
                    }
                    if cons
                    else None,
                    "event_count": len(overview["events"]),
                    "view_count": len(overview["views"]),
                    "theme_count": len(overview["themes"]),
                }
            )
        else:
            other_entities.append(
                {
                    "id": ent.id,
                    "name": ent.name,
                    "entity_type": etype,
                    "role": ent.facets.get("role", ""),
                    "credibility": ent.facets.get("credibility", ""),
                    "organization": ent.facets.get("organization", ""),
                    "summary": ent.summary,
                }
            )

    companies.sort(
        key=lambda c: (
            0 if c["consensus"] else 1,
            -(c["event_count"] + c["view_count"]),
            c["name"].casefold(),
        )
    )
    other_entities.sort(key=lambda e: e["name"].casefold())
    return companies, other_entities


def _load_themes_list(db: GraphStore) -> list[dict[str, Any]]:
    """Load and sort investment themes with their affected-company counts."""
    themes: list[dict[str, Any]] = []
    for thm in db.list_nodes(node_type="theme", limit=500):
        tc = db.find_theme_companies(thm.id)
        neighbor_ids: dict[str, set[str]] = {"view": set(), "event": set()}
        for item in db.get_incident_edges(thm.id):
            nb = item["neighbor"]
            if nb["node_type"] in neighbor_ids:
                neighbor_ids[nb["node_type"]].add(str(nb["id"]))
        themes.append(
            {
                "id": thm.id,
                "name": thm.name,
                "summary": thm.summary,
                "stage": thm.facets.get("stage", ""),
                "company_count": len(tc["companies"]),
                "view_count": len(neighbor_ids["view"]),
                "event_count": len(neighbor_ids["event"]),
            }
        )

    themes.sort(
        key=lambda t: (
            -t["company_count"],
            t["name"].casefold(),
        )
    )
    return themes


def build_home_context(
    db: GraphStore, lang: str = DEFAULT_LANGUAGE, today: str | None = None
) -> dict[str, Any]:
    """Prepare curated 1997 Reading Room home page data, with what needs review, new evidence and what is
    coming up on Undecided theses as of `today` (the real UTC day by default)."""
    stats = db.get_stats()
    companies, other_entities = _load_entities_split(db)
    themes = _load_themes_list(db)

    return {
        **_home_claims(db, [str(c["id"]) for c in companies], today or _real_day()),
        "stats": stats,
        "companies": companies,
        "other_entities": other_entities,
        "themes": themes,
        "featured_companies": companies[:5],
        "featured_themes": themes[:5],
        "total_companies": len(companies),
        "total_themes": len(themes),
        "total_other_entities": len(other_entities),
        "search_options": build_search_filter_options(db),
        "page_context": translate("page_context.home", lang=lang),
    }


def build_companies_context(
    db: GraphStore, kind: str = "companies", lang: str = DEFAULT_LANGUAGE
) -> dict[str, Any]:
    """Prepare the full Companies & Catalogued Entities directory context."""
    active_kind = "other" if kind.strip().lower() == "other" else "companies"
    companies, other_entities = _load_entities_split(db)
    return {
        "active_kind": active_kind,
        "companies": companies,
        "other_entities": other_entities,
        "page_context": translate("page_context.companies", lang=lang),
    }


def build_themes_context(
    db: GraphStore, lang: str = DEFAULT_LANGUAGE
) -> dict[str, Any]:
    """Prepare the full Investment Themes directory context."""
    themes = _load_themes_list(db)
    return {
        "themes": themes,
        "page_context": translate("page_context.themes", lang=lang),
    }


def _resolve_source_fields(
    source_obj: Any, data_dir: Path | None
) -> tuple[str | None, str | None, bool]:
    fp = (
        str(source_obj.get("file_path") or "").strip()
        if isinstance(source_obj, dict)
        else ""
    )
    label, exists = format_source_citation(fp, data_dir)
    return (fp or None), (label or None), exists


# ---------------------------------------------------------------------------
# Presentation models
#
# Page templates read only these frozen dataclasses and prepared label/value pairs,
# never raw ontology nodes, `facets`, or `edge_facets`. The mappers below are the one
# place that knows how ontology records are shaped. Enum fields keep the raw code so
# templates translate them with `t_enum` and pick badge classes; everything else is
# display-ready. `tests/test_web_research.py::test_entity_page_templates_only_see_presentation_models`
# and `::test_theme_page_templates_only_see_presentation_models` enforce this for the
# entity and theme pages.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceCitation:
    """Where an event or view came from, ready to cite."""

    label: str | None = None
    file: str | None = None
    exists: bool = False
    author: str | None = None
    kind: str | None = None


@dataclass(frozen=True)
class EventRow:
    """One row of the events section."""

    id: str
    name: str
    summary: str
    relation: str
    date: str
    event_type: str | None
    status: str | None
    sentiment: str | None
    # None, "entity" (sentiment is this entity's impact), or "overall" (it differs from overall_sentiment).
    impact_note: str | None
    overall_sentiment: str | None
    source: SourceCitation
    marks: tuple[EventMark, ...] = ()


@dataclass(frozen=True)
class ViewRow:
    """One row of the views section."""

    id: str
    name: str
    summary: str
    sentiment: str | None
    support_strength: str | None
    view_type: str | None
    as_of: str | None
    conviction: str | None
    impact_note: str | None
    overall_sentiment: str | None
    source: SourceCitation


@dataclass(frozen=True)
class ObservationRow:
    """One note's number for a metric and period, with the note's words."""

    id: str
    kind: str
    value: str
    words: str
    source: SourceCitation


@dataclass(frozen=True)
class ObservationGroup:
    """Every number notes state for one metric and period."""

    metric: str
    period_start: str
    period_end: str
    rows: tuple[ObservationRow, ...]


@dataclass(frozen=True)
class EntityHeader:
    """Title block of an entity page."""

    id: str
    name: str
    summary: str
    aliases: tuple[str, ...]
    ticker: str | None
    entity_type: str


@dataclass(frozen=True)
class ConsensusSummary:
    """The active market consensus card."""

    name: str
    summary: str
    sentiment: str | None
    support_strength: str | None
    conviction: str | None
    as_of: str | None
    pillars: tuple[str, ...]
    extra_facets: list[dict[str, str]]


@dataclass(frozen=True)
class PriorConsensusRow:
    """One superseded consensus in the history list."""

    sentiment: str
    as_of: str
    summary: str


@dataclass(frozen=True)
class ThemeLinkRow:
    """One theme an entity is linked to."""

    id: str
    name: str
    summary: str
    stage: str | None
    relation: str
    direction: str
    exposure_sentiment: str | None
    via: str


@dataclass(frozen=True)
class RelationLink:
    relation: str
    direction: str


@dataclass(frozen=True)
class RelatedEntityRow:
    """One peer entity and the relationships to it."""

    id: str
    name: str
    summary: str
    entity_type: str | None
    relationships: tuple[RelationLink, ...]


@dataclass(frozen=True)
class ThemeHeader:
    """Title block of a theme page."""

    id: str
    name: str
    summary: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class ExposureNote:
    """One note's stated exposure of a company to a theme."""

    sentiment: str | None
    source: SourceCitation


@dataclass(frozen=True)
class ThemeEvidenceItem:
    """An event or view about both a company and a theme, linking to its row on the page."""

    id: str
    name: str
    date: str | None
    # Set only from the company's own RELATES_TO edge, never inherited from the event or view.
    sentiment: str | None
    marks: tuple[EventMark, ...] = ()


@dataclass(frozen=True)
class ThemeCompanyRow:
    """One company on a theme page. `is_exposed` means a note states an EXPOSED_TO link.

    `suggested` means no thesis on the theme names the company, so the notes only suggest it as
    a candidate."""

    company: EntityHeader
    is_exposed: bool
    exposure: str | None
    notes: tuple[ExposureNote, ...]
    evidence: tuple[ThemeEvidenceItem, ...]
    suggested: bool


@dataclass(frozen=True)
class EvidenceRow:
    """A record linked to a thesis or a catalyst, and what it says about it; `date` is the record's own.
    `confirmable` is a New link that agrees with its catalyst's grade."""

    node_id: str
    name: str
    date: str | None
    polarity: str
    basis: str
    confirmable: bool = False
    marks: tuple[EventMark, ...] = ()


@dataclass(frozen=True)
class RecordOption:
    """A record a form on the thesis page can name."""

    id: str
    name: str
    date: str


@dataclass(frozen=True)
class PredictionTest:
    """A prediction's measurable test as stored, and every actual notes state for it. Nothing compares them."""

    metric: str
    period_start: str
    period_end: str
    operator: str
    threshold: str
    actuals: tuple[ObservationRow, ...]


@dataclass(frozen=True)
class TestChoices:
    """What the add form offers for a test on this company: metrics, each with its unit, operators and currencies."""

    metrics: tuple[tuple[str, str], ...]
    operators: tuple[str, ...]
    currencies: tuple[str, ...]


@dataclass(frozen=True)
class CatalystRow:
    """A watched event, the outcome we predict from it, both verdicts and its evidence. Computed:
    `past_due` (Waiting past its by date), `past_settle_by` (occurred, ungraded, past its settle by) and
    `by_hand` (graded, and no linked record agrees).

    The rest is what the thesis page offers in the catalyst's state: `matches` (events to match),
    `did_not_occur`, `grades` (records to grade it with), `grade_by_hand`, `grade_again` (a New event is
    against the grade), `links` (records to link) and `removable`. It also shows its `test` and its matched event's `marks`."""

    id: str
    event: str
    by_date: str
    polarity: str
    outcome: str
    settle_by: str
    reason: str
    occurred: str
    followed: str
    event_id: str | None
    event_name: str | None
    event_date: str | None
    past_due: bool
    past_settle_by: bool
    by_hand: bool
    evidence: tuple[EvidenceRow, ...]
    marks: tuple[EventMark, ...] = ()
    matches: tuple[RecordOption, ...] = ()
    did_not_occur: bool = False
    grades: tuple[RecordOption, ...] = ()
    grade_by_hand: bool = False
    grade_again: bool = False
    links: tuple[RecordOption, ...] = ()
    removable: bool = False
    test: PredictionTest | None = None


@dataclass(frozen=True)
class ThesisLinkRow:
    """One thesis on a theme page: its company, its status, and its catalysts. `new_evidence` holds
    `supports` or `contradicts` for each kind of New evidence on a settled thesis."""

    id: str
    statement: str
    company_id: str
    company: EntityHeader
    sentiment: str
    status: str
    reason: str
    new_evidence: tuple[str, ...]
    catalysts: tuple[CatalystRow, ...]


@dataclass(frozen=True)
class ThesisHeader:
    """Title block of a thesis page: the one company it is about and whether it is settled."""

    id: str
    statement: str
    theme_id: str
    theme_name: str
    company_id: str
    company: EntityHeader
    sentiment: str
    status: str
    reason: str
    new_evidence: tuple[str, ...]


@dataclass(frozen=True)
class CompanyThesisRow:
    """One of the company's theses, shown on the company page."""

    thesis_id: str
    statement: str
    sentiment: str
    status: str
    reason: str
    theme_id: str
    theme_name: str
    new_evidence: tuple[str, ...]
    catalysts: tuple[CatalystRow, ...]
    # Computed: distinct records for and against (a link that supports a detracting outcome counts against),
    # and how many of its predictions are graded out of all of them.
    evidence_for: int = 0
    evidence_against: int = 0
    graded: int = 0
    predictions: int = 0


@dataclass(frozen=True)
class HouseViewCount:
    """How many distinct records linked to the company's theses that aren't rejected show one sentiment.
    `sentiment` is None for a record with none stored."""

    sentiment: str | None
    count: int


@dataclass(frozen=True)
class ConsensusEvidenceLink:
    """One link a consensus evidence record has to our theses: the thesis itself, or one of its predictions."""

    thesis_id: str
    statement: str
    catalyst_id: str | None
    outcome: str | None
    polarity: str


@dataclass(frozen=True)
class ConsensusEvidenceRow:
    """A record that SUPPORTS or CONTRADICTS the active market consensus, and its links to our theses."""

    id: str
    name: str
    date: str | None
    node_type: str
    kind: str | None
    side: str
    sentiment: str | None
    source: SourceCitation
    links: tuple[ConsensusEvidenceLink, ...]


@dataclass(frozen=True)
class CompanyOption:
    """A company the thesis form can name."""

    id: str
    name: str


@dataclass(frozen=True)
class HomeQuestion:
    """One question Home asks about a catalyst (questions.md 2 to 7). `subject` is the watched event (2, 3)
    or the predicted outcome (4 to 7), and `date` its by date or settle by. `event_id` is the linked event
    that raised it (4, 6, 7). The PM answers it on the thesis page."""

    number: int
    catalyst_id: str
    thesis_id: str
    statement: str
    company: str
    subject: str
    date: str
    polarity: str
    event_id: str | None = None


@dataclass(frozen=True)
class HomeEventGroup:
    """An event that raised questions, with the companies it is about."""

    event_id: str
    name: str
    event_type: str | None
    date: str | None
    companies: tuple[str, ...]
    questions: tuple[HomeQuestion, ...]


@dataclass(frozen=True)
class NewEvidenceTarget:
    """An Undecided thesis, or an outcome of one (`outcome`), that a New evidence record bears on."""

    thesis_id: str
    statement: str
    outcome: str | None
    polarity: str


@dataclass(frozen=True)
class RumorLink:
    """A record that backs (`supports`) or contradicts a rumor."""

    node_id: str
    name: str
    date: str | None
    side: str


@dataclass(frozen=True)
class NewEvidenceRow:
    """One record suggested as evidence in the last 30 days, with everything it bears on."""

    node_id: str
    name: str
    date: str
    node_type: str
    kind: str | None
    targets: tuple[NewEvidenceTarget, ...]
    rumor_links: tuple[RumorLink, ...] = ()


@dataclass(frozen=True)
class ComingUpRow:
    """A Waiting event's by date (`by_date`) or an occurred, Waiting prediction's settle by (`settle_by`)
    in the next 30 days. `text` is the event or the outcome."""

    catalyst_id: str
    thesis_id: str
    statement: str
    company: str
    date: str
    date_kind: str
    text: str
    polarity: str


def _text(value: Any) -> str | None:
    """Return a non-empty facet value as text, or None."""
    return str(value) if value else None


def _source_citation(facets: dict[str, Any], data_dir: Path | None) -> SourceCitation:
    src = facets.get("source")
    fp, label, exists = _resolve_source_fields(src, data_dir)
    src_map = src if isinstance(src, dict) else {}
    return SourceCitation(
        label=label,
        file=fp,
        exists=exists,
        author=_text(src_map.get("author")),
        kind=_text(src_map.get("kind")),
    )


def _sentiment_display(item: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    """Return (shown sentiment, impact note, overall sentiment) for an event or view row."""
    node_sent = item.get("facets", {}).get("sentiment")
    shown = item.get("effective_sentiment") or node_sent
    if item.get("sentiment_source") != "edge":
        return _text(shown), None, None
    if node_sent and node_sent != shown:
        return _text(shown), "overall", _text(node_sent)
    return _text(shown), "entity", None


def _event_rows(db: GraphStore, items: list[dict[str, Any]], data_dir: Path | None) -> list[EventRow]:
    marks = event_marks(db, [str(item["id"]) for item in items])
    return [replace(_event_row(item, data_dir), marks=marks.get(str(item["id"]), ())) for item in items]


def _event_row(item: dict[str, Any], data_dir: Path | None) -> EventRow:
    facets = item.get("facets", {})
    sentiment, note, overall = _sentiment_display(item)
    event_type = facets.get("event_type", "event")
    return EventRow(
        id=str(item["id"]),
        name=str(item.get("name", "")),
        summary=str(item.get("summary", "")),
        relation=str(item.get("relation", "")),
        date=str(facets.get("event_date", "-")),
        event_type=None if event_type is None else str(event_type),
        status=_text(facets.get("status")),
        sentiment=sentiment,
        impact_note=note,
        overall_sentiment=overall,
        source=_source_citation(facets, data_dir),
    )


def _view_row(item: dict[str, Any], data_dir: Path | None) -> ViewRow:
    facets = item.get("facets", {})
    sentiment, note, overall = _sentiment_display(item)
    view_type = facets.get("view_type", "view")
    return ViewRow(
        id=str(item["id"]),
        name=str(item.get("name", "")),
        summary=str(item.get("summary", "")),
        sentiment=sentiment,
        support_strength=_text(facets.get("support_strength")),
        view_type=None if view_type is None else str(view_type),
        as_of=_text(facets.get("as_of")),
        conviction=_text(facets.get("conviction")),
        impact_note=note,
        overall_sentiment=overall,
        source=_source_citation(facets, data_dir),
    )


def _observation_value(item: dict[str, Any]) -> str:
    """The stored number or range as printed, such as `USD 143,800,000,000` or `45%–46%`."""
    suffix = "" if item["currency"] else "%"
    ends = dict.fromkeys(f"{Decimal(str(item[end])).normalize():,f}{suffix}" for end in ("low", "high"))
    return " ".join(filter(None, (item["currency"], "–".join(ends))))


def _observation_row(item: dict[str, Any], data_dir: Path | None) -> ObservationRow:
    return ObservationRow(
        id=str(item["id"]), kind=str(item["kind"]), value=_observation_value(item), words=str(item["words"]),
        source=_source_citation({"source": {"file_path": item["file_path"]}}, data_dir),
    )


def _prediction_test(
    catalyst: dict[str, Any], observations: list[dict[str, Any]], data_dir: Path | None
) -> PredictionTest | None:
    """A catalyst's test with its company's matching actuals. A read-only older database has no test columns."""
    if catalyst.get("metric") is None:
        return None
    same = ("metric", "period_start", "period_end", "currency")
    threshold = catalyst["threshold"]
    return PredictionTest(
        metric=catalyst["metric"], period_start=catalyst["period_start"], period_end=catalyst["period_end"],
        operator=catalyst["operator"],
        threshold=_observation_value({"low": threshold, "high": threshold, "currency": catalyst["currency"]}),
        actuals=tuple(
            _observation_row(item, data_dir) for item in observations
            if item["kind"] == "actual" and all(item[key] == catalyst[key] for key in same)
        ),
    )


def _observation_groups(items: list[dict[str, Any]], data_dir: Path | None) -> list[ObservationGroup]:
    groups: dict[tuple[str, str, str], list[ObservationRow]] = {}
    for item in items:
        key = (str(item["metric"]), str(item["period_start"]), str(item["period_end"]))
        groups.setdefault(key, []).append(_observation_row(item, data_dir))
    return [ObservationGroup(*key, rows=tuple(rows)) for key, rows in groups.items()]


def _entity_header(entity: dict[str, Any], entity_type: str) -> EntityHeader:
    return EntityHeader(
        id=str(entity["id"]),
        name=str(entity.get("name", "")),
        summary=str(entity.get("summary", "")),
        aliases=tuple(str(a) for a in entity.get("aliases") or ()),
        ticker=_text(entity.get("facets", {}).get("ticker")),
        entity_type=entity_type,
    )


def _consensus_summary(cons: dict[str, Any], lang: str) -> ConsensusSummary:
    cf = cons.get("facets", {})
    extra_keys = [k for k in sorted(cf.keys()) if k not in CONSENSUS_CORE_KEYS]
    pillars = cf.get("pillars") or ()
    if not isinstance(pillars, (list, tuple)):
        pillars = (pillars,)
    return ConsensusSummary(
        name=str(cons.get("name", "")),
        summary=str(cons.get("summary", "")),
        sentiment=_text(cf.get("sentiment")),
        support_strength=_text(cf.get("support_strength")),
        conviction=_text(cf.get("conviction")),
        as_of=_text(cf.get("as_of")),
        pillars=tuple(str(p) for p in pillars),
        extra_facets=format_facet_pairs(cf, extra_keys, lang=lang),
    )


def _prior_consensus_row(cons: dict[str, Any]) -> PriorConsensusRow:
    cf = cons.get("facets", {})
    return PriorConsensusRow(
        sentiment=str(cf.get("sentiment", "unknown")),
        as_of=str(cf.get("as_of", "")),
        summary=str(cons.get("summary", "")),
    )


def _theme_link_row(thm: dict[str, Any]) -> ThemeLinkRow:
    edge_facets = thm.get("edge_facets")
    edge_sent = edge_facets.get("sentiment") if isinstance(edge_facets, dict) else None
    return ThemeLinkRow(
        id=str(thm["id"]),
        name=str(thm.get("name", "")),
        summary=str(thm.get("summary", "")),
        stage=_text(thm.get("facets", {}).get("stage")),
        relation=str(thm.get("relation", "")),
        direction=str(thm.get("direction", "")),
        exposure_sentiment=_text(thm.get("exposure_sentiment") or edge_sent),
        via=str(thm.get("via", "")),
    )


def _related_entity_row(rel: dict[str, Any]) -> RelatedEntityRow:
    links = rel.get("relationships") or [rel]
    entity_type = rel.get("facets", {}).get("entity_type", "entity")
    return RelatedEntityRow(
        id=str(rel["id"]),
        name=str(rel.get("name", "")),
        summary=str(rel.get("summary", "")),
        entity_type=None if entity_type is None else str(entity_type),
        relationships=tuple(
            RelationLink(relation=str(r.get("relation", "")), direction=str(r.get("direction", "")))
            for r in links
        ),
    )


def _theme_header(theme: dict[str, Any]) -> ThemeHeader:
    return ThemeHeader(
        id=str(theme["id"]),
        name=str(theme.get("name", "")),
        summary=str(theme.get("summary", "")),
        aliases=tuple(str(a) for a in theme.get("aliases") or ()),
    )


def _canonical_relation(db: GraphStore, relation: Any) -> str:
    match = db.registry.resolve_relation(str(relation))
    return match.canonical if match is not None else str(relation)


def _exposure_notes(
    db: GraphStore,
    theme_edges: list[dict[str, Any]],
    company_id: str,
    file_by_doc: dict[str, str],
    data_dir: Path | None,
) -> tuple[ExposureNote, ...]:
    """Return one stated exposure per source note, so disagreement between notes stays visible."""
    by_doc: dict[str | None, str | None] = {}
    for item in theme_edges:
        if (
            item["neighbor"]["id"] != company_id
            or is_synthesized_edge(item.get("facets"))
            or _canonical_relation(db, item["relation"]) != "EXPOSED_TO"
        ):
            continue
        doc_id = item.get("source_doc_id")
        by_doc[doc_id] = reconcile_sentiment(by_doc.get(doc_id), (item.get("facets") or {}).get("sentiment"))
    notes = [
        ExposureNote(
            sentiment=sentiment,
            source=_source_citation({"source": {"file_path": file_by_doc.get(doc_id or "", "")}}, data_dir),
        )
        for doc_id, sentiment in by_doc.items()
    ]
    return tuple(sorted(notes, key=lambda note: note.source.label or ""))


def _theme_evidence(
    db: GraphStore,
    row: dict[str, Any],
    edges_by_node: dict[str, list[dict[str, Any]]],
    marks: dict[str, tuple[EventMark, ...]],
) -> tuple[ThemeEvidenceItem, ...]:
    """Return each event or view linking this company to the theme, newest first."""
    company_id = row["company"]["id"]
    items: dict[str, ThemeEvidenceItem] = {}
    for link in row.get("links", ()):
        node_id = link.get("via_node_id")
        if not node_id or node_id in items:
            continue
        if node_id not in edges_by_node:
            edges_by_node[node_id] = db.get_incident_edges(node_id)
        edges = edges_by_node[node_id]
        sentiment = None
        for edge in edges:
            if (
                edge["neighbor"]["id"] == company_id
                and not is_synthesized_edge(edge.get("facets"))
                and _canonical_relation(db, edge["relation"]) == "RELATES_TO"
            ):
                sentiment = reconcile_sentiment(sentiment, (edge.get("facets") or {}).get("sentiment"))
        facets = link.get("facets") or {}
        items[node_id] = ThemeEvidenceItem(
            id=str(node_id),
            name=str(link.get("via", "")).partition(": ")[2],
            date=_text(facets.get("event_date") or facets.get("as_of")),
            sentiment=sentiment,
            marks=marks.get(node_id, ()),
        )
    return tuple(sorted(items.values(), key=lambda item: (item.date or "", item.name), reverse=True))


def _theme_company_rows(
    db: GraphStore,
    theme_id: str,
    rows: list[dict[str, Any]],
    data_dir: Path | None,
) -> list[ThemeCompanyRow]:
    """Map theme companies to rows, most-documented first."""
    theme_edges = db.get_incident_edges(theme_id)
    covered = db.claims.covered_company_ids(theme_id)
    file_by_doc = {entry["doc_id"]: path for path, entry in db.get_ingestion_log().items()}
    edges_by_node: dict[str, list[dict[str, Any]]] = {}
    marks = event_marks(db, {link["via_node_id"] for row in rows for link in row.get("links", ()) if link.get("via_node_id")})
    out: list[ThemeCompanyRow] = []
    for row in rows:
        exposure_link = next(
            (
                link
                for link in row.get("links", ())
                if link.get("via") == "direct" and link.get("relation") == "EXPOSED_TO"
            ),
            None,
        )
        out.append(
            ThemeCompanyRow(
                company=_entity_header(row["company"], "company"),
                is_exposed=exposure_link is not None,
                exposure=_text(exposure_link.get("exposure_sentiment")) if exposure_link else None,
                notes=(
                    _exposure_notes(db, theme_edges, row["company"]["id"], file_by_doc, data_dir)
                    if exposure_link
                    else ()
                ),
                evidence=_theme_evidence(db, row, edges_by_node, marks),
                suggested=row["company"]["id"] not in covered,
            )
        )
    out.sort(key=lambda r: (-len(r.notes), -len(r.evidence), r.company.name.casefold()))
    return out


def _record_date(node: Any) -> str | None:
    """An event's date, or a view's as-of date."""
    return _text(node.facets.get("event_date" if node.node_type == "event" else "as_of")) if node is not None else None


def _claim_nodes(db: GraphStore, theses: list[dict[str, Any]]) -> dict[str, Any]:
    """Every node these theses' catalysts and evidence name, by ID."""
    ids = {e["node_id"] for t in theses for row in (t, *t["catalysts"]) for e in row["evidence"]}
    ids |= {c["event_id"] for t in theses for c in t["catalysts"] if c["event_id"]}
    return {node.id: node for node in db.get_nodes(sorted(ids))}


def _evidence_rows(
    row: dict[str, Any], nodes: dict[str, Any], marks: dict[str, tuple[EventMark, ...]]
) -> tuple[EvidenceRow, ...]:
    """The evidence on one thesis or catalyst, with new links first."""
    agrees = AGREES.get(row.get("followed", ""))
    return tuple(
        EvidenceRow(
            node_id=e["node_id"], name=nodes[e["node_id"]].name if e["node_id"] in nodes else e["node_id"],
            date=_record_date(nodes.get(e["node_id"])), polarity=e["polarity"], basis=e["basis"],
            confirmable=e["basis"] == "suggested" and e["polarity"] == agrees, marks=marks.get(e["node_id"], ()),
        )
        for e in sorted(row["evidence"], key=lambda link: link["basis"] != "suggested")
    )


def _real_day() -> str:
    return datetime.now(UTC).date().isoformat()


def _catalyst_rows(
    thesis: dict[str, Any], nodes: dict[str, Any], marks: dict[str, tuple[EventMark, ...]], today: str
) -> list[CatalystRow]:
    """`today` decides `past_due` and `past_settle_by`: a date has passed on the day after it."""
    rows = []
    for c in thesis["catalysts"]:
        event = nodes.get(c["event_id"])
        rows.append(CatalystRow(
            **{key: c[key] for key in ("id", *CATALYST_FIELDS, "occurred", "followed", "event_id")},
            event_name=event.name if event is not None else c["event_id"], event_date=_record_date(event),
            past_due=c["occurred"] == "open" and c["by_date"] < today,
            past_settle_by=c["occurred"] == "occurred" and c["followed"] == "open" and c["settle_by"] < today,
            by_hand=c["followed"] != "open" and all(e["polarity"] != AGREES[c["followed"]] for e in c["evidence"]),
            evidence=_evidence_rows(c, nodes, marks), marks=marks.get(c["event_id"], ()),
        ))
    return rows


def _new_evidence(thesis: dict[str, Any]) -> tuple[str, ...]:
    """Which kinds of New evidence a settled thesis has, on itself."""
    if thesis["status"] == "open":
        return ()
    new = {e["polarity"] for e in thesis["evidence"] if e["basis"] == "suggested"}
    return tuple(polarity for polarity in AGREES.values() if polarity in new)


def _company_headers(db: GraphStore, company_ids: list[str]) -> dict[str, EntityHeader]:
    """Company headers by ID; a missing node shows its ID as its name."""
    nodes = {node.id: node for node in db.get_nodes(company_ids)}
    out = {}
    for company_id in company_ids:
        node = nodes.get(company_id)
        entity = {"id": company_id, "name": node.name if node else company_id,
                  "summary": node.summary if node else "", "aliases": node.aliases if node else [],
                  "facets": {"ticker": node.facets.get("ticker")} if node else {}}
        out[company_id] = _entity_header(entity, "company")
    return out


def _company_options(db: GraphStore) -> list[CompanyOption]:
    return sorted(
        (
            CompanyOption(id=node.id, name=node.name)
            for node in db.list_nodes(node_type="entity", limit=1000)
            if is_company_entity(str(node.facets.get("entity_type", "")))
        ),
        key=lambda option: option.name.casefold(),
    )


def _thesis_link_rows(db: GraphStore, theme_id: str, today: str) -> list[ThesisLinkRow]:
    theses = db.claims.list_theses(theme_id)
    nodes = _claim_nodes(db, theses)
    marks = event_marks(db, nodes)
    companies = _company_headers(db, [str(t["company_id"]) for t in theses])
    return [
        ThesisLinkRow(
            id=str(t["id"]), statement=str(t["statement"]), company_id=str(t["company_id"]),
            company=companies[str(t["company_id"])], sentiment=str(t["sentiment"]), status=str(t["status"]),
            reason=str(t["reason"]),
            new_evidence=_new_evidence(t), catalysts=tuple(_catalyst_rows(t, nodes, marks, today)),
        )
        for t in theses
    ]


_FLIP = {"supports": "contradicts", "contradicts": "supports"}
HOUSE_VIEW_ORDER = ("positive", "negative", "mixed", "neutral", None)


def _evidence_sides(thesis: dict[str, Any]) -> dict[str, set[str]]:
    """The distinct records for (`supports`) and against (`contradicts`) a thesis, from its own links and its
    predictions'. On a detracting prediction the sides flip."""
    sides: dict[str, set[str]] = {"supports": set(), "contradicts": set()}
    for row in (thesis, *thesis["catalysts"]):
        flip = row.get("polarity") == "detract"
        for e in row["evidence"]:
            sides[_FLIP[e["polarity"]] if flip else e["polarity"]].add(e["node_id"])
    return sides


def _record_sentiments(overview: dict[str, Any]) -> dict[str, str | None]:
    """The sentiment the page shows for each event and view row: the company edge's, then the record's."""
    return {str(item["id"]): item.get("effective_sentiment") for item in (*overview["events"], *overview["views"])}


def _house_view(
    theses: list[dict[str, Any]], nodes: dict[str, Any], sentiments: dict[str, str | None]
) -> list[HouseViewCount]:
    """Distinct records linked to theses that aren't rejected, counted once each by sentiment."""
    records = {e["node_id"] for t in theses if t["status"] != "reject" for row in (t, *t["catalysts"])
               for e in row["evidence"]}
    counts: dict[str | None, int] = {}
    for node_id in records:
        if node_id in sentiments:
            sentiment = sentiments[node_id]
        else:
            node = nodes.get(node_id)
            sentiment = resolve_item_sentiment(node.facets)[0] if node is not None else None
        counts[sentiment] = counts.get(sentiment, 0) + 1
    return [HouseViewCount(s, counts[s]) for s in HOUSE_VIEW_ORDER if s in counts]


def _consensus_evidence(
    db: GraphStore, consensus_id: str, theses: list[dict[str, Any]], sentiments: dict[str, str | None],
    data_dir: Path | None,
) -> list[ConsensusEvidenceRow]:
    """Every event and view that SUPPORTS or CONTRADICTS the consensus, except a `pm_view`, newest first and
    undated last, each with its links to our theses and predictions."""
    links: dict[str, list[ConsensusEvidenceLink]] = {}
    for t in theses:
        for row in (t, *t["catalysts"]):
            catalyst_id = None if row is t else str(row["id"])
            for e in row["evidence"]:
                links.setdefault(e["node_id"], []).append(ConsensusEvidenceLink(
                    thesis_id=str(t["id"]), statement=str(t["statement"]), catalyst_id=catalyst_id,
                    outcome=None if catalyst_id is None else str(row["outcome"]), polarity=str(e["polarity"]),
                ))
    rows: dict[tuple[str, str], ConsensusEvidenceRow] = {}
    for item in db.get_incident_edges(consensus_id):
        node, relation = item["neighbor"], item["relation"]
        facets = node["facets"]
        if (item["direction"] != "incoming" or relation not in ("SUPPORTS", "CONTRADICTS")
                or node["node_type"] not in ("event", "view") or facets.get("view_type") == "pm_view"):
            continue
        node_id = str(node["id"])
        is_event = node["node_type"] == "event"
        sentiment = sentiments[node_id] if node_id in sentiments else resolve_item_sentiment(facets)[0]
        rows[(node_id, relation)] = ConsensusEvidenceRow(
            id=node_id, name=str(node["name"]),
            date=_text(facets.get("event_date" if is_event else "as_of")),
            node_type=str(node["node_type"]), kind=_text(facets.get("event_type" if is_event else "view_type")),
            side=relation.lower(), sentiment=sentiment, source=_source_citation(facets, data_dir),
            links=tuple(links.get(node_id, ())),
        )
    out = sorted(rows.values(), key=lambda r: (r.date or "", r.name.casefold()), reverse=True)
    return [r for r in out if r.date] + [r for r in out if not r.date]


def _company_thesis_rows(
    db: GraphStore, theses: list[dict[str, Any]], nodes: dict[str, Any], today: str
) -> list[CompanyThesisRow]:
    marks = event_marks(db, nodes)
    theme_names = {node.id: node.name for node in db.get_nodes([str(t["theme_id"]) for t in theses])}
    return [
        CompanyThesisRow(
            thesis_id=str(t["id"]),
            statement=str(t["statement"]),
            sentiment=str(t["sentiment"]),
            status=str(t["status"]),
            reason=str(t["reason"]),
            theme_id=str(t["theme_id"]),
            theme_name=theme_names.get(str(t["theme_id"]), str(t["theme_id"])),
            new_evidence=_new_evidence(t), catalysts=tuple(_catalyst_rows(t, nodes, marks, today)),
            evidence_for=len(sides["supports"]), evidence_against=len(sides["contradicts"]),
            graded=sum(c["followed"] != "open" for c in t["catalysts"]), predictions=len(t["catalysts"]),
        )
        for t in theses
        for sides in (_evidence_sides(t),)
    ]


def _options(records: list[dict[str, Any]], skip: tuple[EvidenceRow, ...] = ()) -> tuple[RecordOption, ...]:
    linked = {row.node_id for row in skip}
    return tuple(RecordOption(id=r["id"], name=r["name"], date=r["date"]) for r in records if r["id"] not in linked)


def _with_actions(
    db: GraphStore, thesis: dict[str, Any], row: CatalystRow, catalyst: dict[str, Any], nodes: dict[str, Any]
) -> CatalystRow:
    """Add what the thesis page offers in this catalyst's state. The job checks every answer again."""
    claims, is_open = db.claims, thesis["status"] == "open"
    waiting = row.occurred == "open"
    ungraded = is_open and row.occurred == "occurred" and row.followed == "open"
    records = claims.target_records(thesis, catalyst)
    return replace(
        row,
        matches=_options(claims.match_events(thesis, catalyst)) if is_open and waiting else (),
        did_not_occur=is_open and row.past_due,
        grades=_options(records) if ungraded else (),
        grade_by_hand=ungraded and not row.evidence,
        grade_again=is_open and row.followed != "open" and any(
            e.basis == "suggested" and e.polarity != AGREES[row.followed] and e.node_id in nodes
            and nodes[e.node_id].node_type == "event" for e in row.evidence
        ),
        links=_options(records, row.evidence),
        removable=waiting,
    )


def build_thesis_context(
    db: GraphStore,
    thesis_id: str,
    *,
    data_dir: Path | None = None,
    lang: str = DEFAULT_LANGUAGE,
    today: str | None = None,
) -> dict[str, Any]:
    """Prepare a thesis page: the thesis, its one company, its own evidence, and its catalysts, with the
    actions each state allows.

    Raises KeyError when the thesis does not exist."""
    thesis = db.claims.get_thesis(thesis_id)
    if thesis is None:
        raise KeyError(thesis_id)
    theme = db.get_node(str(thesis["theme_id"]))
    theme_name = theme.name if theme is not None else str(thesis["theme_id"])
    company_id = str(thesis["company_id"])
    company = _company_headers(db, [company_id])[company_id]
    nodes = _claim_nodes(db, [thesis])
    marks = event_marks(db, nodes)
    evidence = _evidence_rows(thesis, nodes, marks)
    observations = db.list_observations(company_id)
    metrics, currencies = measurable(db.registry, db.get_node(company_id))
    return {
        "thesis": ThesisHeader(
            id=str(thesis["id"]), statement=str(thesis["statement"]),
            theme_id=str(thesis["theme_id"]), theme_name=theme_name,
            company_id=company_id, company=company, sentiment=str(thesis["sentiment"]),
            status=str(thesis["status"]), reason=str(thesis["reason"]),
            new_evidence=_new_evidence(thesis),
        ),
        "catalysts": [
            replace(_with_actions(db, thesis, row, catalyst, nodes),
                    test=_prediction_test(catalyst, observations, data_dir))
            for row, catalyst in zip(_catalyst_rows(thesis, nodes, marks, today or _real_day()), thesis["catalysts"], strict=True)
        ],
        "evidence": evidence,
        "test_choices": TestChoices(
            metrics=tuple((m.name, m.unit) for m in metrics), operators=OPERATORS, currencies=currencies,
        ) if metrics else None,
        "evidence_links": _options(db.claims.target_records(thesis), evidence),
        "page_context": translate(
            "page_context.thesis", lang=lang, statement=thesis["statement"], company=company.name, theme=theme_name,
        ),
    }


def build_entity_context(
    db: GraphStore,
    entity_id: str,
    *,
    data_dir: Path | None = None,
    lang: str = DEFAULT_LANGUAGE,
    today: str | None = None,
) -> dict[str, Any]:
    """Prepare dynamic facet-driven context for any entity (company, person, etc.)."""
    overview = db.get_entity_overview(entity_id)
    entity = overview["entity"]
    if entity["node_type"] != "entity":
        raise KeyError(f"Node {entity_id} is a {entity['node_type']}, not an entity")  # noqa: TRY003

    facets: dict[str, Any] = entity.get("facets", {})
    entity_type = str(facets.get("entity_type", "entity"))
    is_company = is_company_entity(entity_type)

    company_facets = format_facet_pairs(facets, COMPANY_FACET_KEYS, lang=lang)
    person_facets = format_facet_pairs(facets, PERSON_FACET_KEYS, lang=lang)

    consumed = {"entity_type", *COMPANY_FACET_KEYS, *PERSON_FACET_KEYS}
    extra_keys = [k for k in sorted(facets.keys()) if k not in consumed]
    extra_facets = format_facet_pairs(facets, extra_keys, lang=lang)

    cons_raw = overview["consensus"]
    consensus = _consensus_summary(cons_raw, lang) if cons_raw is not None else None

    events = sorted(
        overview["events"],
        key=lambda ev: str(ev.get("facets", {}).get("event_date", "") or ""),
        reverse=True,
    )
    views = sorted(
        overview["views"],
        key=lambda vw: str(vw.get("facets", {}).get("as_of", "") or ""),
        reverse=True,
    )
    theses = db.claims.company_theses(entity_id)
    claim_nodes = _claim_nodes(db, theses)
    sentiments = _record_sentiments(overview)

    return {
        "entity": _entity_header(entity, entity_type),
        "entity_type": entity_type,
        "is_company": is_company,
        "is_person": entity_type == "person" or bool(person_facets),
        "company_facets": company_facets,
        "person_facets": person_facets,
        "extra_facets": extra_facets,
        "consensus": consensus,
        "prior_consensuses": [_prior_consensus_row(c) for c in overview["prior_consensuses"]],
        "numbers": _observation_groups(db.list_observations(entity_id), data_dir),
        "events": _event_rows(db, events, data_dir),
        "views": [_view_row(vw, data_dir) for vw in views],
        "themes": [_theme_link_row(thm) for thm in overview["themes"]],
        "related_entities": [_related_entity_row(rel) for rel in overview["related_entities"]],
        "relationship_graph": relationship_graph_view(
            GraphQueries(db).relationship_graph(entity_id), data_dir=data_dir, lang=lang
        ) if is_company else None,
        "theses": _company_thesis_rows(db, theses, claim_nodes, today or _real_day()),
        "house_view": _house_view(theses, claim_nodes, sentiments),
        "consensus_evidence": _consensus_evidence(db, str(cons_raw["id"]), theses, sentiments, data_dir)
        if cons_raw is not None else [],
        "page_context": translate(
            "page_context.entity",
            lang=lang,
            name=entity["name"],
            entity_type=translate_enum("entity_type", entity_type, lang=lang),
        ),
    }


def build_theme_context(
    db: GraphStore,
    theme_id: str,
    *,
    data_dir: Path | None = None,
    company_id: str = "",
    lang: str = DEFAULT_LANGUAGE,
    today: str | None = None,
) -> dict[str, Any]:
    """Prepare context for an investment theme catalog page.

    `company_id` preselects a company in the thesis form (the suggested-candidate links)."""
    theme_data = db.find_theme_companies(theme_id)
    theme = theme_data["theme"]
    facets = theme.get("facets", {})
    extra_keys = [k for k in sorted(facets.keys()) if k != "stage"]

    events_by_id: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
    views_by_id: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
    for item in db.get_incident_edges(theme_id):
        nb = item["neighbor"]
        nid = str(nb["id"])
        # A synthesized edge (consensus evidence) doesn't make its neighbor about the theme.
        if is_synthesized_edge(item.get("facets")):
            continue
        rel = str(item["relation"])
        edge_facets = item.get("facets") or {}
        eff_sent, sent_src = resolve_item_sentiment(nb.get("facets", {}), edge_facets)
        rank = (
            1 if edge_facets.get("sentiment") else 0,
            1 if rel in ("SUPPORTS", "CONTRADICTS", "RELATES_TO") else 0,
        )
        entry = {
            **nb,
            "relation": item["relation"],
            "direction": item["direction"],
            "edge_facets": edge_facets,
            "effective_sentiment": eff_sent,
            "sentiment_source": sent_src,
        }
        if nb["node_type"] == "event":
            if nid not in events_by_id or rank > events_by_id[nid][0]:
                events_by_id[nid] = (rank, entry)
        elif nb["node_type"] == "view":
            if nid not in views_by_id or rank > views_by_id[nid][0]:
                views_by_id[nid] = (rank, entry)

    events = _event_rows(db, [pair[1] for pair in events_by_id.values()], data_dir)
    views = [_view_row(pair[1], data_dir) for pair in views_by_id.values()]
    company_rows = _theme_company_rows(db, theme_id, theme_data["companies"], data_dir)
    options = _company_options(db)

    return {
        "theme": _theme_header(theme),
        "stage": facets.get("stage", ""),
        "extra_facets": format_facet_pairs(facets, extra_keys, lang=lang),
        "theses": _thesis_link_rows(db, theme_id, today or _real_day()),
        "company_options": options,
        "selected_company": company_id if any(option.id == company_id for option in options) else "",
        "exposed_companies": [row for row in company_rows if row.is_exposed],
        "mentioned_companies": [row for row in company_rows if not row.is_exposed],
        "events": events,
        "views": views,
        "page_context": translate(
            "page_context.theme",
            lang=lang,
            name=theme["name"],
        ),
    }


# --- Home: Needs review, New evidence and Coming up

HOME_WINDOW_DAYS = 30


def _new_events(row: CatalystRow, nodes: dict[str, Any]) -> list[EvidenceRow]:
    """The catalyst's New (`suggested`) links to an event."""
    return [e for e in row.evidence
            if e.basis == "suggested" and e.node_id in nodes and nodes[e.node_id].node_type == "event"]


def _home_questions(row: CatalystRow, nodes: dict[str, Any]) -> tuple[tuple[int, str | None], ...]:
    """The questions one catalyst of an Undecided thesis raises, as (questions.md number, raising event ID),
    read from the fields the thesis page offers their answers from (`_with_actions`)."""
    if row.did_not_occur:
        return ((2 if row.matches else 3, None),)
    if row.occurred == "occurred" and row.followed == "open":
        if new := _new_events(row, nodes):
            return tuple((4, e.node_id) for e in new)
        return ((5, None),) if row.past_settle_by else ()
    if row.grade_again:
        number = 6 if row.followed == "followed" else 7
        return tuple((number, e.node_id) for e in _new_events(row, nodes) if e.polarity != AGREES[row.followed])
    return ()


def _home_claims(db: GraphStore, company_ids: list[str], today: str) -> dict[str, Any]:
    """Home's three sections over the Undecided theses of these companies, as of `today`."""
    theses = db.claims.open_theses(company_ids) if company_ids else []
    nodes = _claim_nodes(db, theses)
    companies = _company_headers(db, sorted({str(t["company_id"]) for t in theses}))
    day = date.fromisoformat(today)
    since = (day - timedelta(days=HOME_WINDOW_DAYS)).isoformat()
    until = (day + timedelta(days=HOME_WINDOW_DAYS)).isoformat()

    by_event: dict[str, list[HomeQuestion]] = {}
    dated: list[HomeQuestion] = []
    evidence: dict[str, list[NewEvidenceTarget]] = {}
    coming: list[ComingUpRow] = []
    for t in theses:
        thesis_id, statement = str(t["id"]), str(t["statement"])
        company = companies[str(t["company_id"])].name
        asked: set[str] = set()
        for row, catalyst in zip(_catalyst_rows(t, nodes, {}, today), t["catalysts"], strict=True):
            row = _with_actions(db, t, row, catalyst, nodes)
            for number, event_id in _home_questions(row, nodes):
                asked.add(row.id)
                subject, when = (row.event, row.by_date) if number in (2, 3) else (row.outcome, row.settle_by)
                question = HomeQuestion(number=number, catalyst_id=row.id, thesis_id=thesis_id, statement=statement,
                                        company=company, subject=subject, date=when, polarity=row.polarity,
                                        event_id=event_id)
                (by_event.setdefault(event_id, []) if event_id else dated).append(question)
            if row.occurred == "open" and today <= row.by_date <= until:
                coming.append(ComingUpRow(row.id, thesis_id, statement, company, row.by_date, "by_date", row.event,
                                          row.polarity))
            elif row.occurred == "occurred" and row.followed == "open" and today <= row.settle_by <= until:
                coming.append(ComingUpRow(row.id, thesis_id, statement, company, row.settle_by, "settle_by",
                                          row.outcome, row.polarity))
        for row in (t, *t["catalysts"]):
            outcome = None if row is t else str(row["outcome"])
            if row is not t and row["id"] in asked:
                continue
            for e in row["evidence"]:
                record_day = _record_date(nodes.get(e["node_id"]))
                if e["basis"] == "suggested" and record_day and since <= record_day <= today:
                    evidence.setdefault(e["node_id"], []).append(
                        NewEvidenceTarget(thesis_id, statement, outcome, str(e["polarity"])))

    about = sorted(db.claims.about_pairs(by_event))
    names = _company_headers(db, sorted({company_id for _, company_id in about}))
    groups = []
    for event_id, questions in by_event.items():
        node = nodes[event_id]
        groups.append(HomeEventGroup(
            event_id=event_id, name=node.name, event_type=_text(node.facets.get("event_type")),
            date=_record_date(node), companies=tuple(names[c].name for e, c in about if e == event_id),
            questions=tuple(questions),
        ))
    groups.sort(key=lambda g: (g.date or "", g.name), reverse=True)
    dated.sort(key=lambda q: (q.date, q.number, q.statement))

    rows = [_new_evidence_row(db, nodes[node_id], targets) for node_id, targets in evidence.items()]
    rows.sort(key=lambda r: (r.date, r.name), reverse=True)
    coming.sort(key=lambda r: (r.date, r.company, r.text))
    return {
        "question_count": sum(len(g.questions) for g in groups) + len(dated),
        "question_groups": groups,
        "date_questions": dated,
        "new_evidence": rows,
        "coming_up": coming,
    }


def _new_evidence_row(db: GraphStore, node: Any, targets: list[NewEvidenceTarget]) -> NewEvidenceRow:
    is_event = node.node_type == "event"
    kind = _text(node.facets.get("event_type" if is_event else "view_type"))
    rumor_links = []
    if kind == "rumor":
        for item in db.get_incident_edges(node.id):
            neighbor, relation = item["neighbor"], item["relation"]
            if item["direction"] == "incoming" and relation in ("SUPPORTS", "CONTRADICTS"):
                rumor_links.append(RumorLink(
                    node_id=str(neighbor["id"]), name=str(neighbor["name"]),
                    date=_text(neighbor["facets"].get("event_date" if neighbor["node_type"] == "event" else "as_of")),
                    side=relation.lower(),
                ))
    return NewEvidenceRow(
        node_id=node.id, name=node.name, date=str(_record_date(node)), node_type=node.node_type, kind=kind,
        targets=tuple(targets), rumor_links=tuple(sorted(rumor_links, key=lambda r: (r.side, r.date or "", r.name))),
    )

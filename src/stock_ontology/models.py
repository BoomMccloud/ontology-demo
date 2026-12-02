"""Core 4-node ontology models, unified edge model, and Gemini structured-output schemas."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, get_args

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationError,
    ValidatorFunctionWrapHandler,
    WrapValidator,
    field_validator,
    model_validator,
)

from stock_ontology.dates import is_iso_day, is_whole_months
from stock_ontology.types import Period

from stock_ontology.vocab import (
    CONVICTION,
    ENTITY_TYPE,
    EVENT_STATUS,
    EVENT_TYPE,
    EXTRACTED_VIEW_TYPES,
    SENTIMENT,
    STAGE,
    STANCE,
    SUPPORT_STRENGTH,
    VALID_SENTIMENTS,  # noqa: F401  (re-exported for callers)
    VIEW_TYPE,
    Conviction,
    EntityType,
    EventStatus,
    EventType,
    Sentiment,
    Stage,
    Stance,
    SupportStrength,
    Vocabulary,
    ViewType,
    fold_cautious_conviction,
    normalize_sentiment,
)

logger = logging.getLogger(__name__)

NodeType = Literal["entity", "event", "view", "theme"]
SentimentSource = Literal["edge", "node", "stance"]
ObservationKind = Literal["actual", "guidance", "street_estimate"]
STANCE_TO_SENTIMENT: dict[str, Sentiment] = {
    "bullish": "positive",
    "bearish": "negative",
    "neutral": "neutral",
}


def derive_sentiment_from_stance(stance: Any) -> Sentiment | None:
    """Map a view stance string onto a canonical Sentiment, or None if unrecognized."""
    if not isinstance(stance, str):
        return None
    canonical = STANCE.coerce(stance)
    return STANCE_TO_SENTIMENT.get(canonical) if canonical is not None else None


def resolve_item_sentiment(
    node_facets: dict[str, Any],
    edge_facets: dict[str, Any] | None = None,
) -> tuple[Sentiment | None, SentimentSource | None]:
    """Resolve effective sentiment using edge override -> node sentiment -> view stance fallback."""
    if edge_facets:
        edge_sent = normalize_sentiment(edge_facets.get("sentiment"))
        if edge_sent is not None:
            return edge_sent, "edge"

    node_sent = normalize_sentiment(node_facets.get("sentiment"))
    if node_sent is not None:
        return node_sent, "node"

    stance_sent = derive_sentiment_from_stance(node_facets.get("stance"))
    if stance_sent is not None:
        return stance_sent, "stance"

    return None, None


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Node(BaseModel):
    """Canonical graph node across all 4 ontology types (entity, event, view, theme)."""

    id: str
    node_type: NodeType
    name: str
    summary: str
    aliases: list[str] = Field(default_factory=list)
    facets: dict[str, Any] = Field(default_factory=dict)
    source_doc_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class Edge(BaseModel):
    """Unified directed typed relationship between two ontology nodes."""

    id: str
    from_id: str
    to_id: str
    relation: str
    facets: dict[str, Any] = Field(default_factory=dict)
    source_doc_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class Observation(BaseModel):
    """One note putting one value on one metric, for one company and period. Not a node."""

    id: str
    company_id: str
    source_doc_id: str
    metric: str
    kind: ObservationKind
    period: Period
    low: float
    high: float
    currency: str | None
    words: str
    as_of: str | None

    @model_validator(mode="before")
    @classmethod
    def _period_from_columns(cls, data: Any) -> Any:
        """Read a stored row: its `period_start` and `period_end` columns are the two ends of its `period`."""
        if isinstance(data, dict) and "period" not in data and {"period_start", "period_end"} & set(data):
            data = {k: v for k, v in data.items() if k not in ("period_start", "period_end")} | {
                "period": {"start": data.get("period_start"), "end": data.get("period_end")}
            }
        return data

    def row(self) -> dict[str, Any]:
        """The stored row: the period as its `period_start` and `period_end` columns."""
        row = self.model_dump(exclude={"period"})
        return row | {"period_start": self.period.start.root, "period_end": self.period.end.root}

    @field_validator("period")
    @classmethod
    def _whole_months(cls, period: Period) -> Period:
        """A number's period is whole months, written as their first and last days."""
        start, end = period.start.root, period.end.root
        if not (is_iso_day(start) and is_iso_day(end) and is_whole_months(start, end)):
            raise ValueError("an observation's period is whole months, from a first day to a last day")
        return period


# ---------------------------------------------------------------------------
# Gemini Structured-Output Schemas (uses list[FacetKV] instead of open dicts)
# ---------------------------------------------------------------------------


class FacetKV(BaseModel):
    """Key-value facet pair compatible with Gemini structured JSON schemas."""

    key: str = Field(description="Snake_case facet key, e.g., ticker, sector, author, speaker_role.")
    value: str = Field(
        description="Plain string value, or JSON-encoded list/boolean/number when structured."
    )


def facets_list_to_dict(items: list[FacetKV]) -> dict[str, Any]:
    """Convert a list of FacetKV items into a Python dictionary with light type coercion."""
    result: dict[str, Any] = {}
    for item in items:
        key = item.key.strip()
        if not key:
            continue
        raw = item.value.strip()
        parsed: Any = item.value
        if raw in ("true", "false"):
            parsed = raw == "true"
        elif raw and (raw[0] in "[{" or _looks_numeric_json(raw)):
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = item.value
        result[key] = parsed
    return result


def _looks_numeric_json(raw: str) -> bool:
    """Return True if raw string appears to be a JSON integer or float."""
    if raw[0] not in "-0123456789":
        return False
    try:
        float(raw)
    except ValueError:
        return False
    else:
        # Preserve identifiers like "005930" as strings.
        if len(raw) > 1 and raw[0] == "0" and raw[1].isdigit():
            return False
        if len(raw) > 2 and raw.startswith("-0") and raw[2].isdigit():
            return False
        return True


def _ingest_coercer(vocab: Vocabulary) -> BeforeValidator:
    """Pydantic before-validator: canonical member, else the vocabulary's ingest fallback."""
    return BeforeValidator(vocab.coerce_or_fallback)


def _choices(members: tuple[str, ...]) -> str:
    return " | ".join(members)


# Required subtypes (registry `facet_schema`): an out-of-vocabulary value becomes None instead of
# the fallback, and the default applies only when the field is omitted. Under a registry that
# requires the facet, the pipeline treats either as missing and regenerates the extraction.
CoercedEntityType = Annotated[EntityType | None, BeforeValidator(ENTITY_TYPE.coerce)]
CoercedEventType = Annotated[EventType | None, BeforeValidator(EVENT_TYPE.coerce)]
CoercedEventStatus = Annotated[EventStatus, _ingest_coercer(EVENT_STATUS)]
CoercedViewType = Annotated[ViewType | None, BeforeValidator(VIEW_TYPE.coerce)]
CoercedStance = Annotated[Stance, _ingest_coercer(STANCE)]
CoercedSupportStrength = Annotated[SupportStrength, _ingest_coercer(SUPPORT_STRENGTH)]
CoercedConviction = Annotated[Conviction, _ingest_coercer(CONVICTION)]
CoercedStage = Annotated[Stage | None, BeforeValidator(STAGE.coerce)]
# An unknown sentiment is treated as missing, so `resolve_item_sentiment` precedence applies.
CoercedSentiment = Annotated[Sentiment | None, BeforeValidator(SENTIMENT.coerce)]


def _sent_as_required(*fields: str, nullable: tuple[str, ...] = ()) -> ConfigDict:
    """Make `fields` required in the JSON schema a model is sent, with no default and no null, and
    `nullable` ones required with null allowed, so a model states that it has no value. Python still
    accepts an answer without them, so the pipeline can regenerate it rather than lose the note."""
    def require(schema: dict[str, Any]) -> None:
        for field in (*fields, *nullable):
            prop = schema["properties"][field]
            prop.pop("default", None)
            if field in nullable:
                continue
            options = [option for option in prop.get("anyOf", []) if option.get("type") != "null"]
            if len(options) == 1:
                del prop["anyOf"]
                prop.update(options[0])
        schema["required"] = [
            *schema.get("required", []), *(f for f in (*fields, *nullable) if f not in schema.get("required", [])),
        ]

    return ConfigDict(json_schema_extra=require)


class ExtractedEntity(BaseModel):
    """Entity extracted from a research note or article."""

    model_config = _sent_as_required("entity_type")

    temp_id: str = Field(description="Temporary ID unique within this extraction, e.g. 'e1'.")
    name: str = Field(description="Canonical entity name, e.g. 'NVIDIA' or 'Jane Doe'.")
    summary: str = Field(description="Concise description of the entity in context.")
    aliases: list[str] = Field(default_factory=list, description="Alternative names, tickers, acronyms.")
    entity_type: CoercedEntityType = Field(
        default="company",
        description=f"Entity subtype: {_choices(ENTITY_TYPE.members)}.",
    )
    facets: list[FacetKV] = Field(
        default_factory=list,
        description="Dynamic facets such as ticker, sector, role, credibility, organization.",
    )


def _period_or_raw(value: Any, handler: ValidatorFunctionWrapHandler) -> Any:
    """The extracted `Period`, or the answer as given when it is not one, so the registry's `period` facet
    check refuses it: the pipeline then regenerates, and drops it after the last try, keeping the note."""
    try:
        return handler(value)
    except ValidationError:
        return value


_ExtractedPeriod = Annotated[Period | None, WrapValidator(_period_or_raw)]


class ExtractedEvent(BaseModel):
    """Event (fact, news, earnings, catalyst, or meeting) extracted from a document."""

    model_config = _sent_as_required("event_type", nullable=("event_date",))

    temp_id: str = Field(description="Temporary ID unique within this extraction, e.g. 'ev1'.")
    name: str = Field(description="Short title of the event or factual observation.")
    summary: str = Field(description="Detailed unstructured description of what happened or was observed.")
    event_type: CoercedEventType = Field(
        default="fact",
        description=f"Event subtype: {_choices(EVENT_TYPE.members)}.",
    )
    event_date: str | None = Field(
        default=None,
        description="ISO date YYYY-MM-DD the event happened, was released, or is expected. Null when the document "
        "gives no exact day.",
    )
    period: _ExtractedPeriod = Field(
        default=None,
        description="The fiscal period an earnings event's results cover: its first and last dates, each written "
        "YYYY, YYYY-MM or YYYY-MM-DD as the document states it. Null when not known.",
    )
    status: CoercedEventStatus = Field(
        default="occurred",
        description=f"Status: {_choices(EVENT_STATUS.members)}.",
    )
    sentiment: CoercedSentiment = Field(
        default="neutral",
        description=(
            f"Directional polarity for the primary subject: {_choices(SENTIMENT.members)}. "
            "Use 'mixed' when an event helps one company and hurts another "
            "(and put per-company overrides on ABOUT edges)."
        ),
    )
    facets: list[FacetKV] = Field(
        default_factory=list,
        description="Dynamic facets including optional source_kind, author, title, materiality.",
    )


class ExtractedView(BaseModel):
    """Subjective view (rumor, analyst report, PM view) extracted from a document."""

    model_config = _sent_as_required("view_type", nullable=("as_of",))

    temp_id: str = Field(description="Temporary ID unique within this extraction, e.g. 'v1'.")
    name: str = Field(description="Short title summarizing the thesis, rumor, or opinion.")
    summary: str = Field(description="Full statement of the view and its supporting reasoning.")
    view_type: CoercedViewType = Field(
        default="analyst_report",
        description=f"Subtype: {_choices(EXTRACTED_VIEW_TYPES)} (never 'consensus').",
    )
    stance: CoercedStance = Field(
        default="neutral",
        description=f"Directional stance: {_choices(STANCE.members)}.",
    )
    sentiment: CoercedSentiment = Field(
        default=None,
        description=(
            f"Directional polarity: {_choices(SENTIMENT.members)}. "
            "Consistent with stance; if omitted, derived from stance."
        ),
    )
    support_strength: CoercedSupportStrength = Field(
        default="moderate",
        description=f"Evidence strength: {_choices(SUPPORT_STRENGTH.members)}.",
    )
    conviction: CoercedConviction = Field(
        default="medium",
        description=f"Speaker or author conviction: {_choices(CONVICTION.members)}.",
    )
    as_of: str | None = Field(
        default=None,
        description="ISO date YYYY-MM-DD when the view was stated. Null when the document gives no exact day.",
    )
    facets: list[FacetKV] = Field(
        default_factory=list,
        description="Dynamic facets including optional author, speaker_role, source_kind, horizon.",
    )


    @model_validator(mode="before")
    @classmethod
    def _fold_cautious(cls, data: Any) -> Any:
        return fold_cautious_conviction(data)


class ExtractedTheme(BaseModel):
    """Meta-narrative or investment thesis extracted from a document."""

    model_config = _sent_as_required("stage")

    temp_id: str = Field(description="Temporary ID unique within this extraction, e.g. 't1'.")
    name: str = Field(description="Canonical theme title, e.g. 'AI Data Center Power Bottleneck'.")
    summary: str = Field(description="Description of the macro/secular narrative or thesis.")
    aliases: list[str] = Field(default_factory=list, description="Alternative phrasings of this theme.")
    stage: CoercedStage = Field(
        default="accelerating",
        description=f"Lifecycle stage: {_choices(STAGE.members)}.",
    )
    facets: list[FacetKV] = Field(default_factory=list)


class ExtractedEdge(BaseModel):
    """Directed relationship connecting extracted or existing nodes."""

    from_ref: str = Field(description="Existing node ID from catalog OR a temp_id from this extraction.")
    to_ref: str = Field(description="Existing node ID from catalog OR a temp_id from this extraction.")
    relation: str = Field(
        description=(
            "Uppercase canonical relation name (`from_ref -> to_ref`): "
            "BUY (buyer -> seller), COMPETE (company <-> company), OWNS (parent -> child), "
            "WORKS_AT (person -> company/institution), EXPOSED_TO (entity -> theme with sentiment facet), "
            "ABOUT, AUTHORED_BY, SUPPORTS, CONTRADICTS, RELATES_TO (event/view -> theme)."
        )
    )
    facets: list[FacetKV] = Field(
        default_factory=list,
        description=(
            "Optional edge facets such as rationale, confidence, order, as_of, "
            f"or sentiment ({'|'.join(SENTIMENT.members)} on EXPOSED_TO entity->theme edges "
            "and on ABOUT edges when a multi-company event/view impacts entities differently)."
        ),
    )


def _string_or_none(value: Any) -> Any:
    return value if isinstance(value, str) else None


def _number_or_none(value: Any) -> Any:
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _readable_observations(value: Any) -> Any:
    """Keep an answer whose `observations` holds an unreadable item, without that item."""
    items = value if isinstance(value, list) else []
    kept = [item for item in items if isinstance(item, (dict, BaseModel))]
    if len(kept) != len(items) or value is not items:
        logger.warning("Dropping unreadable extracted observations")
    return kept


_ReadString = Annotated[str | None, BeforeValidator(_string_or_none)]
_ReadNumber = Annotated[float | None, BeforeValidator(_number_or_none)]


class ExtractedObservation(BaseModel):
    """A number the document states for a listed metric. A bad value reads as None, so the pipeline refuses
    this number and keeps the rest of the answer."""

    model_config = _sent_as_required(
        "metric", "company_ref", "kind", "period", "low", "high", "words", nullable=("currency", "as_of"),
    )

    metric: _ReadString = Field(default=None, description="Exact name of a metric listed in the catalog.")
    company_ref: _ReadString = Field(
        default=None, description="Existing company ID from catalog OR a company's temp_id from this extraction."
    )
    kind: Annotated[
        ObservationKind | None,
        BeforeValidator(lambda value: value if value in get_args(ObservationKind) else None),
    ] = Field(default=None, description=f"Kind of number: {_choices(get_args(ObservationKind))}.")
    period: _ReadString = Field(
        default=None, description="Period the number is for: `FY2027`, `FY2027 Q1`, `2026-11` or `2026-10/2026-12`."
    )
    low: _ReadNumber = Field(default=None, description="The number, or the low end of a range, in whole units or percent points.")
    high: _ReadNumber = Field(default=None, description="The high end of a range, or the same number as `low`.")
    currency: _ReadString = Field(
        default=None, description="3-letter code of the currency the document states. Null for a plain `$` or none."
    )
    as_of: _ReadString = Field(
        default=None, description="ISO date YYYY-MM-DD the number was stated as of. Null when the document gives no exact day."
    )
    words: _ReadString = Field(
        default=None, description="Shortest passage, copied verbatim from the document, that states the number."
    )


ExtractedObservations = Annotated[list[ExtractedObservation], BeforeValidator(_readable_observations)]


class ExtractionResult(BaseModel):
    """Full structured extraction output for a single unstructured document."""

    model_config = _sent_as_required("observations", nullable=("published_text",))

    entities: list[ExtractedEntity] = Field(default_factory=list)
    events: list[ExtractedEvent] = Field(default_factory=list)
    views: list[ExtractedView] = Field(default_factory=list)
    themes: list[ExtractedTheme] = Field(default_factory=list)
    edges: list[ExtractedEdge] = Field(default_factory=list)
    observations: ExtractedObservations = Field(default_factory=list)
    published_text: str | None = Field(
        default=None,
        description="Shortest passage, copied verbatim from the document with its label, that gives the exact day the "
        "document itself was published. Null when there is none or unsure.",
    )


class EntityStageResult(BaseModel):
    """Extraction run 1: the note's entities and themes, and the edges between them."""

    entities: list[ExtractedEntity] = Field(default_factory=list)
    themes: list[ExtractedTheme] = Field(default_factory=list)
    edges: list[ExtractedEdge] = Field(default_factory=list)


class EventStageResult(BaseModel):
    """Extraction run 2: the note's events and their edges to resolved nodes, its numbers for listed metrics, and
    the passage that dates it."""

    model_config = _sent_as_required("observations", nullable=("published_text",))

    events: list[ExtractedEvent] = Field(default_factory=list)
    edges: list[ExtractedEdge] = Field(default_factory=list)
    observations: ExtractedObservations = Field(default_factory=list)
    published_text: str | None = Field(
        default=None,
        description="Shortest passage, copied verbatim from the document with its label, that gives the exact day the "
        "document itself was published. Null when there is none or unsure.",
    )


class ViewStageResult(BaseModel):
    """Extraction run 3: the note's views and their edges to resolved nodes."""

    views: list[ExtractedView] = Field(default_factory=list)
    edges: list[ExtractedEdge] = Field(default_factory=list)


class ConsensusSynthesis(BaseModel):
    """Pipeline-synthesized market consensus view for a single company entity."""

    stance: CoercedStance = Field(description=f"Market stance: {_choices(STANCE.members)}.")
    support_strength: CoercedSupportStrength = Field(
        description=f"Overall evidence strength: {_choices(SUPPORT_STRENGTH.members)}."
    )
    conviction: CoercedConviction = Field(
        description=f"Overall conviction: {_choices(CONVICTION.members)}."
    )
    summary: str = Field(description="Concise synthesis of the current market consensus and key tension points.")
    pillars: list[str] = Field(
        default_factory=list,
        description="Key falsifiable assumptions underpinning the consensus.",
    )
    supporting_node_ids: list[str] = Field(
        default_factory=list,
        description="IDs of existing event/view/theme nodes that support this consensus.",
    )
    contradicting_node_ids: list[str] = Field(
        default_factory=list,
        description="IDs of existing event/view/theme nodes that challenge or risk this consensus.",
    )
    facets: list[FacetKV] = Field(
        default_factory=list,
        description="Optional extra facets such as key_risks, target_horizon, catalysts_to_watch.",
    )

    @model_validator(mode="before")
    @classmethod
    def _fold_cautious(cls, data: Any) -> Any:
        return fold_cautious_conviction(data)


class EvidenceSuggestion(BaseModel):
    """One record suggested as evidence on a thesis, or on one of its catalysts' outcomes."""

    thesis_id: str
    catalyst_id: str | None = None
    node_id: str
    polarity: Literal["supports", "contradicts"]


class EvidenceSuggestions(BaseModel):
    """The evidence a model suggests from a note's records."""

    links: list[EvidenceSuggestion] = Field(default_factory=list)


class ThesisEvidenceAnswer(BaseModel):
    """One record that bears on a thesis's statement."""

    thesis_id: str = Field(description="ID of an offered thesis. Only cite IDs present in the input.")
    record_id: str = Field(description="One of that thesis's `record_ids`.")
    polarity: Literal["supports", "contradicts"] = Field(
        description="supports: the record is evidence that the thesis's statement holds. contradicts: that it does not."
    )


class OutcomeEvidenceAnswer(BaseModel):
    """One record that bears on a catalyst's outcome."""

    catalyst_id: str = Field(description="ID of an offered catalyst. Only cite IDs present in the input.")
    record_id: str = Field(description="One of that catalyst's `record_ids`.")
    polarity: Literal["supports", "contradicts"] = Field(
        description="supports: the record is evidence that the outcome came true. contradicts: that it did not."
    )


class EvidenceAnswer(BaseModel):
    """The answer format a model is sent: each kind of link has its own list, so it can't name an
    outcome with another thesis or leave its target out."""

    model_config = _sent_as_required("thesis_links", "outcome_links")

    thesis_links: list[ThesisEvidenceAnswer] = Field(default_factory=list)
    outcome_links: list[OutcomeEvidenceAnswer] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _keep_readable_links(cls, data: Any) -> Any:
        """Not every provider enforces the schema: drop an unreadable link and keep the rest. An answer
        with neither list, or with links and none readable, is refused so the call is retried."""
        if not isinstance(data, dict):
            return data
        kinds: dict[str, type[BaseModel]] = {"thesis_links": ThesisEvidenceAnswer, "outcome_links": OutcomeEvidenceAnswer}
        if not any(isinstance(data.get(name), list) for name in kinds):
            raise ValueError("The answer has no thesis_links or outcome_links list.")  # noqa: TRY003
        kept: dict[str, list[Any]] = {}
        dropped = 0
        for name, kind in kinds.items():
            kept[name] = []
            for item in data.get(name) or []:
                try:
                    kept[name].append(kind.model_validate(item))
                except ValidationError as exc:
                    dropped += 1
                    logger.warning("Dropped an unreadable link from %s: %s", name, exc)
        if dropped and not any(kept.values()):
            raise ValueError("None of the answer's links could be read.")  # noqa: TRY003
        return kept

    def suggestions(self, theses: list[dict[str, Any]]) -> EvidenceSuggestions:
        """The links, each outcome's under the offered thesis it belongs to; one that was not offered is
        dropped with a warning."""
        thesis_of = {str(c["id"]): str(t["id"]) for t in theses for c in t["catalysts"]}
        links = [EvidenceSuggestion(thesis_id=link.thesis_id, node_id=link.record_id, polarity=link.polarity)
                 for link in self.thesis_links]
        for link in self.outcome_links:
            if link.catalyst_id not in thesis_of:
                logger.warning("Dropped a suggested link to a catalyst that was not offered: %s", link.catalyst_id)
                continue
            links.append(EvidenceSuggestion(
                thesis_id=thesis_of[link.catalyst_id], catalyst_id=link.catalyst_id, node_id=link.record_id,
                polarity=link.polarity,
            ))
        return EvidenceSuggestions(links=links)

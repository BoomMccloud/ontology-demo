"""Official ontology registry models, normalization, resolution, and suggestion sync."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_serializer, model_validator

if TYPE_CHECKING:
    from stock_ontology.models import Node

from stock_ontology.vocab import (
    ENTITY_TYPE,
    METADATA_MAX_LENGTH,
    coerce_facet_value,
    facet_schema_problems,
    facet_schema_spec,
    facet_vocabularies_spec,
    facet_vocabulary_differences,
)

SuggestionStatus = Literal["pending", "approved", "aliased", "rejected"]


class FacetSchemaError(ValueError):
    """A node or edge breaks the registry: a required facet is missing, a facet breaks its kind or
    vocabulary, `name` or `summary` is longer than declared, or an edge's relation is not mapped."""


class EdgeRuleError(ValueError):
    """A relationship correction the registry rejects. `code` is `invalid` or `conflict`; `key` names
    the locale string the web layer shows."""

    def __init__(self, code: str, message: str, key: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.key = key


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def normalize_relation_name(raw: str) -> str:
    """Normalize an edge relation name to canonical UPPER_SNAKE_CASE."""
    cleaned = raw.strip().upper().replace(" ", "_").replace("-", "_")
    return re.sub(r"_+", "_", cleaned).strip("_")


# `SUPERSEDES` is one relation with two meanings, told apart by its endpoint type (both ends always share it):
# view -> view is a consensus succession, written by synthesis; event -> event is an event replacement, a
# correction a PM marks. Every reader asks `supersedes_meaning` rather than checking endpoint types by hand.
SUPERSEDES = "SUPERSEDES"
SupersedesMeaning = Literal["consensus_succession", "event_replacement"]
SUPERSEDES_ENDPOINT_TYPE: dict[SupersedesMeaning, str] = {
    "consensus_succession": "view",
    "event_replacement": "event",
}


def supersedes_meaning(relation: str | None, from_type: str | None, to_type: str | None) -> SupersedesMeaning | None:
    """Which meaning a `SUPERSEDES` edge between these endpoint types has; None for any other edge."""
    if relation is None or normalize_relation_name(relation) != SUPERSEDES:
        return None
    for meaning, node_type in SUPERSEDES_ENDPOINT_TYPE.items():
        if from_type == node_type and to_type == node_type:
            return meaning
    return None


def is_event_replacement(relation: str | None, from_type: str | None, to_type: str | None) -> bool:
    """True for an event -> event `SUPERSEDES`: a PM marking one event as replacing another."""
    return supersedes_meaning(relation, from_type, to_type) == "event_replacement"


def normalize_ticker(raw: str | None) -> str | None:
    """Normalize a stock ticker by stripping exchange prefixes like `NYSE: VRT`."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if ":" in cleaned:
        cleaned = cleaned.split(":")[-1].strip()
    return cleaned.upper() or None


def normalize_name_key(raw: str) -> str:
    """Return a canonical case-folded lookup key for entity/theme names."""
    return raw.strip().casefold()


def make_suggestion_id(prefix: str, label: str) -> str:
    """Generate a deterministic slugged suggestion ID from a prefix and label."""
    slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:48] or "item"
    return f"{prefix}_{slug}"


class FieldSpec(BaseModel):
    """One declared facet: its kind, whether it is required, and its vocabulary members (empty if none)."""

    name: str
    kind: str
    required: bool
    options: tuple[str, ...] = ()


class _OmitsEmptyAddedFields(BaseModel):
    """Fields added after registries were stored serialize as before they existed while empty, so a stored
    registry keeps its revision."""

    _ADDED_FIELDS: ClassVar[tuple[str, ...]] = ()

    @model_serializer(mode="wrap")
    def _omit_empty_added_fields(self, handler: Any) -> dict[str, Any]:
        data = handler(self)
        for field in self._ADDED_FIELDS:
            if not getattr(self, field):
                data.pop(field, None)
        return data


class RelationSpec(_OmitsEmptyAddedFields):
    """Canonical relation definition in the official ontology registry."""

    _ADDED_FIELDS: ClassVar[tuple[str, ...]] = ("correction_types",)

    name: str
    description: str = ""
    from_types: list[str] = Field(default_factory=list)
    to_types: list[str] = Field(default_factory=list)
    # Types only a correction may join, both ends the same type. Extraction and promotion read `from_types`
    # and `to_types` alone.
    correction_types: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    inverse_aliases: list[str] = Field(default_factory=list)
    alias_facets: dict[str, dict[str, Any]] = Field(default_factory=dict)
    symmetric: bool = False
    traversal_group: str = "other"

    def joins_by_correction(
        self, from_type: str, from_entity_type: str | None, to_type: str, to_entity_type: str | None
    ) -> bool:
        return any(
            matches_type_spec(from_type, from_entity_type, [key]) and matches_type_spec(to_type, to_entity_type, [key])
            for key in self.correction_types
        )


class FiscalYearEntry(BaseModel):
    """The month a company's fiscal year ends, from `effective_from` until the next entry.

    `effective_from` is None only on the earliest entry, meaning as far back as recorded.
    """

    year_end_month: int = Field(ge=1, le=12)
    effective_from: date | None = None


class CompanySpec(_OmitsEmptyAddedFields):
    """Canonical company entry in the official ontology registry."""

    _ADDED_FIELDS: ClassVar[tuple[str, ...]] = ("fiscal_year", "reporting_currency")

    name: str
    ticker: str | None = None
    sector: str | None = None
    aliases: list[str] = Field(default_factory=list)
    # Fiscal year-end history, oldest first. Publishing requires at least one entry
    # (`fiscal_year_problems`); loading does not, so registries stored before it existed still load.
    fiscal_year: list[FiscalYearEntry] = Field(default_factory=list)
    # The 3-letter currency the company reports in, for a number whose note states none.
    reporting_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")

    @field_validator("fiscal_year")
    @classmethod
    def _fiscal_year_is_ordered(cls, value: list[FiscalYearEntry]) -> list[FiscalYearEntry]:
        starts = [entry.effective_from for entry in value]
        if any(start is None for start in starts[1:]):
            raise ValueError("Only the earliest fiscal_year entry may omit effective_from.")  # noqa: TRY003
        dated = [start for start in starts if start is not None]
        if dated != sorted(set(dated)):
            raise ValueError("fiscal_year entries must have distinct effective_from dates, oldest first.")  # noqa: TRY003
        return value

    def fiscal_year_end_month(self, on: date) -> int | None:
        """The fiscal year-end month in effect on `on`, or None before the first recorded entry."""
        month = None
        for entry in self.fiscal_year:
            if entry.effective_from is None or entry.effective_from <= on:
                month = entry.year_end_month
        return month


class MetricSpec(BaseModel):
    """A recurring number notes state about a company. It applies to every company, or only to `companies`."""

    name: str
    definition: str
    unit: Literal["money", "money_per_share", "percent"]
    companies: list[str] = Field(default_factory=list)


class ThemeSpec(BaseModel):
    """Canonical investment theme entry in the official ontology registry."""

    name: str
    stage: str = "accelerating"
    description: str = ""
    aliases: list[str] = Field(default_factory=list)


class NearestMatch(BaseModel):
    """Nearest existing official ontology entry by embedding cosine distance."""

    name: str
    distance: float


class ObservedSignature(BaseModel):
    """Observed endpoint type signature and frequency for an edge relation."""

    from_type: str
    to_type: str
    count: int


class SampleEdge(BaseModel):
    """Concrete edge example surfaced during an ontology audit."""

    from_name: str
    relation: str
    to_name: str


class RelationSuggestion(BaseModel):
    """Unmapped edge relation queued for admin review."""

    id: str
    name: str
    status: SuggestionStatus = "pending"
    edge_count: int = 0
    observed_signatures: list[ObservedSignature] = Field(default_factory=list)
    sample_edges: list[SampleEdge] = Field(default_factory=list)
    mapped_to: str | None = None
    reviewer_note: str | None = None
    first_seen_at: str = Field(default_factory=_utc_now_iso)
    last_seen_at: str = Field(default_factory=_utc_now_iso)


class CompanySuggestion(BaseModel):
    """Unmapped company entity queued for admin review."""

    id: str
    name: str
    node_id: str
    status: SuggestionStatus = "pending"
    ticker: str | None = None
    raw_ticker: str | None = None
    sector: str | None = None
    aliases: list[str] = Field(default_factory=list)
    summary: str = ""
    signal_count: int = 0
    has_consensus: bool = False
    consensus_sentiment: str | None = None
    nearest_official: NearestMatch | None = None
    mapped_to: str | None = None
    reviewer_note: str | None = None
    first_seen_at: str = Field(default_factory=_utc_now_iso)
    last_seen_at: str = Field(default_factory=_utc_now_iso)


class ThemeSuggestion(BaseModel):
    """Unmapped investment theme queued for admin review."""

    id: str
    name: str
    node_id: str
    status: SuggestionStatus = "pending"
    stage: str | None = None
    aliases: list[str] = Field(default_factory=list)
    summary: str = ""
    company_count: int = 0
    nearest_official: NearestMatch | None = None
    mapped_to: str | None = None
    reviewer_note: str | None = None
    first_seen_at: str = Field(default_factory=_utc_now_iso)
    last_seen_at: str = Field(default_factory=_utc_now_iso)

def company_suggestion_sort_key(c: CompanySuggestion) -> tuple[int, int, str]:
    """Order company suggestions: consensus first, then most signals, then name."""
    return (0 if c.has_consensus else 1, -c.signal_count, c.name.casefold())


def theme_suggestion_sort_key(t: ThemeSuggestion) -> tuple[float, str]:
    """Order theme suggestions by distance to the nearest official theme, then name."""
    return (
        t.nearest_official.distance if t.nearest_official is not None else 9.9,
        t.name.casefold(),
    )



class MergeSuggestion(BaseModel):
    """Two stored entities or themes that may be the same, queued for a human decision.

    `repair` merges a pair only after a reviewer sets `status` to `approved`.
    """

    id: str
    node_type: str
    node_a_id: str
    node_a_name: str
    node_b_id: str
    node_b_name: str
    reason: str
    distance: float | None = None
    status: SuggestionStatus = "pending"
    reviewer_note: str | None = None
    first_seen_at: str = Field(default_factory=_utc_now_iso)
    last_seen_at: str = Field(default_factory=_utc_now_iso)

    @property
    def pair_key(self) -> frozenset[str]:
        return frozenset({self.node_a_id, self.node_b_id})


class RegistrySuggestions(BaseModel):
    """Pending and historical ontology extension suggestions discovered by audit."""

    relations: list[RelationSuggestion] = Field(default_factory=list)
    companies: list[CompanySuggestion] = Field(default_factory=list)
    themes: list[ThemeSuggestion] = Field(default_factory=list)
    merges: list[MergeSuggestion] = Field(default_factory=list)


class RelationMatch(BaseModel):
    """Result of resolving a raw relation name against the official registry."""

    canonical: str
    spec: RelationSpec
    match_kind: Literal["exact", "alias", "inverse"]
    flip_direction: bool
    default_facets: dict[str, Any] = Field(default_factory=dict)


class CanonicalEdgeResult(BaseModel):
    """Canonicalized edge projection produced from `OntologyRegistry.canonicalize_edge`."""

    relation: str
    from_id: str
    to_id: str
    from_type: str
    from_entity_type: str | None = None
    to_type: str
    to_entity_type: str | None = None
    facets: dict[str, Any] = Field(default_factory=dict)
    matched: bool = False
    symmetric: bool = False
    flipped: bool = False
    # The final direction satisfies the relation's from and to types. False for an unmapped relation.
    endpoints_ok: bool = False


def _entity_type(node_type: str | None, facets: dict[str, Any]) -> str | None:
    """The stored `entity_type` of an entity's facets, which selects its `entity:<type>` layer."""
    if node_type != "entity":
        return None
    return ENTITY_TYPE.coerce(facets.get("entity_type"))


def matches_type_spec(
    node_type: str, entity_type: str | None, allowed: list[str]
) -> bool:
    """Return True when `(node_type, entity_type)` satisfies an allowed registry type list."""
    if not allowed:
        return True
    return node_type in allowed or bool(entity_type and f"{node_type}:{entity_type}" in allowed)


class CompanyMatch(BaseModel):
    """Result of resolving a company node against the official registry."""

    spec: CompanySpec
    match_kind: Literal["ticker", "exact", "alias"]


class ThemeMatch(BaseModel):
    """Result of resolving a theme node against the official registry."""

    spec: ThemeSpec
    match_kind: Literal["exact", "alias"]


class SuggestionSyncSummary(BaseModel):
    """Summary counts from syncing audit discoveries into `registry.suggestions`."""

    added: int = 0
    updated: int = 0
    auto_resolved: int = 0
    preserved_decided: int = 0
    pending_relations: int = 0
    pending_companies: int = 0
    pending_themes: int = 0
    pending_merges: int = 0


def _ensure_unique_id(candidate: str, used_ids: set[str]) -> str:
    if candidate not in used_ids:
        used_ids.add(candidate)
        return candidate
    suffix = 2
    while f"{candidate}_{suffix}" in used_ids:
        suffix += 1
    unique = f"{candidate}_{suffix}"
    used_ids.add(unique)
    return unique


class RegistryPublication(BaseModel):
    version: int
    revision: str
    previous_revision: str
    confirmed_at: str


class OntologyRegistry(_OmitsEmptyAddedFields):
    """Official stock ontology registry with canonical definitions and suggestion queue."""

    _ADDED_FIELDS: ClassVar[tuple[str, ...]] = ("metrics",)

    version: int = 1
    relations: list[RelationSpec] = Field(default_factory=list)
    companies: list[CompanySpec] = Field(default_factory=list)
    themes: list[ThemeSpec] = Field(default_factory=list)
    metrics: list[MetricSpec] = Field(default_factory=list)
    facet_aliases: dict[str, dict[str, str]] = Field(default_factory=dict)
    # The official facet vocabularies. The registry is the source and must declare them; `vocab.py`
    # holds code's typed copy, and loading a registry that differs from it fails, naming each difference.
    facet_vocabularies: dict[str, Any]
    # Each official facet's kind and required flag: `node.<node_type>`, `node.entity:<entity_type>`
    # (layered on `node.entity`), and `edge`. Required, and the only copy of the per-type specs; code
    # checks only that it declares the subtype facets code depends on (`facet_schema_problems`).
    facet_schema: dict[str, Any]
    # Max length of node `name` and `summary`; longer text is refused on write.
    metadata_max_length: dict[str, int]
    suggestions: RegistrySuggestions = Field(default_factory=RegistrySuggestions)
    publications: list[RegistryPublication] = Field(default_factory=list)

    def official_definitions(self) -> dict[str, Any]:
        """Versioned definitions, with review records kept outside their identity."""
        return self.model_dump(mode="json", exclude={"suggestions", "publications"})

    def revision(self) -> str:
        payload = json.dumps(self.official_definitions(), sort_keys=True, ensure_ascii=False)
        return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @field_validator("facet_vocabularies")
    @classmethod
    def _facet_vocabularies_match_code(cls, value: dict[str, Any], info: ValidationInfo) -> dict[str, Any]:
        # Only `OntologyDB.applied_registry` sets this: a reworded definition must not stop a database opening.
        older_wording = bool((info.context or {}).get("older_wording"))
        diffs = facet_vocabulary_differences(value, older_wording=older_wording)
        if diffs:
            raise ValueError(  # noqa: TRY003
                "Registry facet vocabularies differ from code (src/stock_ontology/vocab.py): " + "; ".join(diffs)
            )
        return value

    @field_validator("facet_schema")
    @classmethod
    def _facet_schema_declares_code_minimum(cls, value: dict[str, Any]) -> dict[str, Any]:
        problems = facet_schema_problems(value)
        if problems:
            raise ValueError("Registry facet_schema is invalid: " + "; ".join(problems))  # noqa: TRY003
        return value

    @field_validator("metadata_max_length")
    @classmethod
    def _metadata_max_length_declares_name_and_summary(cls, value: dict[str, int]) -> dict[str, int]:
        missing = sorted(set(METADATA_MAX_LENGTH) - set(value))
        unknown = sorted(set(value) - set(METADATA_MAX_LENGTH))
        bad = sorted(k for k, v in value.items() if v <= 0)
        problems = [f"missing {k!r}" for k in missing] + [f"unknown field {k!r}" for k in unknown]
        problems += [f"{k!r} must be positive" for k in bad]
        if problems:
            raise ValueError("Registry metadata_max_length: " + "; ".join(problems))  # noqa: TRY003
        return value

    @model_validator(mode="after")
    def _relation_names_are_unique(self) -> OntologyRegistry:
        """Each relation name, alias and inverse alias names one relation, so a relation folded into
        another as an alias (`ABOUT` into `RELATES_TO`) cannot be declared again."""
        owner: dict[str, str] = {}
        clashes: list[str] = []
        for spec in self.relations:
            for raw in {spec.name, *spec.aliases, *spec.inverse_aliases}:
                norm = normalize_relation_name(raw)
                if norm in owner and owner[norm] != spec.name:
                    clashes.append(f"{norm} ({owner[norm]}, {spec.name})")
                owner.setdefault(norm, spec.name)
        if clashes:
            raise ValueError("Registry relation names or aliases are declared twice: " + ", ".join(sorted(clashes)))  # noqa: TRY003
        return self

    @model_validator(mode="after")
    def _enum_facets_have_vocabularies(self) -> OntologyRegistry:
        missing = []
        for owner, specs in self._declared_spec_groups():
            vocab_owner = None if owner is None else owner.split(":", 1)[0]
            for key, spec in specs.items():
                if spec.get("kind") == "enum" and not self._vocabulary(vocab_owner, key).get("members"):
                    missing.append(f"{owner or 'edge'}.{key}")
        if missing:
            raise ValueError(  # noqa: TRY003
                "Registry facet_schema declares enum facets with no facet_vocabularies entry: " + ", ".join(missing)
            )
        known = {spec.name for spec in self.relations}
        unknown = sorted(set(self.facet_schema.get("relation", {})) - known)
        if unknown:
            raise ValueError("Registry facet_schema.relation names unknown relations: " + ", ".join(unknown))  # noqa: TRY003
        return self

    def _declared_spec_groups(self) -> list[tuple[str | None, dict[str, Any]]]:
        groups: list[tuple[str | None, dict[str, Any]]] = [
            (owner, dict(specs)) for owner, specs in self.facet_schema.get("node", {}).items()
        ]
        groups.append((None, dict(self.facet_schema.get("edge", {}))))
        groups.extend((None, dict(specs)) for specs in self.facet_schema.get("relation", {}).values())
        return groups

    def _facet_specs(
        self, node_type: str | None, entity_type: str | None = None, relation: str | None = None
    ) -> dict[str, Any]:
        """The declared `{facet: {kind, required}}` for a node type, or for edges when None.

        An entity also gets `node.entity:<entity_type>` layered on `node.entity`; a subtype key overrides.
        An edge gets `relation.<canonical relation>` layered on `edge` the same way.
        """
        if node_type is None:
            specs = dict(self.facet_schema.get("edge", {}))
            match = self.resolve_relation(relation) if relation else None
            if match is not None:
                specs.update(self.facet_schema.get("relation", {}).get(match.canonical, {}))
            return specs
        node_specs = self.facet_schema.get("node", {})
        specs = dict(node_specs.get(node_type, {}))
        if node_type == "entity" and isinstance(entity_type, str) and entity_type:
            specs.update(node_specs.get(f"entity:{entity_type}", {}))
        return specs

    def field_specs(
        self, node_type: str | None, entity_type: str | None = None, relation: str | None = None
    ) -> list[FieldSpec]:
        """Declared facets of a node type (or of edges of `relation`, when None), with their vocabularies."""
        return [
            FieldSpec(
                name=key, kind=str(spec.get("kind")), required=bool(spec.get("required")),
                options=tuple(self._vocabulary(node_type, key).get("members", {})),
            )
            for key, spec in self._facet_specs(node_type, entity_type, relation).items()
        ]

    def facet_options(self, node_type: str | None, key: str) -> tuple[str, ...]:
        """Vocabulary of one declared facet, or () when `node_type` declares no facet `key`."""
        return next((field.options for field in self.field_specs(node_type) if field.name == key), ())

    def schema_stamp(self) -> str:
        """Hash of everything stored facets are checked against; the DB records it after migrating."""
        payload = {
            "facet_vocabularies": self.facet_vocabularies,
            "facet_schema": self.facet_schema,
            "metadata_max_length": self.metadata_max_length,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def check_metadata(self, name: str, summary: str) -> None:
        """Raise `FacetSchemaError` when `name` or `summary` is longer than the registry allows."""
        for field_name, text in (("name", name), ("summary", summary)):
            limit = self.metadata_max_length.get(field_name)
            if limit is not None and len(text) > limit:
                raise FacetSchemaError(  # noqa: TRY003
                    f"node {field_name} is {len(text)} characters, over the registry max of {limit}"
                )

    def check_relation(self, relation: str) -> None:
        """Raise `FacetSchemaError` when the registry does not map `relation`."""
        if self.resolve_relation(relation) is None:
            raise FacetSchemaError(f"edge relation {relation!r} is not mapped by the registry")  # noqa: TRY003

    def check_endpoints(
        self,
        relation: str,
        *,
        from_type: str,
        from_entity_type: str | None,
        to_type: str,
        to_entity_type: str | None,
    ) -> None:
        """Raise `FacetSchemaError` when the endpoints break the relation's from and to types, and aren't a
        pair it lets a correction join."""
        match = self.resolve_relation(relation)
        if match is None:
            raise FacetSchemaError(f"edge relation {relation!r} is not mapped by the registry")  # noqa: TRY003
        first, second = (from_type, from_entity_type), (to_type, to_entity_type)
        if match.flip_direction:
            first, second = second, first
        allowed = matches_type_spec(first[0], first[1], match.spec.from_types) and matches_type_spec(
            second[0], second[1], match.spec.to_types
        )
        if match.spec.symmetric:  # Stored in id order, so either direction may be the allowed one.
            allowed = allowed or (
                matches_type_spec(second[0], second[1], match.spec.from_types)
                and matches_type_spec(first[0], first[1], match.spec.to_types)
            )
        if not allowed and not match.spec.joins_by_correction(*first, *second):
            raise FacetSchemaError(  # noqa: TRY003
                f"edge {match.canonical} does not allow {first[1] or first[0]} -> {second[1] or second[0]}"
            )

    def _vocabulary(self, node_type: str | None, key: str) -> dict[str, Any]:
        group = (
            self.facet_vocabularies.get("edge", {})
            if node_type is None
            else self.facet_vocabularies.get("node", {}).get(node_type, {})
        )
        return dict(group.get(key, {}))

    def required_facets(self, node_type: str | None, entity_type: str | None = None) -> set[str]:
        """Facets every node of `node_type` (or every edge, when None) must carry."""
        return {k for k, spec in self._facet_specs(node_type, entity_type).items() if spec.get("required")}

    def facet_keys_of_kind(self, node_type: str | None, kind: str, *, relation: str | None = None) -> list[str]:
        """Official facets of `kind` on `node_type` (or on edges of `relation`, when None)."""
        return [k for k, spec in self._facet_specs(node_type, relation=relation).items() if spec.get("kind") == kind]

    def edge_facet_keys(self, relation: str) -> set[str]:
        """Official facet keys on an edge of `relation`: the base edge spec plus its relation layer."""
        return set(self._facet_specs(None, relation=relation))

    def edge_identity(self, relation: str, facets: Mapping[str, Any] | None, *ends: Any) -> tuple[Any, ...]:
        """What makes two edges of `relation` the same edge: `ends` (the endpoints, and the source doc where the
        caller compares within one note), the relation, and each of its declared `text` and `period` facets.

        Text is compared case-folded with spaces collapsed; a missing or blank facet is None. The one rule for
        ingest, corrections, repair and the display merges."""
        values = facets or {}
        scope: list[Any] = []
        for key, spec in sorted(self._facet_specs(None, relation=relation).items()):
            value = values.get(key)
            if spec.get("kind") == "text":
                value = " ".join(str(value).split()).casefold() if value is not None else ""
                scope.append(value or None)
            elif spec.get("kind") == "period":
                scope.append(json.dumps(value, sort_keys=True) if value else None)
        return (*ends, relation, tuple(scope))

    def relation_required_facets(self) -> dict[str, list[str]]:
        """Facets each relation must carry beyond the base edge requirements; others are left out."""
        base = self.required_facets(None)
        required = {
            name: sorted(k for k, spec in self._facet_specs(None, relation=name).items() if spec.get("required") and k not in base)
            for name in self.facet_schema.get("relation", {})
        }
        return {name: keys for name, keys in required.items() if keys}

    def entity_type_required_facets(self) -> dict[str, list[str]]:
        """Facets each entity type must carry beyond `entity_type`; types requiring none are left out."""
        required = {et: sorted(self.required_facets("entity", et) - {"entity_type"}) for et in ENTITY_TYPE.members}
        return {et: keys for et, keys in required.items() if keys}

    def _coerce_facet(self, node_type: str | None, key: str, spec: dict[str, Any], value: Any) -> Any:
        vocab = self._vocabulary(node_type, key)
        return coerce_facet_value(
            str(spec.get("kind")),
            value,
            members=tuple(vocab.get("members", {})),
            aliases=vocab.get("aliases") or {},
        )

    def check_facets(
        self, node_type: str | None, facets: dict[str, Any], *, relation: str | None = None
    ) -> dict[str, Any]:
        """Return `facets` with official values coerced to their kind, or raise `FacetSchemaError`.

        `node_type` None means an edge. Facets the registry does not declare pass through unchanged.
        """
        specs = self._facet_specs(node_type, _entity_type(node_type, facets), relation)
        owner = f"{node_type} node" if node_type is not None else "edge"
        out = dict(facets)
        for key, spec in specs.items():
            value = out.get(key)
            if value is None:
                if spec.get("required"):
                    raise FacetSchemaError(f"{owner} is missing required facet {key!r}")  # noqa: TRY003
                continue
            try:
                out[key] = self._coerce_facet(node_type, key, spec, value)
            except ValueError as exc:
                raise FacetSchemaError(f"{owner} facet {key!r}: {exc}") from exc  # noqa: TRY003
        return out

    def drop_uncoercible_optional(
        self,
        node_type: str | None,
        facets: dict[str, Any],
        *,
        kinds: Iterable[str] | None = None,
        relation: str | None = None,
    ) -> dict[str, Any]:
        """Ingest rule: remove each optional official facet whose value cannot be coerced to its kind.

        An optional enum outside its vocabulary is uncoercible. `kinds` limits the rule to those kinds
        (repair drops only enums). Required facets are left for `check_facets` to refuse, so the
        pipeline regenerates.
        """
        only = set(kinds) if kinds is not None else None
        out = dict(facets)
        for key, spec in self._facet_specs(node_type, _entity_type(node_type, facets), relation).items():
            value = out.get(key)
            if value is None or spec.get("required"):
                continue
            if only is not None and spec.get("kind") not in only:
                continue
            try:
                self._coerce_facet(node_type, key, spec, value)
            except ValueError:
                out.pop(key)
        return out

    def migrate_facets(
        self, node_type: str | None, facets: dict[str, Any], *, relation: str | None = None
    ) -> dict[str, Any]:
        """Coerce each official facet to its kind where that is lossless; leave the rest unchanged."""
        out = dict(facets)
        for key, spec in self._facet_specs(node_type, _entity_type(node_type, facets), relation).items():
            value = out.get(key)
            if value is None:
                continue
            try:
                out[key] = self._coerce_facet(node_type, key, spec, value)
            except ValueError:
                continue
        return out

    @staticmethod
    def _default_facets_for_norm(spec: RelationSpec, norm_relation: str) -> dict[str, Any]:
        for alias_key, alias_facets in spec.alias_facets.items():
            if normalize_relation_name(alias_key) == norm_relation:
                return dict(alias_facets)
        return {}

    def resolve_relation(self, raw_relation: str) -> RelationMatch | None:
        """Resolve a relation name to its canonical registry entry, alias, or inverse."""
        norm = normalize_relation_name(raw_relation)
        if not norm:
            return None

        for spec in self.relations:
            if normalize_relation_name(spec.name) == norm:
                return RelationMatch(
                    canonical=spec.name,
                    spec=spec,
                    match_kind="exact",
                    flip_direction=False,
                    default_facets=self._default_facets_for_norm(spec, norm),
                )

        for spec in self.relations:
            if any(normalize_relation_name(alias) == norm for alias in spec.aliases):
                return RelationMatch(
                    canonical=spec.name,
                    spec=spec,
                    match_kind="alias",
                    flip_direction=False,
                    default_facets=self._default_facets_for_norm(spec, norm),
                )

        for spec in self.relations:
            if any(normalize_relation_name(inv) == norm for inv in spec.inverse_aliases):
                return RelationMatch(
                    canonical=spec.name,
                    spec=spec,
                    match_kind="inverse",
                    flip_direction=True,
                    default_facets=self._default_facets_for_norm(spec, norm),
                )

        return None

    def canonicalize_edge(
        self,
        raw_relation: str,
        *,
        from_id: str,
        from_type: str,
        from_entity_type: str | None = None,
        to_id: str,
        to_type: str,
        to_entity_type: str | None = None,
        facets: dict[str, Any] | None = None,
    ) -> CanonicalEdgeResult:
        """Normalize relation name, alias facets, endpoint direction, and symmetry against the registry."""
        f_type = str(from_type).strip().lower()
        t_type = str(to_type).strip().lower()
        f_et = from_entity_type.strip().lower() if from_entity_type else None
        t_et = to_entity_type.strip().lower() if to_entity_type else None
        merged_facets = dict(facets or {})

        match = self.resolve_relation(raw_relation)
        if match is None:
            norm = normalize_relation_name(raw_relation) or raw_relation.strip()
            return CanonicalEdgeResult(
                relation=norm,
                from_id=from_id,
                to_id=to_id,
                from_type=f_type,
                from_entity_type=f_et,
                to_type=t_type,
                to_entity_type=t_et,
                facets=merged_facets,
                matched=False,
                symmetric=False,
                flipped=False,
            )

        for k, v in match.default_facets.items():
            if k not in merged_facets or merged_facets[k] in (None, "", []):
                merged_facets[k] = v

        # Promote entity<->theme RELATES_TO into canonical EXPOSED_TO.
        if match.canonical == "RELATES_TO" and {f_type, t_type} == {"entity", "theme"}:
            exposed_match = self.resolve_relation("EXPOSED_TO")
            if exposed_match is not None:
                match = exposed_match
                for k, v in match.default_facets.items():
                    if k not in merged_facets or merged_facets[k] in (None, "", []):
                        merged_facets[k] = v

        cur_from = (to_id, t_type, t_et) if match.flip_direction else (from_id, f_type, f_et)
        cur_to = (from_id, f_type, f_et) if match.flip_direction else (to_id, t_type, t_et)
        flipped = match.flip_direction

        spec = match.spec
        forward_ok = matches_type_spec(cur_from[1], cur_from[2], spec.from_types) and matches_type_spec(
            cur_to[1], cur_to[2], spec.to_types
        )
        swapped_ok = matches_type_spec(cur_to[1], cur_to[2], spec.from_types) and matches_type_spec(
            cur_from[1], cur_from[2], spec.to_types
        )
        if not forward_ok and swapped_ok:
            cur_from, cur_to = cur_to, cur_from
            flipped = not flipped

        # Checked before a symmetric edge is reordered by id, since that order ignores the types.
        endpoints_ok = matches_type_spec(cur_from[1], cur_from[2], spec.from_types) and matches_type_spec(
            cur_to[1], cur_to[2], spec.to_types
        )
        if spec.symmetric and cur_from[0] > cur_to[0]:
            cur_from, cur_to = cur_to, cur_from
            flipped = not flipped

        return CanonicalEdgeResult(
            relation=match.canonical,
            from_id=cur_from[0],
            to_id=cur_to[0],
            from_type=cur_from[1],
            from_entity_type=cur_from[2],
            to_type=cur_to[1],
            to_entity_type=cur_to[2],
            facets=merged_facets,
            matched=True,
            symmetric=spec.symmetric,
            flipped=flipped,
            endpoints_ok=endpoints_ok,
        )

    def check_note_edge(
        self, relation: str, *, from_node: Any, to_node: Any, base_facets: dict[str, Any] | None,
        facet_updates: Any = None, existing: Iterable[Mapping[str, Any]] = (),
    ) -> dict[str, Any]:
        """The one rule set for a relationship a correction adds or changes.

        `from_node` and `to_node` are the endpoint nodes (`None` when missing). `base_facets` are the
        edge's current facets (`None` for a new edge). `facet_updates` may set, or clear with `None`,
        registry-listed facets other than `basis`. `existing` holds the note's other
        edges (`from_id`, `to_id`, `relation`, `facets`); one with the same `edge_identity` is refused. Returns the canonical `from_id`, `to_id`, `relation`
        and `facets`, or raises `EdgeRuleError` (or `FacetSchemaError` for a facet value)."""
        match = self.resolve_relation(relation or "")
        if match is None:
            raise EdgeRuleError("invalid", "Choose a relationship type from the applied registry.",
                                "service_error.choose_relationship_type")
        updates = {} if facet_updates is None else facet_updates
        if not isinstance(updates, dict) or updates.keys() - (self.edge_facet_keys(match.canonical) - {"basis"}):
            raise EdgeRuleError("invalid", "Choose editable relationship fields from the applied registry.",
                                "service_error.choose_relationship_fields_registry")
        facets = dict(base_facets or {"basis": "extracted"})
        for field, value in updates.items():
            if value is None:
                facets.pop(field, None)
            else:
                facets[field] = value
        if from_node is None or to_node is None or from_node.id == to_node.id:
            raise EdgeRuleError("invalid", "Choose two different existing endpoints.",
                                "service_error.choose_two_endpoints")
        canonical = self.canonicalize_edge(
            relation, from_id=from_node.id, from_type=from_node.node_type,
            from_entity_type=from_node.facets.get("entity_type"), to_id=to_node.id, to_type=to_node.node_type,
            to_entity_type=to_node.facets.get("entity_type"), facets=facets,
        )
        if not canonical.endpoints_ok and not match.spec.joins_by_correction(
            canonical.from_type, canonical.from_entity_type, canonical.to_type, canonical.to_entity_type
        ):
            raise EdgeRuleError("invalid", "The applied registry does not allow that relationship between these nodes.",
                                "service_error.relationship_not_allowed")
        after = {
            "from_id": canonical.from_id, "to_id": canonical.to_id, "relation": canonical.relation,
            "facets": self.check_facets(None, canonical.facets, relation=canonical.relation),
        }
        def identity(edge: Mapping[str, Any]) -> tuple[Any, ...]:
            return self.edge_identity(edge["relation"], edge.get("facets"), edge["from_id"], edge["to_id"])

        if identity(after) in {identity(edge) for edge in existing}:
            raise EdgeRuleError("conflict", "This note already records that relationship.",
                                "service_error.relationship_exists")
        return after

    def company_spec(self, node: Node | None) -> CompanySpec | None:
        """The registry company a company node is, or None."""
        if node is None or node.facets.get("entity_type") != "company":
            return None
        ticker = node.facets.get("ticker")
        match = self.resolve_company(node.name, ticker=str(ticker) if ticker else None, aliases=node.aliases)
        return match.spec if match is not None else None

    def resolve_company(
        self,
        name: str,
        *,
        ticker: str | None = None,
        aliases: list[str] | None = None,
    ) -> CompanyMatch | None:
        """Resolve a company by normalized ticker, canonical name, or aliases."""
        norm_ticker = normalize_ticker(ticker)
        if norm_ticker:
            for spec in self.companies:
                if normalize_ticker(spec.ticker) == norm_ticker:
                    return CompanyMatch(spec=spec, match_kind="ticker")

        name_key = normalize_name_key(name)
        if name_key:
            for spec in self.companies:
                if normalize_name_key(spec.name) == name_key:
                    return CompanyMatch(spec=spec, match_kind="exact")

        alias_list = aliases or []
        for spec in self.companies:
            spec_name_key = normalize_name_key(spec.name)
            spec_alias_keys = {normalize_name_key(a) for a in spec.aliases if a.strip()}
            spec_ticker_norm = normalize_ticker(spec.ticker)

            if name_key and name_key in spec_alias_keys:
                return CompanyMatch(spec=spec, match_kind="alias")

            for alias in alias_list:
                alias_key = normalize_name_key(alias)
                if not alias_key:
                    continue
                if alias_key == spec_name_key or alias_key in spec_alias_keys:
                    return CompanyMatch(spec=spec, match_kind="alias")
                if spec_ticker_norm and normalize_ticker(alias) == spec_ticker_norm:
                    return CompanyMatch(spec=spec, match_kind="alias")

        return None

    def resolve_theme(
        self,
        name: str,
        *,
        aliases: list[str] | None = None,
    ) -> ThemeMatch | None:
        """Resolve a theme by canonical name or aliases."""
        name_key = normalize_name_key(name)
        if name_key:
            for spec in self.themes:
                if normalize_name_key(spec.name) == name_key:
                    return ThemeMatch(spec=spec, match_kind="exact")

        alias_list = aliases or []
        for spec in self.themes:
            spec_name_key = normalize_name_key(spec.name)
            spec_alias_keys = {normalize_name_key(a) for a in spec.aliases if a.strip()}

            if name_key and name_key in spec_alias_keys:
                return ThemeMatch(spec=spec, match_kind="alias")

            for alias in alias_list:
                alias_key = normalize_name_key(alias)
                if alias_key and (alias_key == spec_name_key or alias_key in spec_alias_keys):
                    return ThemeMatch(spec=spec, match_kind="alias")

        return None

    def resolve_facet_key(self, node_type: str, key: str) -> str:
        """Return canonical facet key for `node_type` if an alias is registered."""
        return self.facet_aliases.get(node_type, {}).get(key, key)

    def get_relations_by_group(self, group: str) -> set[str]:
        """Return canonical relation names assigned to `group`."""
        return {r.name for r in self.relations if r.traversal_group == group}

    def sync_suggestions(
        self,
        unmapped_relations: list[RelationSuggestion],
        unmapped_companies: list[CompanySuggestion],
        unmapped_themes: list[ThemeSuggestion],
        *,
        merge_candidates: Iterable[Any] = (),
        now_iso: str | None = None,
    ) -> SuggestionSyncSummary:
        """Merge newly audited unmapped items into `suggestions` while preserving admin decisions."""
        ts = now_iso or _utc_now_iso()
        counts = {"added": 0, "updated": 0, "auto_resolved": 0, "preserved_decided": 0}

        # 1. Relations
        rel_by_key: dict[str, RelationSuggestion] = {
            normalize_relation_name(s.name): s for s in self.suggestions.relations
        }
        rel_ids = {s.id for s in self.suggestions.relations}
        for existing in self.suggestions.relations:
            if existing.status == "pending":
                match = self.resolve_relation(existing.name)
                if match is not None:
                    existing.status = "approved" if match.match_kind == "exact" else "aliased"
                    existing.mapped_to = match.canonical
                    existing.last_seen_at = ts
                    counts["auto_resolved"] += 1

        for incoming in unmapped_relations:
            key = normalize_relation_name(incoming.name)
            existing = rel_by_key.get(key)
            if existing is not None:
                existing.edge_count = incoming.edge_count
                existing.observed_signatures = list(incoming.observed_signatures)
                existing.sample_edges = list(incoming.sample_edges)
                existing.last_seen_at = ts
                if existing.status != "pending":
                    counts["preserved_decided"] += 1
                else:
                    counts["updated"] += 1
            else:
                new_item = incoming.model_copy(
                    update={
                        "id": _ensure_unique_id(incoming.id, rel_ids),
                        "status": "pending",
                        "first_seen_at": ts,
                        "last_seen_at": ts,
                    }
                )
                self.suggestions.relations.append(new_item)
                rel_by_key[key] = new_item
                counts["added"] += 1

        self.suggestions.relations.sort(key=lambda r: (-r.edge_count, r.name))

        # 2. Companies
        co_by_key: dict[str, CompanySuggestion] = {
            normalize_name_key(s.name): s for s in self.suggestions.companies
        }
        co_ids = {s.id for s in self.suggestions.companies}
        for existing in self.suggestions.companies:
            if existing.status == "pending":
                match = self.resolve_company(
                    existing.name,
                    ticker=existing.ticker or existing.raw_ticker,
                    aliases=existing.aliases,
                )
                if match is not None:
                    is_same_name = (
                        normalize_name_key(existing.name)
                        == normalize_name_key(match.spec.name)
                    )
                    existing.status = "approved" if is_same_name else "aliased"
                    existing.mapped_to = match.spec.name
                    existing.last_seen_at = ts
                    counts["auto_resolved"] += 1

        for incoming in unmapped_companies:
            key = normalize_name_key(incoming.name)
            existing = co_by_key.get(key)
            if existing is not None:
                existing.node_id = incoming.node_id
                existing.ticker = incoming.ticker
                existing.raw_ticker = incoming.raw_ticker
                existing.sector = incoming.sector
                existing.aliases = list(incoming.aliases)
                existing.summary = incoming.summary
                existing.signal_count = incoming.signal_count
                existing.has_consensus = incoming.has_consensus
                existing.consensus_sentiment = incoming.consensus_sentiment
                existing.nearest_official = incoming.nearest_official
                existing.last_seen_at = ts
                if existing.status != "pending":
                    counts["preserved_decided"] += 1
                else:
                    counts["updated"] += 1
            else:
                new_item = incoming.model_copy(
                    update={
                        "id": _ensure_unique_id(incoming.id, co_ids),
                        "status": "pending",
                        "first_seen_at": ts,
                        "last_seen_at": ts,
                    }
                )
                self.suggestions.companies.append(new_item)
                co_by_key[key] = new_item
                counts["added"] += 1

        self.suggestions.companies.sort(key=company_suggestion_sort_key)

        # 3. Themes
        thm_by_key: dict[str, ThemeSuggestion] = {
            normalize_name_key(s.name): s for s in self.suggestions.themes
        }
        thm_ids = {s.id for s in self.suggestions.themes}
        for existing in self.suggestions.themes:
            if existing.status == "pending":
                match = self.resolve_theme(existing.name, aliases=existing.aliases)
                if match is not None:
                    is_same_name = (
                        normalize_name_key(existing.name)
                        == normalize_name_key(match.spec.name)
                    )
                    existing.status = "approved" if is_same_name else "aliased"
                    existing.mapped_to = match.spec.name
                    existing.last_seen_at = ts
                    counts["auto_resolved"] += 1

        for incoming in unmapped_themes:
            key = normalize_name_key(incoming.name)
            existing = thm_by_key.get(key)
            if existing is not None:
                existing.node_id = incoming.node_id
                existing.stage = incoming.stage
                existing.aliases = list(incoming.aliases)
                existing.summary = incoming.summary
                existing.company_count = incoming.company_count
                existing.nearest_official = incoming.nearest_official
                existing.last_seen_at = ts
                if existing.status != "pending":
                    counts["preserved_decided"] += 1
                else:
                    counts["updated"] += 1
            else:
                new_item = incoming.model_copy(
                    update={
                        "id": _ensure_unique_id(incoming.id, thm_ids),
                        "status": "pending",
                        "first_seen_at": ts,
                        "last_seen_at": ts,
                    }
                )
                self.suggestions.themes.append(new_item)
                thm_by_key[key] = new_item
                counts["added"] += 1

        self.suggestions.themes.sort(key=theme_suggestion_sort_key)

        # 4. Merge candidates (near-duplicate pairs). Keyed by the unordered node-ID pair, so a
        #    decided pair is never queued again; pending pairs no longer reported are dropped.
        reported: dict[frozenset[str], Any] = {}
        for cand in merge_candidates:
            key = frozenset({cand.node_a_id, cand.node_b_id})
            if len(key) == 2 and key not in reported:
                reported[key] = cand
        merge_ids = {s.id for s in self.suggestions.merges}
        kept: list[MergeSuggestion] = []
        for existing in self.suggestions.merges:
            if existing.pair_key in reported:
                cand = reported.pop(existing.pair_key)
                existing.last_seen_at = ts
                if existing.status == "pending":
                    existing.reason = cand.reason
                    existing.distance = cand.distance
                    counts["updated"] += 1
                else:
                    counts["preserved_decided"] += 1
                kept.append(existing)
            elif existing.status == "pending":
                counts["auto_resolved"] += 1
            else:
                kept.append(existing)
                counts["preserved_decided"] += 1
        for key, cand in reported.items():
            a_id, b_id = sorted(key)
            names = {cand.node_a_id: cand.node_a_name, cand.node_b_id: cand.node_b_name}
            kept.append(
                MergeSuggestion(
                    id=_ensure_unique_id(make_suggestion_id("merge", f"{a_id}__{b_id}"), merge_ids),
                    node_type=str(cand.node_type),
                    node_a_id=a_id,
                    node_a_name=names[a_id],
                    node_b_id=b_id,
                    node_b_name=names[b_id],
                    reason=str(cand.reason),
                    distance=cand.distance,
                    first_seen_at=ts,
                    last_seen_at=ts,
                )
            )
            counts["added"] += 1
        kept.sort(key=lambda m: (m.status != "pending", m.distance if m.distance is not None else 0.0, m.id))
        self.suggestions.merges = kept

        return SuggestionSyncSummary(
            added=counts["added"],
            updated=counts["updated"],
            auto_resolved=counts["auto_resolved"],
            preserved_decided=counts["preserved_decided"],
            pending_relations=sum(
                1 for s in self.suggestions.relations if s.status == "pending"
            ),
            pending_companies=sum(
                1 for s in self.suggestions.companies if s.status == "pending"
            ),
            pending_themes=sum(1 for s in self.suggestions.themes if s.status == "pending"),
            pending_merges=sum(1 for s in self.suggestions.merges if s.status == "pending"),
        )


def create_minimal_registry() -> OntologyRegistry:
    """Create the minimal starter official ontology registry."""
    return OntologyRegistry(
        version=1,
        facet_vocabularies=facet_vocabularies_spec(),
        facet_schema=facet_schema_spec(),
        metadata_max_length=dict(METADATA_MAX_LENGTH),
        relations=[
            RelationSpec(
                name="AUTHORED_BY",
                description="Connects an event or view to the authoring person or institution.",
                from_types=["event", "view"],
                to_types=["entity:person", "entity:institution"],
                traversal_group="provenance",
            ),
            RelationSpec(
                name="SUPPORTS",
                description="Indicates an event, view, or theme provides supporting evidence.",
                from_types=["event", "view", "theme"],
                to_types=["view", "theme"],
                aliases=["CORROBORATES"],
                traversal_group="evidence",
            ),
            RelationSpec(
                name="CONTRADICTS",
                description="Indicates an event, view, or theme challenges or weakens a view or theme.",
                from_types=["event", "view", "theme"],
                to_types=["view", "theme"],
                traversal_group="evidence",
            ),
            RelationSpec(
                name="SUPERSEDES",
                description="Marks a newer consensus view replacing a prior consensus view, or a newer event replacing an older event.",
                from_types=["view"],
                to_types=["view"],
                correction_types=["event"],
                traversal_group="consensus",
            ),
            RelationSpec(
                name="RELATES_TO",
                description="Connects an event or view to the entity or theme it concerns.",
                from_types=["event", "view"],
                to_types=["entity", "theme"],
                aliases=["ABOUT", "RELATED_TO"],
                traversal_group="core",
            ),
            RelationSpec(
                name="BUY",
                description="Purchasing relationship from buyer company to seller company.",
                from_types=["entity:company"],
                to_types=["entity:company"],
                aliases=["CUSTOMER_OF", "BUYS_FROM"],
                inverse_aliases=["SUPPLIES_TO"],
                traversal_group="company",
            ),
            RelationSpec(
                name="COMPETE",
                description="Competitive rivalry between peer companies.",
                from_types=["entity:company"],
                to_types=["entity:company"],
                aliases=["COMPETES_WITH"],
                symmetric=True,
                traversal_group="company",
            ),
            RelationSpec(
                name="OWNS",
                description="Ownership stake from a parent company to a company or institution.",
                from_types=["entity:company"],
                to_types=["entity:company", "entity:institution"],
                inverse_aliases=["SUBSIDIARY_OF"],
                traversal_group="company",
            ),
            RelationSpec(
                name="WORKS_AT",
                description="Employment or affiliation link from a person to a company or institution.",
                from_types=["entity:person"],
                to_types=["entity:company", "entity:institution"],
                inverse_aliases=["HAS_EMPLOYEE"],
                traversal_group="org",
            ),
            RelationSpec(
                name="EXPOSED_TO",
                description="Thematic exposure connecting an entity to a theme with a polarity sentiment facet.",
                from_types=["entity"],
                to_types=["theme"],
                aliases=["BENEFITS_FROM", "HURT_BY"],
                alias_facets={
                    "BENEFITS_FROM": {"sentiment": "positive"},
                    "HURT_BY": {"sentiment": "negative"},
                },
                traversal_group="theme_exposure",
            ),
        ],
        companies=[
            CompanySpec(
                name="Apple",
                ticker="AAPL",
                sector="Technology",
                aliases=["AAPL", "Apple Inc."],
                fiscal_year=[FiscalYearEntry(year_end_month=9)],
            ),
            CompanySpec(
                name="Microsoft",
                ticker="MSFT",
                sector="Technology",
                aliases=["MSFT"],
                fiscal_year=[FiscalYearEntry(year_end_month=6)],
            ),
            CompanySpec(
                name="NVIDIA",
                ticker="NVDA",
                sector="Semiconductors",
                aliases=["NVDA", "Nvidia Corporation"],
                fiscal_year=[FiscalYearEntry(year_end_month=1)],
            ),
            CompanySpec(
                name="TSMC",
                ticker="TSM",
                sector="Semiconductors",
                aliases=["TSM", "Taiwan Semiconductor Manufacturing Company"],
                fiscal_year=[FiscalYearEntry(year_end_month=12)],
            ),
            CompanySpec(
                name="Vertiv",
                ticker="VRT",
                sector="Industrials",
                aliases=["VRT", "Vertiv Holdings Co."],
                fiscal_year=[FiscalYearEntry(year_end_month=12)],
            ),
        ],
        themes=[
            ThemeSpec(
                name="AI Infrastructure & Capex",
                stage="accelerating",
                description="Hyperscaler capital expenditure on AI compute clusters, networking, and data centers.",
                aliases=["AI Data Center Buildout"],
            ),
            ThemeSpec(
                name="AI Data Center Power & Cooling",
                stage="accelerating",
                description="Grid power, thermal density, and liquid cooling constraints in high-density AI racks.",
                aliases=["AI Data Center Power Bottleneck"],
            ),
            ThemeSpec(
                name="Enterprise AI Monetization",
                stage="accelerating",
                description="Monetization of enterprise AI via cloud workloads, seats, and usage-based pricing.",
                aliases=[],
            ),
            ThemeSpec(
                name="On-Device AI & Edge Computing",
                stage="accelerating",
                description="Shift toward local inference on consumer devices and edge silicon.",
                aliases=["Local AI", "Edge Intelligence"],
            ),
            ThemeSpec(
                name="Semiconductor Supply Chain Diversification",
                stage="consensus",
                description="Geographic diversification of leading-edge semiconductor fabrication and assembly.",
                aliases=["Supply Chain Resilience"],
            ),
        ],
        facet_aliases={
            "view": {
                "catalyst_to_watch": "catalysts_to_watch",
                "key_catalysts_to_watch": "catalysts_to_watch",
                "primary_risk": "key_risks",
                "risk": "key_risks",
                "primary_driver": "driver",
            }
        },
        suggestions=RegistrySuggestions(),
    )


def fiscal_year_problems(registry: OntologyRegistry) -> list[str]:
    """Companies that a registry about to be published lists without a fiscal year."""
    return [f"{company.name} has no fiscal_year" for company in registry.companies if not company.fiscal_year]


def load_registry(path: Path | str) -> OntologyRegistry:
    """Load and validate an official ontology registry JSON file."""
    reg_path = Path(path)
    if not reg_path.exists():
        raise FileNotFoundError(  # noqa: TRY003
            f"Ontology registry not found at {reg_path}. "
            "Create it or pass `--registry` with a valid ontology_registry.json path."
        )
    raw = reg_path.read_text(encoding="utf-8")
    return OntologyRegistry.model_validate_json(raw)


def save_registry(registry: OntologyRegistry, path: Path | str) -> None:
    """Atomically serialize an OntologyRegistry to UTF-8 JSON."""
    save_registry_json(registry.model_dump(mode="json", exclude_none=True), path)


def save_registry_json(value: dict[str, Any], path: Path | str) -> None:
    """Atomically serialize a registry or its separate suggestion queue."""
    reg_path = Path(path)
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=reg_path.parent,
            prefix=f".{reg_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp_path = Path(tmp.name)
        os.replace(tmp_path, reg_path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

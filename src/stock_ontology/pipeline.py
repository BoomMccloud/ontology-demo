"""One-directional ingestion pipeline: data/ notes -> extraction -> SQLite + consensus."""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from stock_ontology.config import SUPPORTED_EXTENSIONS, NoteConflictError, note_revision
from stock_ontology.dates import is_iso_day, published_day, states_day
from stock_ontology.db import LeaseLostError, OntologyDB, RegistryChangedError, node_meta
from stock_ontology.llm import EXTRACTION_STAGES, LLMClient
from stock_ontology.observations import read_observation
from stock_ontology.registry import CompanySpec, FacetSchemaError, OntologyRegistry, is_event_replacement
from stock_ontology.models import (
    Edge,
    ExtractionResult,
    Node,
    NodeType,
    derive_sentiment_from_stance,
    facets_list_to_dict,
    normalize_sentiment,
)
from stock_ontology.types import Period
from stock_ontology.vocab import ACCURACY, ENTITY_TYPE, STAGE

# Most recently updated entities and themes listed in the extraction catalog (each type),
# in addition to every entity/theme the note names.
CATALOG_RECENT_BUDGET = 500

# Extraction calls per note: the first plus 2 regenerations when the result breaks the registry
# (a missing required facet, a wrong kind, or an over-length name or summary). After that the note fails.
MAX_EXTRACTION_ATTEMPTS = 3
# Bad values of these kinds regenerate the extraction; other optional facets are dropped at once.
REGENERATE_KINDS = ("date", "money", "period")
DROP_WITHOUT_RETRY_KINDS = ("enum", "number", "text", "list")

logger = logging.getLogger(__name__)


class NoteChangedError(NoteConflictError):
    """The note's file changed after it was ingested. Ingested notes are final."""

    def __init__(self) -> None:
        Exception.__init__(
            self, "This note changed on disk after it was ingested. Ingested notes are final, so its "
            "recorded facts stay; save the change as a new note."
        )


class StaleConsensusError(Exception):
    """Newer evidence for the company committed while its consensus was being synthesized."""


@dataclass
class IngestReport:
    """Summary of one ingestion pipeline run."""

    files_scanned: int = 0
    files_processed: int = 0
    files_skipped: int = 0
    files_deleted: int = 0  # always 0: an ingested note is never removed (see `files_missing`)
    files_moved: int = 0
    # Ingested notes whose file changed or vanished this run: their recorded facts stay.
    files_changed: int = 0
    files_missing: int = 0
    nodes_created_or_updated: int = 0
    edges_created_or_updated: int = 0
    # Extracted edges held in `pending_edges` because the registry does not map their relation: name -> count.
    unmapped_relations_pending: dict[str, int] = field(default_factory=dict)
    # Date or money facets still invalid after the last extraction attempt, and refused numbers under
    # `observations`, dropped: key -> count.
    invalid_facets_dropped: dict[str, int] = field(default_factory=dict)
    # Regenerations by extraction run (`entities`, `events`, `views`; `document` for a one-call client).
    extraction_retries: dict[str, int] = field(default_factory=dict)
    # Extracted edges skipped because an endpoint matched no resolved node.
    unresolved_edge_refs: int = 0
    consensus_updated_for: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class ReembedReport:
    """Summary of one full vector re-embedding run."""

    total_nodes: int = 0
    reembedded: int = 0
    provider: str | None = None
    model: str | None = None
    embedding_dim: int = 0


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug[:24] or "node"


def _make_node_id(prefix: str, label: str) -> str:
    return f"{prefix}_{_slugify(label)}_{uuid.uuid4().hex[:6]}"


def node_embedding_text(node: Node) -> str:
    """Build canonical text representation used to compute a node's vector embedding."""
    alias_str = f" (aliases: {', '.join(node.aliases)})" if node.aliases else ""
    return f"{node.node_type}: {node.name}{alias_str}\n{node.summary}"


def _merge_unique_str(existing: list[str], incoming: list[str]) -> list[str]:
    seen = {item.casefold(): item for item in existing if item.strip()}
    out = list(seen.values())
    for item in incoming:
        cleaned = item.strip()
        if cleaned and cleaned.casefold() not in seen:
            seen[cleaned.casefold()] = cleaned
            out.append(cleaned)
    return out


class IngestionPipeline:
    """Scans research notes under `data_dir`, extracts 4-node ontology graphs, and synthesizes consensus."""

    def __init__(
        self,
        db: OntologyDB,
        llm: LLMClient,
        data_dir: Path | str,
        registry: OntologyRegistry | None = None,
    ) -> None:
        if db.read_only:
            raise ValueError("IngestionPipeline requires a writable OntologyDB.")  # noqa: TRY003
        self.db = db
        self.llm = llm
        self.data_dir = Path(data_dir)
        if registry is not None:
            db.use_registry(registry)
        self.registry = db.registry
        # Called inside every commit that changes evidence or publishes consensus, with the
        # consensus revisions that commit queued. The worker uses it to check its job claim.
        self.commit_check: Callable[[dict[str, int]], None] | None = None
        # Called once per new note (path, doc ID, content hash) inside the transaction that logs it,
        # so what it queues commits with the note. The worker queues the note's link suggestions.
        self.note_logged: Callable[[str, str, str], None] | None = None
        # Called before each extraction or consensus model call, outside any transaction. The worker
        # renews its lease here: a failed note saves nothing, so commits alone can leave it to expire.
        self.before_model_call: Callable[[], None] = lambda: None
        # Called once by `run` after its last note, inside a transaction that also marks the companies of a
        # consensus rebuild pending. The worker ends the job's write stage here and saves the report.
        self.notes_finished: Callable[[IngestReport], None] = lambda _report: None

    def _check_commit(self, revisions: dict[str, int]) -> None:
        if self.commit_check is not None:
            self.commit_check(revisions)

    def _log_note(
        self, rel_path: str, doc_id: str, content_hash: str, ingested_at: str, *,
        size: int | None, mtime_ns: int | None, entity_ids: tuple[str, ...], publish_date: str | None = None,
    ) -> None:
        """Record a completed extraction in the note's own transaction."""
        self.db.upsert_ingestion_log(
            rel_path, doc_id, content_hash, ingested_at, size=size, mtime_ns=mtime_ns, entity_ids=entity_ids,
            publish_date=publish_date,
        )
        if self.note_logged is not None:
            self.note_logged(rel_path, doc_id, content_hash)

    def _evidence_changed(self, company_ids: set[str] | list[str]) -> None:
        """Queue consensus refreshes in the current transaction, so a rollback queues none."""
        revisions = self.db.jobs.mark_consensus_pending(company_ids, datetime.now(UTC))
        self._check_commit(revisions)

    @staticmethod
    def _required_subtype(item: Any, field: str) -> str | None:
        """The extracted subtype. An omitted or unknown value stays None, so the write is refused."""
        value = getattr(item, field)
        return str(value) if field in item.model_fields_set and value is not None else None

    def _scan_files(self) -> dict[str, tuple[Path, int, int]]:
        """Return `{rel_posix_path: (abs_path, size, mtime_ns)}` for notes, without reading them."""
        if not self.data_dir.exists():
            raise FileNotFoundError(f"Data directory not found: {self.data_dir}")  # noqa: TRY003

        found: dict[str, tuple[Path, int, int]] = {}
        for path in sorted(self.data_dir.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(self.data_dir)
            if any(part.startswith(".") for part in rel.parts):
                continue
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            try:
                st = path.stat()
            except OSError:
                st = None
            found[rel.as_posix()] = (path, st.st_size if st else -1, st.st_mtime_ns if st else -1)
        return found

    def _build_existing_catalog(self, text: str = "") -> str:
        """List entities/themes named in `text` first, then the most recently updated ones."""
        mentioned = self.db.find_nodes_mentioned_in(text, ("entity", "theme")) if text else []
        recent = self.db.list_nodes(node_type="entity", limit=CATALOG_RECENT_BUDGET) + self.db.list_nodes(
            node_type="theme", limit=CATALOG_RECENT_BUDGET
        )
        seen: set[str] = set()
        ordered: list[Node] = []
        for node in mentioned + recent:
            if node.id not in seen:
                seen.add(node.id)
                ordered.append(node)
        lines: list[str] = []
        for node in ordered:
            subtype = (
                node.facets.get("entity_type", "entity")
                if node.node_type == "entity"
                else f"theme/{node.facets.get('stage', 'active')}"
            )
            aliases = f" aliases={node.aliases}" if node.aliases else ""
            lines.append(f"- [{node.id}] ({node.node_type}:{subtype}) {node.name}{aliases}")
        if self.registry.relations:
            lines.append("")
            lines.append("Canonical edge relations (use exact name and direction):")
            for spec in self.registry.relations:
                from_sig = "|".join(spec.from_types) or "*"
                to_sig = "|".join(spec.to_types) or "*"
                arrow = "<->" if spec.symmetric else "->"
                lines.append(f"- {spec.name} ({from_sig} {arrow} {to_sig})")
        required = self.registry.entity_type_required_facets()
        if required:
            lines.append("")
            lines.append("Required entity facets (put each in `facets`):")
            lines.extend(f"- {entity_type}: {', '.join(keys)}" for entity_type, keys in required.items())
        required_edges = self.registry.relation_required_facets()
        if required_edges:
            lines.append("")
            lines.append("Required edge facets (put each in the edge's `facets`):")
            lines.extend(f"- {relation}: {', '.join(keys)}" for relation, keys in required_edges.items())
        if self.registry.metrics:
            lines.append("")
            lines.append("Metrics (use the exact name; numbers for other metrics aren't observations):")
            for metric in self.registry.metrics:
                only = f"; only for {', '.join(metric.companies)}" if metric.companies else ""
                lines.append(f"- {metric.name} ({metric.unit}{only}): {metric.definition}")
        return "\n".join(lines)

    def _resolve_canonical_node(
        self,
        *,
        node_type: NodeType,
        temp_id: str,
        name: str,
        summary: str,
        aliases: list[str],
        facets: dict[str, Any],
        prefix: str,
        needs_embedding: list[Node],
    ) -> tuple[Node, bool]:
        """Reuse an entity/theme only on an exact or registry match; otherwise create it.

        Embedding similarity never merges nodes: near-duplicates are proposed by `audit` as
        registry merge suggestions for a human to approve. Nodes whose embedding text changed
        are appended to `needs_embedding` so the caller can embed them in one batch.
        """
        existing = self._find_exact(
            node_type=node_type, temp_id=temp_id, name=name, aliases=aliases, facets=facets
        )

        now = datetime.now(UTC)
        if existing is not None:
            merged_aliases = _merge_unique_str(existing.aliases, [name] + aliases)
            # Do not keep canonical name duplicated inside aliases.
            merged_aliases = [
                a for a in merged_aliases if a.casefold() != existing.name.strip().casefold()
            ]
            merged_facets = dict(existing.facets)
            for k, v in facets.items():
                if k not in merged_facets or merged_facets[k] in (None, "", []):
                    merged_facets[k] = v

            changed = (
                merged_aliases != existing.aliases
                or merged_facets != existing.facets
                or (not existing.summary and bool(summary))
            )
            if changed:
                existing.aliases = merged_aliases
                existing.facets = merged_facets
                if not existing.summary and summary:
                    existing.summary = summary
                existing.updated_at = now
                self.db.upsert_node(existing)
                needs_embedding.append(existing)
            return existing, changed

        cleaned_aliases = [
            a.strip()
            for a in aliases
            if a.strip() and a.strip().casefold() != name.strip().casefold()
        ]
        node = Node(
            id=_make_node_id(prefix, name),
            node_type=node_type,
            name=name.strip(),
            summary=summary.strip(),
            aliases=cleaned_aliases,
            facets=facets,
            source_doc_id=None,
            created_at=now,
            updated_at=now,
        )
        self.db.upsert_node(node)
        needs_embedding.append(node)
        return node, True

    def _find_exact(
        self,
        *,
        node_type: NodeType,
        temp_id: str,
        name: str,
        aliases: list[str],
        facets: dict[str, Any] | None = None,
    ) -> Node | None:
        """Existing node by ID, exact name/alias, or the registry's official name/aliases."""
        # If the LLM returned an already-existing DB ID in `temp_id`, reuse it.
        existing = self.db.get_node(temp_id)
        if existing is not None and existing.node_type == node_type:
            return existing
        for label in [name, *aliases]:
            found = self.db.find_by_name_or_alias(label, node_type=node_type)
            if found is not None:
                return found
        return self._find_by_registry(node_type=node_type, name=name, aliases=aliases, facets=facets or {})

    def _find_by_registry(
        self, *, node_type: NodeType, name: str, aliases: list[str], facets: dict[str, Any]
    ) -> Node | None:
        """Map a registry company/theme match to the stored node carrying any of its labels."""
        labels: list[str] = []
        if node_type == "entity" and facets.get("entity_type") == "company":
            ticker = facets.get("ticker")
            company = self.registry.resolve_company(
                name, ticker=str(ticker) if ticker else None, aliases=aliases
            )
            if company is not None:
                labels = [company.spec.name, *company.spec.aliases]
                if company.spec.ticker:
                    labels.append(company.spec.ticker)
        elif node_type == "theme":
            theme = self.registry.resolve_theme(name, aliases=aliases)
            if theme is not None:
                labels = [theme.spec.name, *theme.spec.aliases]
        for label in labels:
            found = self.db.find_by_name_or_alias(label, node_type=node_type)
            if found is None:
                continue
            if node_type == "entity" and found.facets.get("entity_type") != "company":
                continue
            return found
        return None

    def _resolve_node_ref(self, ref: str, ref_map: dict[str, str]) -> str | None:
        if ref in ref_map:
            return ref_map[ref]
        if self.db.get_node(ref) is not None:
            return ref
        for node_type in ("entity", "theme"):
            found = self.db.find_by_name_or_alias(ref, node_type=node_type)
            if found is not None:
                return found.id
        return None

    def _node_endpoint_meta(
        self, node_id: str, local_nodes: dict[str, Node]
    ) -> tuple[str, str | None]:
        node = local_nodes.get(node_id) or self.db.get_node(node_id)
        if node is None:
            return "entity", None
        _, node_type, entity_type = node_meta(node)
        return node_type, entity_type

    def _process_document(
        self,
        *,
        rel_path: str,
        doc_id: str,
        text: str,
        content_hash: str,
        affected_company_ids: set[str],
        report: IngestReport,
        size: int | None = None,
        mtime_ns: int | None = None,
        verify_current: Callable[[], None],
    ) -> None:
        now = datetime.now(UTC)
        now_iso = now.isoformat()
        parent = Path(rel_path).parent.as_posix()
        source_meta: dict[str, Any] = {
            "doc_id": doc_id,
            "file_path": rel_path,
            "ingested_at": now_iso,
        }
        if parent != ".":
            source_meta["folder"] = parent

        # Company IDs touched by this note join the run's consensus targets only after the
        # note's transaction commits; a rolled-back note contributes none.
        note_companies: set[str] = set()
        if not text.strip():
            with self.db.transaction():
                verify_current()
                self._clear_prior_artifacts(doc_id, note_companies)
                self._evidence_changed(note_companies)
                self._log_note(
                    rel_path, doc_id, content_hash, now_iso, size=size, mtime_ns=mtime_ns, entity_ids=()
                )
            affected_company_ids.update(note_companies)
            report.files_processed += 1
            return

        stage_results: dict[str, ExtractionResult] = {}
        first_stale = 0
        for attempt in range(1, MAX_EXTRACTION_ATTEMPTS + 1):
            extraction, edge_stages = self._extract_note(text, source_meta, stage_results, first_stale)
            note_companies.clear()
            pending: dict[str, int] = {}
            dropped: dict[str, int] = {}
            # The text gives the date, not the model: the passage is checked, and a refused one is only counted.
            publish_date = published_day(text, extraction.published_text)
            if publish_date is None and (extraction.published_text or "").strip():
                dropped["publish_date"] = 1
            cursor: dict[str, str | None] = {"stage": None}
            unresolved: list[str] = []
            try:
                # All writes for this note commit together or not at all, so a failure partway
                # leaves no partial rows behind and no ingestion log entry.
                with self.db.transaction():
                    verify_current()
                    # Always clear this note's prior artifacts (including leftovers from a failed run).
                    self._clear_prior_artifacts(doc_id, note_companies)
                    nodes_written, edges_written, entity_ids = self._write_extraction(
                        extraction=extraction,
                        doc_id=doc_id,
                        source_meta=source_meta,
                        now=now,
                        affected_company_ids=note_companies,
                        pending_relations=pending,
                        final_attempt=attempt == MAX_EXTRACTION_ATTEMPTS,
                        dropped_facets=dropped,
                        edge_stages=edge_stages,
                        stage_cursor=cursor,
                        unresolved_refs=unresolved,
                        text=text,
                    )
                    note_companies.update(self.db.get_doc_affected_company_ids(doc_id))
                    verify_current()
                    self._evidence_changed(note_companies)
                    self._log_note(
                        rel_path, doc_id, content_hash, now_iso, size=size, mtime_ns=mtime_ns,
                        entity_ids=tuple(entity_ids), publish_date=publish_date,
                    )
            except RegistryChangedError:
                raise
            except FacetSchemaError as exc:
                if attempt == MAX_EXTRACTION_ATTEMPTS:
                    raise
                # Later runs link to this run's IDs, so this run and every run after it repeat.
                stage = cursor["stage"] if stage_results else None
                first_stale = EXTRACTION_STAGES.index(stage) if stage in EXTRACTION_STAGES else 0
                retry_key = stage or "document"
                report.extraction_retries[retry_key] = report.extraction_retries.get(retry_key, 0) + 1
                logger.warning("Regenerating %s extraction for %s (attempt %d): %s", retry_key, rel_path, attempt, exc)
                continue
            break
        else:  # The last attempt raises rather than continuing, so every note leaves the loop by `break`.
            raise AssertionError("unreachable: extraction attempts ran out without raising")
        affected_company_ids.update(note_companies)
        report.nodes_created_or_updated += nodes_written
        report.edges_created_or_updated += edges_written
        for relation, count in pending.items():
            report.unmapped_relations_pending[relation] = report.unmapped_relations_pending.get(relation, 0) + count
        for key, count in dropped.items():
            report.invalid_facets_dropped[key] = report.invalid_facets_dropped.get(key, 0) + count
        report.unresolved_edge_refs += len(unresolved)
        report.files_processed += 1

    def _extract_note(
        self,
        text: str,
        source_meta: dict[str, Any],
        stage_results: dict[str, ExtractionResult],
        first_stale: int,
    ) -> tuple[ExtractionResult, dict[int, str]]:
        """Run the stale extraction stages in order; return the merged result and each edge's stage.

        A client without `extract_stage` makes one `extract_document` call, and `stage_results` stays empty.
        """
        catalog = self._build_existing_catalog(text)
        known_facets = self.db.get_known_facet_keys()
        extract_stage = getattr(self.llm, "extract_stage", None)
        if extract_stage is None:
            self.before_model_call()
            return (
                self.llm.extract_document(
                    text=text, source_meta=source_meta, existing_catalog=catalog, known_facets=known_facets
                ),
                {},
            )
        for index, stage in enumerate(EXTRACTION_STAGES):
            if index < first_stale and stage in stage_results:
                continue
            prior = _merge_stages([stage_results[s] for s in EXTRACTION_STAGES[:index]])
            self.before_model_call()
            result = extract_stage(
                stage=stage,
                text=text,
                source_meta=source_meta,
                existing_catalog=catalog,
                known_facets=known_facets,
                prior=prior,
            )
            stage_results[stage] = self._namespace_temp_ids(result, index + 1)
        merged = _merge_stages([stage_results[s] for s in EXTRACTION_STAGES])
        edge_stages = {id(edge): stage for stage in EXTRACTION_STAGES for edge in stage_results[stage].edges}
        return merged, edge_stages

    def _namespace_temp_ids(self, result: ExtractionResult, run: int) -> ExtractionResult:
        """Prefix this run's new temp IDs, so two runs reusing `e1` cannot collide. Existing DB IDs are kept."""
        renamed: dict[str, str] = {}

        def rename(items: list[Any]) -> list[Any]:
            out = []
            for item in items:
                if self.db.get_node(item.temp_id) is not None:
                    out.append(item)
                    continue
                renamed[item.temp_id] = f"r{run}.{item.temp_id}"
                out.append(item.model_copy(update={"temp_id": renamed[item.temp_id]}))
            return out

        entities, themes, events, views = (
            rename(result.entities),
            rename(result.themes),
            rename(result.events),
            rename(result.views),
        )
        edges = [
            edge.model_copy(
                update={
                    "from_ref": renamed.get(edge.from_ref, edge.from_ref),
                    "to_ref": renamed.get(edge.to_ref, edge.to_ref),
                }
            )
            for edge in result.edges
        ]
        observations = [
            item.model_copy(update={"company_ref": item.company_ref and renamed.get(item.company_ref, item.company_ref)})
            for item in result.observations
        ]
        return ExtractionResult(
            entities=entities, themes=themes, events=events, views=views, edges=edges, observations=observations,
            published_text=result.published_text,
        )

    def _clear_prior_artifacts(self, doc_id: str, affected_company_ids: set[str]) -> None:
        affected_company_ids.update(self.db.get_doc_affected_company_ids(doc_id))
        self.db.delete_document_artifacts(doc_id)

    def _write_extraction(
        self,
        *,
        extraction: Any,
        doc_id: str,
        source_meta: dict[str, Any],
        now: datetime,
        affected_company_ids: set[str],
        pending_relations: dict[str, int],
        final_attempt: bool = True,
        dropped_facets: dict[str, int] | None = None,
        edge_stages: dict[int, str] | None = None,
        stage_cursor: dict[str, str | None] | None = None,
        unresolved_refs: list[str] | None = None,
        text: str | None = None,
    ) -> tuple[int, int, set[str]]:
        """Write resolved entities/themes, doc-scoped events/views, and edges; return counts.

        An edge whose relation the registry does not map is held in `pending_edges` with its raw
        relation, not written to `edges`; its name is counted in `pending_relations`.
        `stage_cursor` records which extraction run owns the item being written, so a refused
        write regenerates that run. An edge with an unresolved endpoint is added to `unresolved_refs`.
        A number that breaks a rule is counted in `dropped_facets` under `observations`.
        """
        cursor: dict[str, str | None] = stage_cursor if stage_cursor is not None else {}
        cursor["stage"] = "entities"

        def clean(node_type: str | None, facets: dict[str, Any], relation: str | None = None) -> dict[str, Any]:
            """Drop bad optional facets. A bad date or money value stays, to force a regeneration, until the last try."""
            kept = self.registry.drop_uncoercible_optional(
                node_type, facets, kinds=DROP_WITHOUT_RETRY_KINDS, relation=relation
            )
            if not final_attempt:
                return kept
            final = self.registry.drop_uncoercible_optional(node_type, kept, kinds=REGENERATE_KINDS, relation=relation)
            for key in kept.keys() - final.keys():
                logger.warning("Dropping invalid %s facet after %d attempts", key, MAX_EXTRACTION_ATTEMPTS)
                if dropped_facets is not None:
                    dropped_facets[key] = dropped_facets.get(key, 0) + 1
            return final
        nodes_written = 0
        edges_written = 0
        ref_map: dict[str, str] = {}
        local_nodes: dict[str, Node] = {}
        needs_embedding: list[Node] = []
        entity_ids: set[str] = set()

        # 1. Resolve canonical entities & themes.
        for ent in extraction.entities:
            ent_facets = facets_list_to_dict(ent.facets)
            # Accuracy is our hand-set view of a person; extraction never sets or changes it.
            ent_facets.pop(ACCURACY.group, None)
            # A facet-list `entity_type` still wins over the field, but only as a member.
            ent_facets["entity_type"] = ENTITY_TYPE.coerce(ent_facets.get("entity_type")) or self._required_subtype(
                ent, "entity_type"
            )
            node, updated = self._resolve_canonical_node(
                node_type="entity",
                temp_id=ent.temp_id,
                name=ent.name,
                summary=ent.summary,
                aliases=ent.aliases,
                facets=clean("entity", ent_facets),
                prefix="ent",
                needs_embedding=needs_embedding,
            )
            ref_map[ent.temp_id] = node.id
            local_nodes[node.id] = node
            entity_ids.add(node.id)
            if updated:
                nodes_written += 1
            if node.facets.get("entity_type") == "company":
                affected_company_ids.add(node.id)

        for thm in extraction.themes:
            thm_facets = facets_list_to_dict(thm.facets)
            thm_facets["stage"] = STAGE.coerce(thm_facets.get("stage")) or self._required_subtype(
                thm, "stage"
            )
            node, updated = self._resolve_canonical_node(
                node_type="theme",
                temp_id=thm.temp_id,
                name=thm.name,
                summary=thm.summary,
                aliases=thm.aliases,
                facets=clean("theme", thm_facets),
                prefix="thm",
                needs_embedding=needs_embedding,
            )
            ref_map[thm.temp_id] = node.id
            local_nodes[node.id] = node
            if updated:
                nodes_written += 1

        # New or changed canonical nodes are embedded in one call per note.
        unique_embed = list({n.id: n for n in needs_embedding}.values())
        if unique_embed:
            vectors = self.llm.embed_texts([node_embedding_text(n) for n in unique_embed])
            self.db.replace_node_embeddings(
                {n.id: v for n, v in zip(unique_embed, vectors, strict=True)}, prune_orphans=False
            )

        # 2. Build doc-scoped events and views. A date the note doesn't state is dropped: a model fills a
        #    month or a gap with a day, and a stored date decides what can be matched to a catalyst.
        for items, key in ((extraction.events, "event_date"), (extraction.views, "as_of")):
            for item in items:
                day = getattr(item, key)
                if text is not None and day and is_iso_day(day) and not states_day(text, day):
                    setattr(item, key, None)
                    if dropped_facets is not None:
                        dropped_facets[key] = dropped_facets.get(key, 0) + 1
        doc_nodes: list[Node] = []
        for ev in extraction.events:
            node = _build_event_node(
                ev,
                event_type=self._required_subtype(ev, "event_type"),
                doc_id=doc_id,
                source_meta=source_meta,
                now=now,
            )
            ref_map[ev.temp_id] = node.id
            local_nodes[node.id] = node
            doc_nodes.append(node)
        for vw in extraction.views:
            node = _build_view_node(
                vw,
                view_type=self._required_subtype(vw, "view_type"),
                doc_id=doc_id,
                source_meta=source_meta,
                now=now,
            )
            ref_map[vw.temp_id] = node.id
            local_nodes[node.id] = node
            doc_nodes.append(node)

        # Bad optional facets are dropped, and the note is kept; see `clean` for date and money values.
        for node in doc_nodes:
            node.facets = clean(node.node_type, node.facets)

        if doc_nodes:
            embeddings = self.llm.embed_texts([node_embedding_text(n) for n in doc_nodes])
            for node, vec in zip(doc_nodes, embeddings, strict=True):
                cursor["stage"] = "events" if node.node_type == "event" else "views"
                self.db.upsert_node(node, embedding=vec)
                nodes_written += 1

        # 3. Resolve & store edges.
        for ex_edge in extraction.edges:
            cursor["stage"] = (edge_stages or {}).get(id(ex_edge))
            from_id = self._resolve_node_ref(ex_edge.from_ref, ref_map)
            to_id = self._resolve_node_ref(ex_edge.to_ref, ref_map)
            if from_id is None or to_id is None:
                if unresolved_refs is not None:
                    unresolved_refs.append(ex_edge.from_ref if from_id is None else ex_edge.to_ref)
                continue
            if from_id == to_id:
                continue
            edge_facets = facets_list_to_dict(ex_edge.facets)
            from_type, from_et = self._node_endpoint_meta(from_id, local_nodes)
            to_type, to_et = self._node_endpoint_meta(to_id, local_nodes)
            canon = self.registry.canonicalize_edge(
                ex_edge.relation,
                from_id=from_id,
                from_type=from_type,
                from_entity_type=from_et,
                to_id=to_id,
                to_type=to_type,
                to_entity_type=to_et,
                facets=edge_facets,
            )
            canon_facets = dict(canon.facets)
            if "sentiment" in canon_facets:
                norm_edge_sent = normalize_sentiment(canon_facets["sentiment"])
                if norm_edge_sent is not None:
                    canon_facets["sentiment"] = norm_edge_sent
                else:
                    canon_facets.pop("sentiment", None)
            if from_type == "entity":
                entity_ids.add(from_id)
            if to_type == "entity":
                entity_ids.add(to_id)
            # `basis` is set by code, never taken from the LLM.
            canon_facets["basis"] = "extracted"
            canon_facets = clean(None, canon_facets, canon.relation if canon.matched else None)
            # A period goes only on a relation that declares one (BUY, COMPETE, OWNS, WORKS_AT).
            if canon.matched and "period" not in self.registry.edge_facet_keys(canon.relation):
                canon_facets.pop("period", None)
            # Unknown relations, and known ones between endpoints they do not allow, wait for approval.
            if not canon.matched or not canon.endpoints_ok:
                self.db.insert_pending_edge(
                    Edge(
                        id=f"pedge_{uuid.uuid4().hex[:12]}",
                        from_id=from_id,
                        to_id=to_id,
                        relation=ex_edge.relation,
                        facets=canon_facets,
                        source_doc_id=doc_id,
                        created_at=now,
                    )
                )
                pending_relations[canon.relation] = pending_relations.get(canon.relation, 0) + 1
                continue
            self.db.upsert_edge(
                Edge(
                    id=f"edge_{uuid.uuid4().hex[:12]}",
                    from_id=canon.from_id,
                    to_id=canon.to_id,
                    relation=canon.relation,
                    facets=canon_facets,
                    source_doc_id=doc_id,
                    created_at=now,
                )
            )
            edges_written += 1

        # 4. Store the numbers `text` states for a listed metric. Nothing here regenerates the extraction.
        seen: set[tuple[Any, ...]] = set()
        companies: dict[str | None, CompanySpec | None] = {}
        for item in extraction.observations if text is not None else ():
            company_id = self._resolve_node_ref(item.company_ref or "", ref_map)
            if company_id not in companies:
                companies[company_id] = self.registry.company_spec(self.db.get_node(company_id) if company_id else None)
            company = companies[company_id]
            observation = read_observation(
                item, text=text or "", metrics=self.registry.metrics, company=company,
                id=f"obs_{uuid.uuid4().hex[:12]}", company_id=company_id, source_doc_id=doc_id,
            )
            if observation is None:
                if dropped_facets is not None:
                    dropped_facets["observations"] = dropped_facets.get("observations", 0) + 1
                continue
            # The model naming one number twice doesn't make two.
            key = tuple(value for column, value in observation.row().items() if column != "id")
            if key not in seen:
                self.db.insert_observation(observation)
                seen.add(key)

        return nodes_written, edges_written, entity_ids

    def _with_rumor_authors(self, view: Node) -> Node:
        """For synthesis only (never stored): a rumor with each person author's accuracy, or `unrated`."""
        if view.facets.get("view_type") != "rumor":
            return view
        authors = [
            {
                "name": item["neighbor"]["name"],
                "accuracy": ACCURACY.coerce(item["neighbor"]["facets"].get(ACCURACY.group)) or "unrated",
            }
            for item in self.db.get_incident_edges(view.id)
            if item["relation"] == "AUTHORED_BY"
            and item["direction"] == "outgoing"
            and item["neighbor"]["node_type"] == "entity"
            and item["neighbor"]["facets"].get("entity_type") == "person"
        ]
        if not authors:
            return view
        return view.model_copy(update={"facets": {**view.facets, "authors": authors}})

    def _rebuild_company_consensus(self, company_id: str) -> bool:
        """Synthesize from an evidence snapshot outside any write transaction, then publish it only
        if the company's refresh revision is unchanged. Raises StaleConsensusError otherwise."""
        revision = self.db.jobs.consensus_target(company_id)

        def publish(write: Callable[[], bool]) -> bool:
            with self.db.transaction():
                self._check_commit({})
                if self.db.jobs.consensus_target(company_id) != revision:
                    raise StaleConsensusError(f"Newer evidence arrived for {company_id}.")  # noqa: TRY003
                changed = write()
                self.db.jobs.complete_consensus(company_id, revision, datetime.now(UTC))
            return changed

        company = self.db.get_node(company_id)
        if company is None:
            return publish(lambda: False)

        # Market consensus is the market's view: no `pm_view`, and no theme reached only through one.
        overview = self.db.get_entity_overview(company_id, exclude_view_types=("pm_view",))
        event_nodes = self.db.get_nodes([item["id"] for item in overview["events"]])
        view_nodes = [self._with_rumor_authors(v) for v in self.db.get_nodes([item["id"] for item in overview["views"]])]
        theme_nodes = self.db.get_nodes([item["id"] for item in overview["themes"]])

        if not event_nodes and not view_nodes:
            prior = self.db.get_entity_consensus(company_id)

            def retire() -> bool:
                if prior is None:
                    return False
                prior.facets["status"] = "superseded"
                prior.updated_at = datetime.now(UTC)
                self.db.upsert_node(prior)
                return True

            return publish(retire)

        syn = self.llm.synthesize_consensus(
            company=company,
            events=event_nodes,
            views=view_nodes,
            themes=theme_nodes,
        )
        now = datetime.now(UTC)
        facets = facets_list_to_dict(syn.facets)
        facets.update(
            {
                "view_type": "consensus",
                "stance": syn.stance,
                "sentiment": derive_sentiment_from_stance(syn.stance) or "neutral",
                "support_strength": syn.support_strength,
                "conviction": syn.conviction,
                "status": "active",
                "as_of": now.date().isoformat(),
                "pillars": syn.pillars,
            }
        )
        cons_node = Node(
            id=_make_node_id("vw_cons", company.name),
            node_type="view",
            name=f"Consensus: {syn.stance.title()} {company.name}",
            summary=syn.summary.strip(),
            aliases=[],
            facets=self.registry.drop_uncoercible_optional("view", facets),
            source_doc_id=None,
            created_at=now,
            updated_at=now,
        )
        vec = self.llm.embed_texts([node_embedding_text(cons_node)])[0]

        def store() -> bool:
            self.db.upsert_consensus_view(
                company_id=company_id,
                view_node=cons_node,
                embedding=vec,
                supporting_ids=syn.supporting_node_ids,
                contradicting_ids=syn.contradicting_node_ids,
            )
            return True

        return publish(store)

    def _check_note_state(self, rel_path: str, previous: dict[str, Any] | None) -> None:
        current = self.db.get_note_state(rel_path)
        keys = ("doc_id", "content_hash", "ingested_at")
        if any((current or {}).get(key) != (previous or {}).get(key) for key in keys):
            raise NoteConflictError

    def process_note(self, path: Path) -> None:
        """Extract a selected new source in the same transaction as batch ingestion; a logged one is final."""
        rel_path = path.relative_to(self.data_dir.resolve()).as_posix()
        previous = self.db.get_note_state(rel_path)
        stat = path.stat()
        text = path.read_text(encoding="utf-8")
        content_hash = note_revision(text)
        if previous is not None:
            # An ingested note is final: a changed file is recorded as changed, never re-extracted.
            state = "current" if previous["content_hash"] == content_hash else "changed"
            if previous.get("disk_state") != state:
                with self.db.transaction():
                    self._check_note_state(rel_path, previous)
                    if self.commit_check is not None:
                        self.commit_check({})
                    self.db.update_ingestion_stat(rel_path, stat.st_size, stat.st_mtime_ns, disk_state=state)
            return

        def check_source() -> None:
            self._check_note_state(rel_path, previous)
            if note_revision(path.read_text(encoding="utf-8")) != content_hash:
                raise NoteConflictError

        doc_id = _new_doc_id(rel_path, {row["doc_id"] for row in self.db.get_ingestion_log().values()})
        affected: set[str] = set()
        report = IngestReport()
        self._process_document(
            rel_path=rel_path, doc_id=doc_id, text=text, content_hash=content_hash,
            affected_company_ids=affected, report=report,
            size=stat.st_size, mtime_ns=stat.st_mtime_ns, verify_current=check_source,
        )
        self.refresh_consensus(affected, report)

    def _current_note_doc(self, path: Path, expected_hash: str | None) -> str:
        rel_path = path.relative_to(self.data_dir.resolve()).as_posix()
        entry = self.db.get_note_state(rel_path)
        written_hash = note_revision(path.read_text(encoding="utf-8"))
        if entry is None:
            raise NoteConflictError
        if entry["content_hash"] != written_hash:
            raise NoteChangedError
        if expected_hash is not None and expected_hash != written_hash:
            raise NoteConflictError
        return entry["doc_id"]

    def _correct_note(
        self, path: Path, expected_hash: str | None, edit: Callable[[str], set[str]], *,
        doc_id: str | None = None, refresh: bool = True,
    ) -> None:
        """Apply one correction to the current extraction: check the note before and after `edit`,
        queue consensus for the companies `edit` returns in the same commit, then refresh them.
        `refresh=False` leaves the queued refresh to the caller (it may still be inside its own
        transaction)."""
        with self.db.transaction():
            current = self._current_note_doc(path, expected_hash)
            if doc_id is not None and current != doc_id:
                raise NoteConflictError
            affected = edit(current)
            self._current_note_doc(path, expected_hash)
            self._evidence_changed(affected)
        if refresh:
            self.refresh_consensus(affected)

    def add_note_entity(self, path: Path, entity_id: str, expected_hash: str | None) -> None:
        """Attach an existing canonical entity to the current note."""
        def edit(doc_id: str) -> set[str]:
            node = self.db.get_node(entity_id)
            if node is None or node.node_type != "entity":
                raise ValueError("Select an existing entity.")  # noqa: TRY003
            self.db.add_note_entities(doc_id, (node.id,))
            return set()

        self._correct_note(path, expected_hash, edit)

    def delete_note_entity(self, path: Path, entity_id: str, expected_hash: str | None) -> None:
        """Remove the note's attribution and its incident edges for one entity."""
        def edit(doc_id: str) -> set[str]:
            if not self.db.remove_note_entity(doc_id, entity_id):
                raise ValueError("That entity is not in this note's extraction.")  # noqa: TRY003
            incident = list(self._incident_note_edges(doc_id, entity_id))
            affected = self.db.get_doc_affected_company_ids(doc_id) if incident else set()
            for row, pending in incident:
                self._delete_note_edge(row["edge_id"], pending)
            return affected

        self._correct_note(path, expected_hash, edit)

    def _incident_note_edges(self, doc_id: str, entity_id: str) -> Iterator[tuple[dict[str, Any], bool]]:
        for pending in (False, True):
            for row in self.db.list_note_edges(doc_id, pending=pending):
                if entity_id in (row["from_id"], row["to_id"]):
                    yield row, pending

    def relink_note_entity(
        self, path: Path, entity_id: str, replacement_id: str | None,
        new_entity: dict[str, Any] | None, expected_hash: str | None,
    ) -> None:
        """Correct this note's mentions and relationship endpoints in the shared ontology."""
        def edit(doc_id: str) -> set[str]:
            target = replacement_id
            if entity_id not in {node.id for node in self.db.list_note_entities(doc_id)}:
                raise ValueError("That entity is not in this note's extraction.")  # noqa: TRY003
            if (target is None) == (new_entity is None):
                raise ValueError("Select an existing entity or create a new one.")  # noqa: TRY003
            if new_entity is not None:
                name = new_entity["name"].strip()
                if not name:
                    raise ValueError("Enter a name for the new entity.")  # noqa: TRY003
                if self.db.find_by_name_or_alias(name, node_type="entity"):
                    raise ValueError("An entity with that name already exists. Select it instead.")  # noqa: TRY003
                node = Node(id=f"ent_{uuid.uuid4().hex}", node_type="entity", name=name,
                            summary="", facets=new_entity["facets"])
                self.registry.check_metadata(node.name, node.summary)
                node.facets = self.registry.check_facets(node.node_type, node.facets)
                self.db.upsert_node(node, self.llm.embed_texts([node_embedding_text(node)])[0])
                target = node.id
            else:
                assert target is not None
                node = self.db.get_node(target)
                if node is None or node.node_type != "entity":
                    raise ValueError("Select an existing entity.")  # noqa: TRY003
            if target == entity_id:
                return set()
            affected = self.db.get_doc_affected_company_ids(doc_id)
            for row, pending in self._incident_note_edges(doc_id, entity_id):
                start = target if row["from_id"] == entity_id else row["from_id"]
                end = target if row["to_id"] == entity_id else row["to_id"]
                if start == end:
                    self._delete_note_edge(row["edge_id"], pending)
                    continue
                self._replace_note_edge(row, start, end, pending=pending)
            self.db.relink_note_entity(doc_id, entity_id, target)
            return affected | self.db.get_doc_affected_company_ids(doc_id)

        self._correct_note(path, expected_hash, edit)

    def apply_note_correction(self, path: Path, reviewed: dict[str, Any]) -> None:
        """Apply a correction exactly as `services.corrections.review_note_correction` reviewed it.
        An edge whose relation or endpoints change, or a pending edge, is replaced by one with a new
        ID (keeping `created_at`), so a form opened before the correction no longer matches; a
        facet-only edit keeps the ID, and an empty `after` deletes the edge. It queues
        consensus for the affected companies but does not refresh them, so a caller can run it
        inside its own transaction and refresh after that commits. A correction of event replacements
        alone affects none: consensus reads no `SUPERSEDES` between events."""
        def replaces_event(values: dict[str, Any]) -> bool:
            ends = {node.id: node.node_type for node in self.db.get_nodes([values["from_id"], values["to_id"]])}
            return is_event_replacement(values["relation"], ends.get(values["from_id"]), ends.get(values["to_id"]))

        only_replacements = reviewed["person"] is None and all(
            replaces_event(values) for update in reviewed["edges"] for values in update.values() if values
        )

        def edit(doc_id: str) -> set[str]:
            affected = self.db.get_doc_affected_company_ids(doc_id)
            if person := reviewed["person"]:
                previous = Node.model_validate(person["before"])
                self.db.upsert_node(previous.model_copy(update={
                    key: person[key] for key in ("name", "aliases", "facets")
                }))
                # An accuracy change reweighs every rumor by this person, not only this note's.
                affected.update(person.get("rumor_company_ids", ()))
            for update in reviewed["edges"]:
                before, values = update["before"], update["after"]
                same_edge = before and values and not before.get("pending") and all(
                    before[key] == values[key] for key in ("from_id", "to_id", "relation")
                )
                if same_edge:
                    self.db.update_edge(before["edge_id"], **values)
                    continue
                if before:
                    self._delete_note_edge(before["edge_id"], bool(before.get("pending")))
                if not values:
                    continue
                kept = {"created_at": before["created_at"]} if before.get("created_at") else {}
                self.db.upsert_edge(Edge(id=f"edge_{uuid.uuid4().hex}", source_doc_id=doc_id, **kept, **values))
                added = {values["from_id"], values["to_id"]} - {before.get("from_id"), before.get("to_id")}
                self.db.add_note_entities(doc_id, tuple(
                    node.id for node in self.db.get_nodes(sorted(added)) if node.node_type == "entity"
                ))
            if only_replacements:
                return set()
            return affected | self.db.get_doc_affected_company_ids(doc_id)

        self._correct_note(path, reviewed["expected_hash"], edit, doc_id=reviewed["doc_id"], refresh=False)

    def _delete_note_edge(self, edge_id: str, pending: bool) -> None:
        delete = self.db.delete_pending_edges if pending else self.db.delete_edges
        delete([edge_id])

    def _canonical_note_edge(self, edge: Edge) -> Edge:
        """Check a relinked edge by the same registry rules as a reviewed correction."""
        checked = self.registry.check_note_edge(
            edge.relation, from_node=self.db.get_node(edge.from_id), to_node=self.db.get_node(edge.to_id),
            base_facets=edge.facets,
        )
        return edge.model_copy(update=checked)

    def _replace_note_edge(self, row: dict[str, Any], from_id: str, to_id: str, *, pending: bool) -> None:
        """Move a note edge to new endpoints under a new ID; a pending edge stays pending and unchecked."""
        # Replacing the ID invalidates relationship forms opened before the correction.
        edge = Edge(id=f"{'pedge' if pending else 'edge'}_{uuid.uuid4().hex}", from_id=from_id, to_id=to_id,
                    relation=row["relation"], facets=row["facets"], source_doc_id=row["source_doc_id"],
                    created_at=row["created_at"])
        self._delete_note_edge(row["edge_id"], pending)
        if pending:
            self.db.insert_pending_edge(edge)
        else:
            self.db.upsert_edge(self._canonical_note_edge(edge))

    def run(self, force: bool = False, rebuild_consensus: bool = False) -> IngestReport:
        """Scan `data_dir`, extract new notes, record changed and missing ones, and update consensus.

        `force` never re-extracts a logged note, so it reads no more than a plain run does."""
        applied = self.db.applied_registry()
        if applied is not None and self.registry.revision() != applied.revision():
            self.db.use_registry(applied)
            self.registry = self.db.registry
        report = IngestReport()
        on_disk = self._scan_files()
        report.files_scanned = len(on_disk)
        log = self.db.get_ingestion_log()
        affected_company_ids: set[str] = set()

        # 1. Read only files that are new or whose size or modification time changed.
        to_check: dict[str, tuple[str, str, int, int]] = {}
        for rel_path, (path, size, mtime_ns) in on_disk.items():
            entry = log.get(rel_path)
            if (
                entry is not None
                and entry.get("disk_state") != "missing"
                and entry.get("size") == size
                and entry.get("mtime_ns") == mtime_ns
            ):
                report.files_skipped += 1
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                report.errors.append((rel_path, f"Could not read note: {exc}"))
                continue
            to_check[rel_path] = (text, note_revision(text), size, mtime_ns)

        # 2. Relink notes that moved: a vanished logged path whose content hash uniquely
        #    matches a new path keeps its doc and artifacts; nothing is re-extracted.
        vanished = sorted(set(log) - set(on_disk))
        new_paths = [p for p in to_check if p not in log]
        by_hash_old: dict[str, list[str]] = {}
        for rel in vanished:
            by_hash_old.setdefault(log[rel]["content_hash"], []).append(rel)
        by_hash_new: dict[str, list[str]] = {}
        for rel in new_paths:
            by_hash_new.setdefault(to_check[rel][1], []).append(rel)
        for content_hash, olds in by_hash_old.items():
            news = by_hash_new.get(content_hash, [])
            if len(olds) != 1 or len(news) != 1:
                continue
            old_rel, new_rel = olds[0], news[0]
            _, _, size, mtime_ns = to_check.pop(new_rel)
            self.db.relink_document(
                log[old_rel]["doc_id"], old_rel, new_rel, size=size, mtime_ns=mtime_ns
            )
            vanished.remove(old_rel)
            report.files_moved += 1

        # 3. A note whose file is gone keeps its facts and log entry, recorded as missing.
        for missing_rel in vanished:
            if log[missing_rel].get("disk_state") != "missing":
                self.db.update_ingestion_stat(missing_rel, None, None, disk_state="missing")
                report.files_missing += 1

        # 4. Process new files; an ingested note is final.
        used_doc_ids = {e["doc_id"] for rel, e in self.db.get_ingestion_log().items()}
        for rel_path, (text, content_hash, size, mtime_ns) in to_check.items():
            existing_entry = log.get(rel_path)
            if existing_entry is not None:
                # Remember the stat so the next run skips the read, and flag a changed file.
                changed = existing_entry["content_hash"] != content_hash
                self.db.update_ingestion_stat(
                    rel_path, size, mtime_ns, disk_state="changed" if changed else "current"
                )
                if changed and existing_entry.get("disk_state") != "changed":
                    report.files_changed += 1
                else:
                    report.files_skipped += 1
                continue
            doc_id = _new_doc_id(rel_path, used_doc_ids)
            used_doc_ids.add(doc_id)
            try:
                self._process_document(
                    rel_path=rel_path,
                    doc_id=doc_id,
                    text=text,
                    content_hash=content_hash,
                    affected_company_ids=affected_company_ids,
                    report=report,
                    size=size,
                    mtime_ns=mtime_ns,
                    verify_current=lambda: self._check_note_state(rel_path, None),
                )
            except (LeaseLostError, RegistryChangedError):
                raise
            except Exception as exc:  # noqa: BLE001
                report.errors.append((rel_path, str(exc)))

        # 3. Synthesize consensus views in the DB for affected companies.
        target_company_ids = sorted(
            n.id
            for n in self.db.list_nodes(node_type="entity", limit=5000)
            if n.facets.get("entity_type") == "company"
        ) if rebuild_consensus else sorted(affected_company_ids)
        with self.db.transaction():
            if rebuild_consensus:
                self._evidence_changed(target_company_ids)
            self.notes_finished(report)

        self.refresh_consensus(target_company_ids, report)
        return report

    def refresh_consensus(
        self, company_ids: list[str] | set[str], report: IngestReport | None = None,
    ) -> IngestReport:
        """Rebuild consensus for each company, recording updates and failures in `report`."""
        report = report if report is not None else IngestReport()
        for company_id in sorted(company_ids):
            company = self.db.get_node(company_id)
            label = company.name if company else company_id
            try:
                self.before_model_call()
                updated = self._rebuild_company_consensus(company_id)
                if updated:
                    report.consensus_updated_for.append(label)
            except (LeaseLostError, RegistryChangedError):
                raise
            except StaleConsensusError as exc:
                report.errors.append((f"consensus:{label}", str(exc)))
            except Exception as exc:  # noqa: BLE001
                report.errors.append((f"consensus:{label}", str(exc)))
                logger.warning("Could not refresh consensus for %s: %s", label, exc)
                self.db.jobs.fail_consensus(company_id, str(exc), datetime.now(UTC))
        return report


def _merge_stages(results: list[ExtractionResult]) -> ExtractionResult:
    """One `ExtractionResult` holding the nodes, edges and numbers of `results`, and the passage the event run
    names for the note's publish date; the edge objects are shared."""
    return ExtractionResult.model_construct(
        entities=[n for r in results for n in r.entities],
        themes=[n for r in results for n in r.themes],
        events=[n for r in results for n in r.events],
        views=[n for r in results for n in r.views],
        edges=[e for r in results for e in r.edges],
        observations=[o for r in results for o in r.observations],
        published_text=next((r.published_text for r in results if r.published_text), None),
    )


def _resolve_embedding_provenance(llm: Any) -> tuple[str | None, str | None]:
    """Extract the active embedding provider and model name from `llm`."""
    last_prov = getattr(llm, "last_embedding_provider", None)
    providers = getattr(llm, "embedding_providers", None)
    if providers:
        selected = None
        if last_prov:
            for prov in providers:
                if getattr(prov, "name", None) == last_prov:
                    selected = prov
                    break
        if selected is None:
            selected = providers[0]
        return getattr(selected, "name", last_prov), getattr(selected, "embedding_model", None)
    return (
        last_prov or getattr(llm, "name", None),
        getattr(llm, "embedding_model", None),
    )


def reembed_all_nodes(db: OntologyDB, llm: LLMClient) -> ReembedReport:
    """Recompute and atomically replace vector embeddings for all nodes in `db`."""
    if db.read_only:
        raise ValueError("reembed_all_nodes requires a writable OntologyDB.")  # noqa: TRY003

    nodes = db.list_all_nodes()
    if nodes:
        texts = [node_embedding_text(node) for node in nodes]
        vectors = llm.embed_texts(texts)
        if len(vectors) != len(nodes):
            raise ValueError(  # noqa: TRY003
                f"Embedding count mismatch: expected {len(nodes)}, got {len(vectors)}"
            )
        mapping = {node.id: vec for node, vec in zip(nodes, vectors, strict=True)}
        reembedded = db.replace_node_embeddings(mapping, prune_orphans=True)
    else:
        reembedded = 0

    provider_name, model_name = _resolve_embedding_provenance(llm)
    if provider_name:
        db.set_metadata("embedding_provider", provider_name)
    if model_name:
        db.set_metadata("embedding_model", model_name)
    db.set_metadata("embedding_dim", str(db.embedding_dim))
    db.set_metadata("reembedded_at", datetime.now(UTC).isoformat())

    return ReembedReport(
        total_nodes=len(nodes),
        reembedded=reembedded,
        provider=provider_name,
        model=model_name,
        embedding_dim=db.embedding_dim,
    )


def _new_doc_id(rel_path: str, used: set[str]) -> str:
    """Path-derived doc ID, salted if a moved note already holds the plain one."""
    candidate = f"doc_{hashlib.sha256(rel_path.encode('utf-8')).hexdigest()[:12]}"
    salt = 0
    while candidate in used:
        salt += 1
        candidate = f"doc_{hashlib.sha256(f'{rel_path}#{salt}'.encode()).hexdigest()[:12]}"
    return candidate


def _resolve_sentiment(*candidates: Any) -> str:
    """First candidate that normalizes to a valid sentiment, in the order given; else neutral."""
    for candidate in candidates:
        value = normalize_sentiment(candidate)
        if value is not None:
            return value
    return "neutral"


def _build_event_node(
    ev: Any, *, event_type: str | None, doc_id: str, source_meta: dict[str, Any], now: datetime
) -> Node:
    facets = facets_list_to_dict(ev.facets)
    facets["event_type"] = event_type
    if ev.event_date:
        facets["event_date"] = ev.event_date
    # A `Period` is stored as `{start, end}`. Any other answer stays as given, so the facet check refuses it.
    if ev.period is not None:
        facets["period"] = ev.period.model_dump(mode="json") if isinstance(ev.period, Period) else ev.period
    facets["status"] = ev.status
    explicit = ev.sentiment if "sentiment" in ev.model_fields_set else None
    # Precedence: explicitly extracted field, then a sentiment facet, then the model default.
    facets["sentiment"] = _resolve_sentiment(explicit, facets.get("sentiment"), ev.sentiment)
    facets["source"] = _build_node_source(source_meta, facets)
    return Node(
        id=_make_node_id("evt", ev.name),
        node_type="event",
        name=ev.name.strip(),
        summary=ev.summary.strip(),
        aliases=[],
        facets=facets,
        source_doc_id=doc_id,
        created_at=now,
        updated_at=now,
    )


def _build_view_node(
    vw: Any, *, view_type: str | None, doc_id: str, source_meta: dict[str, Any], now: datetime
) -> Node:
    facets = facets_list_to_dict(vw.facets)
    vtype = view_type
    if vtype == "consensus":
        vtype = "pm_view"
    facets["view_type"] = vtype
    facets["stance"] = vw.stance
    # Precedence: extracted field, then a sentiment facet, then the stance.
    facets["sentiment"] = _resolve_sentiment(
        vw.sentiment, facets.get("sentiment"), derive_sentiment_from_stance(facets["stance"])
    )
    facets["support_strength"] = vw.support_strength
    facets["conviction"] = vw.conviction
    if vw.as_of:
        facets["as_of"] = vw.as_of
    facets["source"] = _build_node_source(source_meta, facets)
    return Node(
        id=_make_node_id("vw", vw.name),
        node_type="view",
        name=vw.name.strip(),
        summary=vw.summary.strip(),
        aliases=[],
        facets=facets,
        source_doc_id=doc_id,
        created_at=now,
        updated_at=now,
    )


def reembed_nodes(db: OntologyDB, llm: Any, node_ids: list[str]) -> int:
    """Recompute and store embeddings for `node_ids` (e.g. merge survivors); returns the count."""
    if db.read_only:
        raise ValueError("reembed_nodes requires a writable OntologyDB.")  # noqa: TRY003
    nodes = db.get_nodes(node_ids)
    if not nodes:
        return 0
    vectors = llm.embed_texts([node_embedding_text(node) for node in nodes])
    mapping = {node.id: vec for node, vec in zip(nodes, vectors, strict=True)}
    return db.replace_node_embeddings(mapping, prune_orphans=False)

def _build_node_source(base_meta: dict[str, Any], facets: dict[str, Any]) -> dict[str, Any]:
    """Combine file provenance with any author/title/kind extracted from text."""
    source = dict(base_meta)
    for src_key, target_key in (
        ("author", "author"),
        ("source_kind", "kind"),
        ("source_title", "title"),
        ("source_date", "date"),
    ):
        val = facets.get(src_key)
        if val not in (None, ""):
            source[target_key] = val
    return source

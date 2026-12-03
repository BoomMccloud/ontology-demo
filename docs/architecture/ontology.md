# Ontology

The domain model and its vocabulary: what a node, an edge, and a facet are,
which enum facet values and relation names are allowed. Everything else in the
app reads or writes these shapes. These files import no app module outside this
layer.

## Domain rules

What the types mean and the rules that are easy to get wrong. The lists
themselves (subtypes, enum members and their definitions, relation endpoints,
aliases and descriptions, metrics, companies and their reporting currency) are in
`ontology_registry.json` and are not repeated here. Theses, catalysts and evidence
links are not ontology nodes: see [claims.md](claims.md).

### Node types

- **entity**: who or what something is about. `entity_type` is required.
  Products stay in event and view text and are not entities.
- **event**: something reported as happening, observed, expected or rumored.
  `event_type` is `news`, `earnings` or `meeting`, a bucket in which every member
  can resolve a catalyst once it has occurred. Information that can be publicly
  confirmed, such as government data with a source, is `news`. Private
  information, such as a channel contact, is a `meeting`. An event the model gives
  no type is stored as `news`. There is no `fact` or `catalyst` event type.
- Event `status`: `occurred` (it already happened), `rumored` (reported but
  unconfirmed) or `upcoming` (expected). Only an `occurred` event with an
  `event_date` can resolve a catalyst or be evidence.
- **view**: someone's claim or a market synthesis. `view_type` is `rumor`,
  `analyst_report`, `pm_view` or `consensus`. `consensus` is written only by
  synthesis, as Market consensus, with a `status` (`active` or `superseded`) and
  2–5 falsifiable `pillars`. Synthesis leaves out `pm_view`, and `pm_view` is
  never evidence for a thesis, so internal notes never grade our own theses.
- A rating word the model gives a view (`buy`, `hold`, `sell`, `cautious`) is read
  into `sentiment`, and `cautious` also sets low `conviction`. There is no
  `stance`: sentiment says the same thing.
- **theme**: a structural narrative spanning companies, with a `stage`.

### Edges

- Every edge stores a required `basis`: `extracted` (read from a source note) or
  `synthesized` (inferred by consensus synthesis). Synthesis writes `SUPPORTS`
  and `CONTRADICTS` only to a `view:consensus`. Only an `extracted` edge can be
  corrected.
- `SUPPORTS` and `CONTRADICTS` reach only a `view` or a `theme`, never an
  `event`. That is why a rumor is a `view:rumor`: events and views can back or
  challenge it.
- `RELATES_TO` says who or what an event or view concerns, and carries a
  per-company `sentiment` override.
- `SUPERSEDES` joins view to view (newer consensus replaces older) or event to
  event, never mixed. Only a PM adds the event one, and an event marked as
  replaced keeps its status, date and text. Replacing isn't merging.
- A relationship's `period` (on `BUY`, `COMPETE`, `OWNS` and `WORKS_AT`) has both
  ends, as the note states them. "Since 2019" in a note that states its own date
  runs from `2019` to that date. A period whose other end the note doesn't give
  isn't stored. An edge with no period is unknown, not "always". In one note,
  edges with the same ends and relation that differ in `period`, `role`, `area` or
  `product_type` are separate edges. A denied relationship ("A doesn't compete
  with B") isn't stored.

### Observations

An Observation is one note putting one value on one listed metric, for one
company and period. It isn't a node and no edge or claim reaches it. Its `kind`
is `actual`, `guidance` or `street_estimate`. Two notes make two, and a revision
adds one. A number for a metric that isn't listed isn't stored, and neither is the
team's own or one analyst's. Nothing is converted.

### What never happens

1. Nothing changes an event's `status` or `event_type`, or a view's `view_type`,
   after extraction. A rumored event never becomes an occurred one: a confirming
   note creates a new node.
2. Notes are append-only. The same real-world event in two notes is two nodes,
   and nothing deduplicates them.
3. No ontology edge reaches a claim row. `claim_evidence` bridges `nodes.id` to
   them.
4. Consensus `pillars` are text inside a `view:consensus` node and hold no edges.
5. Accuracy belongs to `entity:person`, never to a source document or an
   institution. A rumor carries no source-confirmation flag; it is weighed by its
   author's `accuracy` and the `SUPPORTS` and `CONTRADICTS` edges reaching it.

## Files

- `src/stock_ontology/models.py`: the shapes.
- `src/stock_ontology/vocab.py`: code's typed copy of the closed enum
  vocabularies, the built-in registry's base facet schema, the facets code
  depends on, and the shared signal filter rules.
- `src/stock_ontology/registry.py` and `ontology_registry.json`: the official
  ontology (relations, companies with their fiscal years and reporting currency,
  themes, metrics, aliases, official facet
  vocabularies, the facet schema, metadata limits, suggestions). The registry
  is the source. `load_registry` fails when `facet_vocabularies` differs from
  `vocab.py`, when `facet_schema` or `metadata_max_length` is missing, or when
  `facet_schema` lacks a facet code depends on. The per-type specs live only
  in the registry.

## Models (`models.py`)

- `Node` with `node_type` in `entity | event | view | theme`, plus `name`,
  `summary`, `aliases`, `facets`, and `source_doc_id`.
- `Edge` with `from_id`, `to_id`, `relation`, and `facets`.
- `Observation`: one note's number for a listed metric, company and period. It
  isn't a node or an edge.
- Official facets are typed: the registry's `facet_schema` gives each one a
  kind and a required flag, and `OntologyDB` enforces it on write (see
  Facet schema below). Facets the registry does not declare stay open.
- Sentiment helper: `resolve_item_sentiment` (edge, then node). `VALID_SENTIMENTS`
  and `normalize_sentiment` are re-exported from `vocab.py`.
- LLM structured-output shapes used by ingestion: `ExtractedEntity`,
  `ExtractedEvent`, `ExtractedView`, `ExtractedTheme`, `ExtractedEdge`,
  `ExtractedObservation`, `ExtractionResult`, `ConsensusSynthesis`, and `FacetKV`.
  `ExtractionResult` and `EventStageResult` hold `observations`; a bad value in
  one reads as None, so it can't fail the answer. The one note-level
  field is `published_text` on `ExtractionResult` and `EventStageResult`, the
  passage that gives the note's own publish date, or null. Their enum fields are
  typed with the vocab `Literal`s behind a before-validator, so an
  out-of-vocabulary value becomes the field's fallback (an unknown sentiment
  becomes missing). The required subtypes (`entity_type`, `event_type`,
  `view_type`, `stage`) are the exception: an out-of-vocabulary value becomes
  None, and the default applies only when the field is omitted.

## Vocabularies (`vocab.py`)

One `Vocabulary` per closed enum: `entity_type`, person `accuracy`,
`event_type`, event `status`, `view_type`, view `status`, `sentiment`,
`support_strength`, `conviction`, `stage`, and the edge facets `basis` and
`confidence`. Each lists its members with a one-line definition, an alias map
(for example `outperform` to `positive`, `rumour` to `rumor`, `stale` to
`superseded`), and an ingest fallback. `NODE_FACET_VOCABS` keys them by node
type, and `EDGE_FACET_VOCABS` holds the edge ones.

- One normalization rule: strip, lowercase, spaces and hyphens to `_`, then
  aliases. `coerce_<enum>` returns the member or None.
- Ingest stores the member or the fallback (`coerce_or_fallback`) for an
  optional facet. A facet the registry requires gets no fallback: a missing
  or out-of-vocabulary value fails the write, and the pipeline regenerates
  the extraction run that owns the item and every later run, up to 2 regenerations (`MAX_EXTRACTION_ATTEMPTS = 3`
  calls in `pipeline.py`) before the note fails. A bad optional `date` or
  `money` value also regenerates; if it is still bad on the last attempt, only
  that facet is dropped and counted in `IngestReport.invalid_facets_dropped`.
  Other bad optional facets, and any bad consensus facet, are dropped at once. A required subtype
  never takes a fallback. The extraction catalog lists each entity type's
  required facets from the registry (`entity_type_required_facets`), and the
  prompt tells the LLM to omit an entity whose required facet it cannot determine.
  Repair
  stores the member or the lowercased raw value, never the fallback
  (`canonicalize_stored`). Values are stored canonical, so readers compare
  them directly and never re-lowercase.
- The extraction prompt (`llm/prompts.py`), the agent tool schema, and the
  extraction model descriptions are generated from these lists.
  `tests/test_i18n.py` checks every member has an `enum.<group>.<member>`
  locale key.
- Signal filters: `parse_sentiment_filter`, `parse_category_filter` and
  `SIGNAL_CATEGORY_ALIASES` parse user input once. `matches_signal_filter`
  holds the category, rumor and sentiment rule that both the agent's
  `query_entity_signals` and web search (`search.SearchFilters.matches`) call.

## Facet schema (`facet_schema`)

`ontology_registry.json` declares, per node type and for edges, each official
facet's `kind` (`enum`, `number`, `date`, `text`, `list`, `money`, `period`)
and `required` flag.
It is a required registry field and the only copy of the per-type specs. An
entity type can add facets under `node["entity:<entity_type>"]`, layered on
`node["entity"]` (a layer key overrides the base); only entity subtypes are
layered, and a layer cannot redeclare `entity_type`. Adding such a
declaration is a registry edit with no code change. The shipped registry
declares `entity:person` requiring `role` and `organization`, and
`entity:company` requiring `sector`, all `text`; ingest regenerates an
extraction that omits them, as for any required facet.

Code checks only a minimum (`facet_schema_problems`): each spec is
`{kind, required}` with a known kind, node keys are a node type or
`entity:<member>`, and entity `entity_type`, event `event_type`, view
`view_type`, theme `stage` and edge `basis` are required enums. Every `enum`
facet must have a vocabulary in `facet_vocabularies`. `NODE_FACET_SCHEMA` and
`EDGE_FACET_SCHEMA` in `vocab.py` are only the built-in registry's base schema.
In the shipped registry, event `event_date` and view `as_of` are dates, event
`period` is a `period`, view `target_price` is `money`; the other vocabulary facets are optional enums. Entity types are
company, person, institution, sector and region. Products stay in event and
view text and are not entities. A
`money` value is `{amount, currency[, qualifier]}` with a 3-letter currency and
`qualifier: at_least` for a target like `NT$3100+`. Magnitudes parse exactly
(`USD 1.45B` is 1,450,000,000). A bare number or a plain
`$` names no currency and is refused. A `period` value is `{start, end}`
(`Period` in `types.py`), each end a year, month or day (`2024`, `2024-03`,
`2024-03-15`), with the start's first day not after the end's last day.

`facet_schema.relation.<RELATION>` layers facets on the base `edge` spec, the
way `entity:<type>` layers on `entity`. `EXPOSED_TO` requires `sentiment`;
`WORKS_AT.role`, `BUY.confidence`, `BUY.product_type`, `COMPETE.area`,
`OWNS.transaction_value` (money), and a `period` on `BUY`, `COMPETE`, `OWNS`
and `WORKS_AT` are optional. A layer must name a registry
relation and cannot redeclare `basis`. Consensus flags stay free-form.

`OntologyDB.upsert_edge` and `update_edge` refuse endpoints outside the
relation's `from_types` and `to_types`, unless both ends are one of its
`correction_types`. Only a relationship correction writes that second kind of
pair: `SUPERSEDES` joins two events only when a PM marks one as replaced.
Ingest reads only `from_types` and `to_types`, and holds any other edge in
`pending_edges`; `audit` reports it in `pending_endpoint_issues`, and `repair`
promotes it once the registry allows those endpoints.

`metadata_max_length` declares the max length of node `name` (200) and
`summary` (1,000); `check_metadata` refuses longer text on write.

- `OntologyRegistry.check_facets(node_type, facets)` (node_type None for an
  edge) returns the facets coerced to their kind, or raises
  `FacetSchemaError` (a `ValueError`). Coercion is lossless only
  (`coerce_facet_value`): a numeric string becomes a number, a date stays the
  ISO string it was, and an enum, required or optional, is stored as its
  vocabulary member or refused.
- Facets the registry does not declare pass through unchanged.
- `drop_uncoercible_optional(node_type, facets)` is the ingest rule: it removes
  optional official facets that cannot be coerced, including optional enums
  outside their vocabulary, and leaves required ones for `check_facets` to
  refuse.
- `check_relation(relation)` refuses a relation the registry does not map;
  `upsert_edge` and `update_edge` call it. The pipeline holds such an
  extracted edge in `pending_edges` instead (see [storage.md](storage.md)),
  where `audit` suggests the relation and `repair` promotes the edge once the
  registry maps it.
- `create_minimal_registry()`, the built-in default, declares a base
  `facet_schema`, the shipped `facet_vocabularies` and the same metadata
  limits, so an `OntologyDB` opened without a registry still enforces a
  schema. A registry without `facet_vocabularies`, `facet_schema` or
  `metadata_max_length` is refused; code's copy is never filled in.
- `OntologyDB.applied_registry` accepts an older member definition. Members, aliases and fallback must match code.
- `schema_stamp()` hashes `facet_vocabularies`, `facet_schema` and
  `metadata_max_length`. The database also records the applied version and
  its full official definition hash. See [storage.md](storage.md).

## Registry (`registry.py`)

`normalize_relation_name` is the one relation-name rule; `OntologyDB.upsert_edge`
and `update_edge` apply it on write.

`OntologyRegistry` holds canonical relations (with aliases, inverses, and
domain and range rules), core companies, house themes, facet aliases, the
official facet vocabularies (`facet_vocabularies`: per node type and for
edges, each vocabulary's members with definitions, aliases and fallback).
Pending suggestions are stored in a separate queue. Official edge facets are
the base `edge` facets, `sentiment` and `basis` (`extracted | synthesized`,
set by code at each edge write), plus the relation's own layer under
`facet_schema.relation` (`edge_facet_keys(relation)`). Other edge facet keys
stay free-form, and `audit` reports them in `non_official_edge_facet_keys`. `canonicalize_edge` maps a raw relation and
direction to the canonical form. `create_minimal_registry()` is the built-in
default. `load_registry` and `save_registry` read and write the JSON file.

## Used by

Every other module. A change here ripples everywhere, so keep it small and
additive. Renaming a field on `Node` or `Edge` also means changing the row
mapping in `db/schema.py` (see [storage.md](storage.md)).

## Tests

`tests/test_registry_audit.py` covers the registry. `tests/test_vocab.py`
covers the vocabularies, the facet schema and its drift check, kind coercion,
and filter rules. `tests/test_official_facets.py` covers enforcement,
regeneration and versioned migration end to end. The models are covered
through `tests/test_db.py`, `tests/test_pipeline.py`, and
`tests/test_relationships.py`.

"""Shared extraction and consensus synthesis prompts and formatting helpers."""

from __future__ import annotations

import json
import re
from typing import Any

from stock_ontology.models import EntityStageResult, EventStageResult, ExtractionResult, Node, ViewStageResult
from stock_ontology.vocab import (
    CONVICTION,
    ENTITY_TYPE,
    EVENT_STATUS,
    EVENT_TYPE,
    EXTRACTED_VIEW_TYPES,
    SENTIMENT,
    SUPPORT_STRENGTH,
    format_choices,
)

_SENTIMENTS = format_choices(SENTIMENT.members, sep=" | ")
_SENTIMENTS_TIGHT = format_choices(SENTIMENT.members, sep="|")

_PUBLISH_DATE_RULES = """Publish date of the document (not of an event or view):
- Set `published_text` to the shortest passage, copied verbatim with its label, that gives the exact day the document was published, such as `Published: 30 January 2027`. Use null when there is none or you are unsure.
- Only a date given as the document's own counts: one labelled "Published", "Released" or "Dated", or a dateline or a date under its title. An "As of" date, the date of a source it quotes, and a date only in its file name don't count.
- When it gives both an original and an updated date, use the updated date. When two dates both claim to be its publish date and it doesn't say why, use null.
- When the document says it's internal or private, use null.
"""

_RELATIONSHIP_RULES = """Relationship periods and denials (`BUY`, `COMPETE`, `OWNS`, `WORKS_AT`):
- When the document states when a relationship held, put it in a `period` facet as `{"start": ..., "end": ...}`. Write each end as `YYYY`, `YYYY-MM` or `YYYY-MM-DD`, at the level the document states it. Never guess a month or a day.
- "Since 2019" or "from 2019" ends at the note's own date when the document states one, such as `{"start": "2019", "end": "2026-11-30"}`.
- When the document doesn't give both ends, omit `period`. Never write an open-ended period.
- A relationship that differs in period, `role`, `area` or `product_type` is a separate edge: a CFO who later became CEO is two `WORKS_AT` edges.
- Never emit a relationship the document denies. "A doesn't compete with B" is no `COMPETE` edge.
"""

_OBSERVATION_RULES = """Observations (numbers for a listed metric):
- In `observations`, return every number the document states for a metric listed under "Metrics" at the end of the catalog. Return an empty list when there is none or no metric is listed. Other numbers, growth rates and changes aren't observations.
- `metric`: the listed name, exactly. `company_ref`: the company's ID, as in edges. Only for a company the metric covers.
- File a number only under the metric the document gives it. Operating margin, operating profit, operating expenses, cash flow, capex and one segment's revenue aren't total revenue or gross margin. Skip them, unless that metric is listed.
- `kind`: `actual` is what the company reported. `guidance` is what the company itself said it expects. `street_estimate` is the market's consensus, or the average of analysts' estimates.
- Skip the team's own numbers, one analyst's or one firm's estimate, and rumors.
- `period`: the period the number is for. Use `FY2027 Q1` or `FY2027` for a quarter or year of the company's own fiscal year, `2026-11` for a month, and `2026-10/2026-12` for a range of months. Skip a number with no period.
- `low` and `high`: the number in whole units (`140000000000` for `$140B`) or percent points (`47.9` for `47.9%`). A single number is both. Never calculate or convert a number.
- `currency`: the 3-letter code of the currency the document states, such as `USD` for `US$` and `TWD` for `NT$`. Use null for a plain `$` or none.
- `as_of`: the exact ISO date (YYYY-MM-DD) the document gives for that number, or null. Never guess a day.
- `words`: the shortest passage, copied verbatim, that states the whole number with its sign, currency and scale, and any label such as "Non-GAAP", "underlying" or "per ADR". GAAP and non-GAAP numbers are separate observations.
"""

EXTRACTION_SYSTEM_PROMPT = f"""You are an investment research ontology extractor for a stock fund.
Extract structured knowledge strictly using the 4 ontology node types and directed edges:

1. entity: Company, Person, Institution, Sector, or Region.
   - Do not extract products, technologies or platforms as entities. Keep them in the text of events and views.
   - Use canonical names (e.g., "NVIDIA", "TSMC", "Vertiv"). Put tickers/abbreviations in `aliases`.
   - Include `entity_type` ({format_choices(ENTITY_TYPE.members, sep=", ")}).
   - Every entity must carry the facets listed for its type under "Required entity facets" at the end of the catalog. If the document does not state one, use well-established public knowledge. If you still cannot determine a required facet, do not extract that entity.
   - Also add useful optional facets when discernible, such as `ticker` for companies and `credibility` (`high`|`medium`|`low`) for people.
2. event: Any objective observation, news item, earnings release, or meeting, past or upcoming.
   - `event_type`: {format_choices(EVENT_TYPE.members)}. Use `news` for information that can be publicly confirmed, such as government data with a source, and `meeting` for private information, such as a channel contact.
   - `status`: {format_choices(EVENT_STATUS.members)}.
   - Set `event_date` to the exact ISO date (YYYY-MM-DD) the event happened, was released, or is expected, or null when no exact day is given. Never guess a day.
   - `sentiment`: {_SENTIMENTS} reflecting directional impact on the primary subject (use `mixed` for offsetting effects or opposing multi-company impacts).
   - Put any document-specific source details you observe (e.g., `author`, `source_kind`, `source_title`, `source_date`) in `facets`.
3. view: Any subjective claim, rumor, analyst take, or PM note.
   - `view_type`: {format_choices(EXTRACTED_VIEW_TYPES)}.
   - NEVER emit `consensus` or `house_consensus` views from an individual document; fund consensus is synthesized separately.
   - Set `sentiment` ({_SENTIMENTS_TIGHT}: `positive` for a bullish call or buy rating, `negative` for a bearish call or sell rating (use `conviction: low` for a merely cautious view), `neutral` for a hold rating, or `mixed` when nuanced), `support_strength` ({format_choices(SUPPORT_STRENGTH.members, sep="|")}), and `conviction` ({format_choices(CONVICTION.members, sep="|")}).
   - Put an analyst price target in the `target_price` facet as a 3-letter currency code and amount, such as `USD 650` or `TWD 4000`, with a trailing `+` for "at least" (`TWD 3100+`). Use the currency the document states. Never write a bare number or a plain `$`.
   - Set `as_of` to an exact ISO date (YYYY-MM-DD), never a period like `Q3 2026`. Use the date the document gives for that view, which may be the date of the source it cites. Use null when no exact day is given. Never guess a day from a month or a quarter.
4. theme: A meta-narrative, secular trend, or investment thesis (e.g., "AI Data Center Power Bottleneck").

Resolution & linking rules:
- Every edge must carry the facets listed for its relation under "Required edge facets" at the end of the catalog.
- If an entity or theme already exists in the provided Existing Catalog, DO NOT create a duplicate node; reference its exact existing `id` in `edges` (`from_ref` / `to_ref`).
- Only create a new entity or theme (with a `temp_id` like `e1`, `t1`) when it is not present in the catalog.
- Reuse facet keys from Known Facets where appropriate, and add new snake_case facets on the fly whenever useful.
- Connect every extracted event and view to the entities and themes it concerns (`RELATES_TO`: `event|view -> entity|theme`), to its author (`AUTHORED_BY`: `event|view -> person|institution`), and to the views and themes it bears on (`SUPPORTS`, `CONTRADICTS`: `event|view -> view|theme`).
- When an `event` or `view` links to multiple companies with opposing impacts (e.g., positive for Company A, negative for Company B), set node-level `sentiment` to `mixed` (or the primary subject's polarity) and add a `sentiment` facet ({_SENTIMENTS}) on each company's `RELATES_TO` edge.
- Capture entity relationships strictly using the minimal directed vocabulary:
  - Entity -> Entity: `buyer --BUY--> seller` (use `BUY` for all supply-chain/customer links, never `SUPPLIES_TO`/`CUSTOMER_OF`), `company --COMPETE--> company`, `parent --OWNS--> child/institution`, `person --WORKS_AT--> company/institution`.
  - Entity -> Theme: `entity --EXPOSED_TO--> theme` with a `sentiment` facet ({_SENTIMENTS}) instead of emitting `BENEFITS_FROM`, `HURT_BY`, or duplicate `RELATES_TO`.

{_RELATIONSHIP_RULES}
{_PUBLISH_DATE_RULES}
{_OBSERVATION_RULES}"""

EXTRACTION_STAGES: tuple[str, ...] = ("entities", "events", "views")
"""Extraction runs for one note, in order. Each run links to what the earlier runs resolved."""

STAGE_SCHEMAS: dict[str, type[EntityStageResult | EventStageResult | ViewStageResult]] = {
    "entities": EntityStageResult,
    "events": EventStageResult,
    "views": ViewStageResult,
}

_STAGE_LINKING = """Linking rules:
- Reference nodes by the exact IDs listed in the prompt, in `from_ref` and `to_ref`.
- Every edge must carry the facets listed for its relation under "Required edge facets" at the end of the catalog.
- Reuse facet keys from Known Facets where appropriate, and add new snake_case facets when useful.
"""

ENTITY_STAGE_PROMPT = f"""You are an investment research ontology extractor for a stock fund.
This is run 1 of 3. Extract ONLY entities, themes, and the edges between them. Later runs extract events and views and can only link to what you return, so be exhaustive.

entity: Company, Person, Institution, Sector, or Region.
- Include every company, person and institution the document names, including analysts, executives, research firms, banks, customers, suppliers, competitors and acquisition targets.
- Do not extract products, technologies or platforms as entities.
- Use canonical names (e.g., "NVIDIA", "TSMC", "Vertiv"). Put tickers/abbreviations in `aliases`.
- Include `entity_type` ({format_choices(ENTITY_TYPE.members, sep=", ")}).
- Every entity must carry the facets listed for its type under "Required entity facets" at the end of the catalog. If the document does not state one, use well-established public knowledge. Omit an entity only if you still cannot determine a required facet.
- Also add useful optional facets when discernible, such as `ticker` for companies and `credibility` (`high`|`medium`|`low`) for people.

theme: A meta-narrative, secular trend, or investment thesis (e.g., "AI Data Center Power Bottleneck").

Resolution:
- If an entity or theme already exists in the Existing Catalog, set its `temp_id` to the exact existing `id` and return it, so later runs can link to it. Do not create a duplicate.
- Give a new entity or theme a `temp_id` like `e1` or `t1`.

Edges (use only these relations in this run):
- `person --WORKS_AT--> company/institution`: emit one for EVERY person the document ties to an employer, including each analyst and their firm and each executive and their company. Put the title in a `role` facet.
- `parent --OWNS--> child/institution`: for acquisitions and equity stakes. When the document states a deal value, put it in a `transaction_value` facet as a 3-letter currency code and amount, such as `USD 1.45B`.
- `buyer --BUY--> seller`: all supply-chain and customer links, never `SUPPLIES_TO` or `CUSTOMER_OF`.
- `company --COMPETE--> company`.
- `entity --EXPOSED_TO--> theme` with a `sentiment` facet ({_SENTIMENTS}), instead of `BENEFITS_FROM`, `HURT_BY` or `RELATES_TO`.

{_RELATIONSHIP_RULES}
{_STAGE_LINKING}"""

EVENT_STAGE_PROMPT = f"""You are an investment research ontology extractor for a stock fund.
This is run 2 of 3. Extract ONLY events and their edges, the numbers stated for listed metrics, and the passage that gives the document's publish date. Entities and themes are already resolved and listed in the prompt; do not create any.

event: Any objective observation, news item, earnings release, or meeting, past or upcoming.
- Give each event a `temp_id` like `ev1`.
- `event_type`: {format_choices(EVENT_TYPE.members)}. Use `news` for information that can be publicly confirmed, such as government data with a source, and `meeting` for private information, such as a channel contact.
- `status`: {format_choices(EVENT_STATUS.members)}.
- `sentiment`: {_SENTIMENTS} reflecting directional impact on the primary subject (use `mixed` for offsetting effects or opposing multi-company impacts).
- Set `event_date` to the exact ISO date (YYYY-MM-DD) the event happened, was released, or is expected. Use the date the document gives for that event, which may be the date of the source it cites. Use null when no exact day is given. Never guess a day from a month or a quarter.
- For an `earnings` event, `event_date` is the release date. Also set `period` to the `start` and `end` of the fiscal period the results cover, each written `YYYY`, `YYYY-MM` or `YYYY-MM-DD` as the document states it, when both are known. Use null otherwise.
- Keep products, technologies and platforms in the event's text.
- Put any document-specific source details you observe (e.g., `author`, `source_kind`, `source_title`, `source_date`) in `facets`.

Edges (use only these relations in this run):
- `event --RELATES_TO--> entity|theme` for each subject. When a multi-company event affects companies differently, set node `sentiment` to `mixed` and add a `sentiment` facet ({_SENTIMENTS}) on each company's `RELATES_TO` edge.
- `event --AUTHORED_BY--> person|institution`.

{_PUBLISH_DATE_RULES}
{_OBSERVATION_RULES}
{_STAGE_LINKING}"""

VIEW_STAGE_PROMPT = f"""You are an investment research ontology extractor for a stock fund.
This is run 3 of 3. Extract ONLY views and their edges. Entities, themes and events are already resolved and listed in the prompt; do not create any.

view: Any subjective claim, rumor, analyst take, or PM note. Extract one view per distinct analyst or firm opinion.
- Give each view a `temp_id` like `v1`.
- `view_type`: {format_choices(EXTRACTED_VIEW_TYPES)}.
- NEVER emit `consensus` or `house_consensus` views from an individual document; fund consensus is synthesized separately.
- Set `sentiment` ({_SENTIMENTS_TIGHT}: `positive` for a bullish call or buy rating, `negative` for a bearish call or sell rating (use `conviction: low` for a merely cautious view), `neutral` for a hold rating, or `mixed` when nuanced), `support_strength` ({format_choices(SUPPORT_STRENGTH.members, sep="|")}), and `conviction` ({format_choices(CONVICTION.members, sep="|")}).
- Put an analyst price target in the `target_price` facet as a 3-letter currency code and amount, such as `USD 650` or `TWD 4000`, with a trailing `+` for "at least" (`TWD 3100+`). Use the currency the document states. Never write a bare number or a plain `$`.
- Set `as_of` to an exact ISO date (YYYY-MM-DD), never a period like `Q3 2026`. Use the date the document gives for that view, which may be the date of the source it cites. Use null when no exact day is given. Never guess a day from a month or a quarter.

Edges (use only these relations in this run):
- `view --RELATES_TO--> entity|theme` for each subject, with a `sentiment` facet ({_SENTIMENTS}) on each company's edge when the view affects companies differently.
- `view --AUTHORED_BY--> person|institution`.
- `view|event --SUPPORTS--> view|theme` and `view|event --CONTRADICTS--> view|theme`, using the listed event IDs when an event is the evidence.

{_STAGE_LINKING}"""

STAGE_SYSTEM_PROMPTS: dict[str, str] = {
    "entities": ENTITY_STAGE_PROMPT,
    "events": EVENT_STAGE_PROMPT,
    "views": VIEW_STAGE_PROMPT,
}

CONSENSUS_SYSTEM_PROMPT = """You are a research analyst summarizing what the market thinks of a company.
Given the company, its events (news, earnings, meetings), outside views (analyst reports, rumors), and linked themes in the ontology, synthesize the market's current consensus view of the company.

Guidelines:
- Weigh confirmed news, earnings and meetings with primary contacts above uncorroborated or weak rumors.
- A rumor's `facets.authors` gives our `accuracy` rating of each person who wrote it: `high`, `medium`, `low`, or `unrated`. Weigh a rumor from a less accurate author lower than the same kind of rumor from a more accurate author. Treat `unrated` as no rating: weigh that rumor as you would without this field.
- Explicitly note unresolved risks or dissenting views.
- Produce 2-5 concrete, falsifiable `pillars` (assumptions that, if broken by a future meeting or event, would change the sentiment).
- Keep `summary` under 900 characters.
- Cite exact existing node IDs in `supporting_node_ids` and `contradicting_node_ids`. Only cite IDs present in the input context.
"""


def build_extraction_prompt(
    *,
    text: str,
    source_meta: dict[str, Any],
    existing_catalog: str,
    known_facets: dict[str, list[str]],
) -> str:
    """Build the user prompt for ontology document extraction."""
    return (
        f"Source file metadata: {json.dumps(source_meta)}\n\n"
        f"Existing Entities & Themes Catalog (reuse these IDs whenever matching; "
        f"canonical edge relations are listed at the end):\n"
        f"{existing_catalog or '(empty catalog)'}\n\n"
        f"Known Facet Keys by Node Type:\n{json.dumps(known_facets, indent=2)}\n\n"
        f"--- DOCUMENT START ---\n{text}\n--- DOCUMENT END ---"
    )


def build_stage_prompt(
    *,
    text: str,
    source_meta: dict[str, Any],
    existing_catalog: str,
    known_facets: dict[str, list[str]],
    prior: ExtractionResult,
) -> str:
    """Build the user prompt for one extraction run, listing what earlier runs resolved."""
    lines = [f"- [{n.temp_id}] (entity:{n.entity_type}) {n.name}" for n in prior.entities]
    lines += [f"- [{n.temp_id}] (theme) {n.name}" for n in prior.themes]
    lines += [f"- [{n.temp_id}] (event) {n.name}" for n in prior.events]
    resolved = (
        "Nodes resolved by earlier runs for this document (link to these exact IDs):\n" + "\n".join(lines) + "\n\n"
        if lines
        else ""
    )
    return resolved + build_extraction_prompt(
        text=text,
        source_meta=source_meta,
        existing_catalog=existing_catalog,
        known_facets=known_facets,
    )


def build_consensus_prompt(
    *,
    company: Node,
    events: list[Node],
    views: list[Node],
    themes: list[Node],
) -> str:
    """Build the user prompt for company consensus synthesis."""

    def _fmt(nodes: list[Node]) -> str:
        if not nodes:
            return "(none)"
        return json.dumps(
            [
                {
                    "id": n.id,
                    "node_type": n.node_type,
                    "name": n.name,
                    "summary": n.summary,
                    "facets": n.facets,
                }
                for n in nodes
            ],
            indent=2,
        )

    return (
        f"Target Company:\n{json.dumps({'id': company.id, 'name': company.name, 'summary': company.summary, 'facets': company.facets}, indent=2)}\n\n"
        f"Linked Events (news, earnings, meetings):\n{_fmt(events)}\n\n"
        f"Linked Views (analyst reports, rumors):\n{_fmt(views)}\n\n"
        f"Linked Themes:\n{_fmt(themes)}"
    )



EVIDENCE_SYSTEM_PROMPT = """You are a research analyst reading new records against an equity fund's theses.
Each thesis is a statement about one company. Its catalysts are events that already occurred, each with the
outcome we predicted would follow. Given the theses and a note's new records, suggest which records are
evidence on which statements and outcomes. A portfolio manager weighs every suggestion, so suggest only links
a careful reader would accept.

Guidelines:
- Put a link in `thesis_links` when the record bears on the thesis's statement: `supports` when it is evidence
  the statement holds, `contradicts` when it is evidence it does not.
- Put a link in `outcome_links` only when the record shows something about that outcome, for the period the
  outcome is about: `supports` when it is evidence the outcome came true, `contradicts` when it is evidence it
  did not. Judge the outcome itself, not whether it is good for the thesis or the company.
- Link only a record listed in that thesis's or catalyst's `record_ids`.
- One record may bear on several statements and outcomes; give each its own link.
- Cite only thesis, catalyst and record IDs present in the input.
- Return no links when no record bears on any statement or outcome.
"""


def build_evidence_prompt(*, theses: list[dict[str, Any]], records: list[dict[str, Any]]) -> str:
    """Build the user prompt for suggesting a note's records as evidence on theses and outcomes."""
    return (
        f"Theses (with their catalysts, and the records each can take):\n{json.dumps(theses, indent=2)}\n\n"
        f"New records from the note:\n{json.dumps(records, indent=2)}"
    )


def strip_json_fences(raw: str) -> str:
    """Strip optional markdown ```json fences around structured model responses."""
    text = raw.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else text

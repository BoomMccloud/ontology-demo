# Theme Catalysts

## Outcome

An analyst can record a thesis for a company under a theme, starting it as open, along with the catalyst events that would support or detract from it. When evidence arrives, the team can see whether each event occurred, whether its expected outcome followed, whether the team then accepted or rejected the thesis, and which part of the call was right or wrong.

[demo-data-model.md](../../prototypes/demo-data-model.md) holds the fixed choices, what each one stores, and which records can be chosen.

## How the two systems work together

The **ontology** holds facts that come from sources: companies, themes, events, the sources that report them, and the relationships between them. Facts only accumulate. They enter the ontology through ingestion or through a reviewed apply, and the ontology never refers to a claim.

The **claim graph** holds the team's beliefs: theses and catalysts. Beliefs have an author, a status, and a reason, and they change over time. Claim records point into the ontology by ID. The theme page and the company page each show the claims that touch them.

Keeping the two apart lets the team plan scenarios and score calls without changing the facts. A belief can be wrong. A fact can only be added to.

## Benefits

The team gets a shared list of companies it is watching under each theme, the events it is waiting for on each, and why each event should matter. Grading each catalyst twice, once for the event and once for its outcome, lets the team learn whether a miss came from the event not happening or from the event not having the expected effect.

## Model

### Ontology

- **Company.** An entity the team researches.
- **Theme.** A topic, such as the data center rollout or on-device AI. Theses for many companies, including competing ones, share a theme.
- **Event.** An objective record with a date and subtype (`news`, `earnings`, `meeting`, `fact`, or `catalyst`). Discrete corporate or market acts, filings, and releases (`news`, `earnings`, `meeting`) can resolve a watched catalyst event. Empirical data points (`fact`, such as surveys, lab tests, or dataset readings) are observations/evidence and never mark a catalyst event as `occurred`.
- **View.** A subjective take (`analyst_report`, `channel_check`, `rumor`, `pm_view`) or synthesized `consensus`. **Market consensus** synthesizes external views and facts (excluding `pm_view`) with falsifiable `pillars` as a thesis's baseline, distinct from the team's **House view** (theses in the claim graph). Rumors (`view:rumor`) are corroborated or challenged via ontology `SUPPORTS` / `CONTRADICTS` edges from other events or views and weighed by person `accuracy` on `entity:person` — never by a separate source-confirmation flag.
- **Source.** A note or document stored as provenance on extracted nodes and edges. Credibility and `accuracy` belong to people (`entity:person`), not to source documents.

A company belongs to a theme only through a thesis. Sources that link a company to a theme suggest it as a candidate. They do not make it part of the theme.

### Claim graph

- **Thesis.** One company's investment idea under one theme, such as "Apple Intelligence will drive an iPhone upgrade cycle" for Apple under on-device AI. Each company qualifies on its own: when two Android makers could both benefit from on-device AI, each gets its own thesis, even with the same wording, and each is judged separately. A thesis is open, accepted, or rejected. Accept and Reject settle it, and a settled thesis asks nothing until someone reopens it. Every status change records a reason. Only an analyst settles or reopens one, with a written reason, and nothing asks them to. The reason can be their own, such as "already ships 1.6T modules in volume to two hyperscalers," so the team can accept a thesis without inventing a catalyst. A thesis also records its horizon and success test: when it will be graded and what counts as right.
- **Catalyst.** A discrete, falsifiable action, filing, release, or announcement the thesis is waiting for (`event:news`, `event:earnings`, or `event:meeting`), its window, and what it would mean — never a survey, lab test, dataset, rumor, or routine guaranteed event. It belongs to one thesis and cannot exist on its own. It has a polarity, support or detract, an expected outcome, a date to settle that outcome by, and the reason the event should lead to it. It is graded twice:
  - **Occurred.** Occurred when an analyst links `event_id` to a matching discrete ontology event (`news`, `earnings`, or `meeting`), did not occur when the window passes, or open. The event is about the thesis's company, has a date, and isn't dated before the catalyst was added. Surveys, lab tests, channel checks, analyst reports, and rumors never set `occurred`.
  - **Followed.** Whether the expected outcome then happened: followed, did not follow, or open, with the evidence for it. Grading by hand, with no evidence, is allowed and labeled. A grade is about its own period, so a later period is evidence on the thesis and not a reason to change it. A catalyst that did not occur is not graded on this.
- **Evidence (`claim_evidence`).** Links an ontology `event` or `view` node (`supports` or `contradicts`) either to a **thesis** (`catalyst_id` null, when data bears on the thesis as a whole, such as a user survey) or to a specific **catalyst** (`catalyst_id` set, when data bears on that catalyst's expected outcome, after its event occurred, such as earnings results, a channel check, or a rumor). Evidence is an external record with a date, never our own `pm_view`. It informs outcome grading and thesis decisions, only an event raises a question, can be removed if wrongly linked, and never sets `occurred`.
- **Proposed fact.** A change to the ontology that a scenario or a resolved catalyst suggests, such as Supplier X becoming a qualified supplier to a hyperscaler. It stays in the claim graph until an analyst reviews it and applies it through the existing write workflow.

| Occurred | Followed | What the team learns |
| --- | --- | --- |
| Occurred | Followed | The call was right. |
| Occurred | Did not follow | The event happened, but the stated reason was wrong or not enough. |
| Did not occur | Not graded | The event or timing call was wrong. The mechanism is still untested. |
| Open | Open | The team is still watching. |

The app never asks about a thesis. A PM accepts, rejects or reopens it on the company page, which shows its predictions, their grades and its evidence. New evidence on an open thesis is listed on Home and asks nothing. Accepting or rejecting takes that evidence in. Evidence behind a grade isn't copied to the thesis.

Questions are only about a catalyst: whether an event is the one it watches for, or whether its prediction came true. Only an event raises one. A view (analyst report, channel check, rumor) is shown and never does.

A catalyst is a belief, and the event it waits for is a fact. The event, once it happens, lives in the ontology. When two theses watch the same event, each keeps its own catalyst, with its own window and test for occurrence, and both resolve by linking the same ontology event. One company page shows every thesis and catalyst on that company. One theme page lists every company's thesis side by side.

A catalyst holds one expected outcome. Watching one event for several effects means one catalyst per effect, each linking the same ontology event when it occurs. [Scenarios & Prediction](scenarios-and-prediction.md) adds mutually exclusive outcomes with probabilities on one event, and splits the outcome into its own record then.

## Data entry

The analyst works with companies and themes. Company and theme pages are distinct entry points for different workflows, and the forms create the underlying records.

- **Company page (primary entry point for creating a thesis).** When watching a company, the analyst starts from that company's page (`+` → **Add a thesis**), anchors the thesis to the company under a theme (such as `Apple` under `Edge AI`), and configures it in a one-page builder:
  1. State the thesis and choose *open*, or *accept* with a reason, and optionally add any custom drivers already in mind.
  2. Populate with ontology findings: the company's consensus baseline from the ontology, plus supporting and detracting drivers, each with its observable watch event and window.
  3. Add the relevant drivers to the thesis, each becoming a catalyst with its polarity, outcome, and reason, then save to monitor incoming news against them on the live thesis view.
- **Theme page (primary entry point for discovery and shared wording).** On the theme page, the analyst discovers and compares companies that carry similar theses under the same theme, or writes one thesis statement and applies it to several companies at once. Each company gets its own thesis and qualifies separately.
- **Add a catalyst.** On a thesis, the analyst adds another catalyst: the event to watch, by when, its polarity, the expected outcome, and why the event should lead to it.
- **Suggested candidates.** The theme page lists companies that sources link to the theme but that have no thesis under it. Each has an action that opens *Add a thesis* with the company and theme filled in.

Adding competing outcomes is a separate action, kept off the main form until scenario planning.

## Scope

This epic is analyst-driven. Thesis status is the analyst's recorded decision, not a probability. Probability distributions over outcomes, automated impact-diff proposals, and forecast calibration are out of scope here. [Scenarios & Prediction](scenarios-and-prediction.md) covers proposed diffs, weighted outcomes, and calibration.

## Phasing

### Phase 1. Establish the claim graph

On a company or theme page, an analyst records a thesis and its catalysts through the data entry form above. On the company page, the analyst sees the company's theses and their catalysts. On the theme page, the analyst sees every company's thesis under that theme.

The phase is complete when a teammate can start from the company, the theme, or the thesis and reach the thesis's status, its reason, its catalysts, their expected outcomes, and what would resolve each. Recording these analyst-authored expectations is the full scope of Phase 1.

The first Phase 1 build (proposal `theme-catalysts-phase-1`) stored a thesis shared by several companies, with a membership per company and a separate prediction under each catalyst. The model above replaces both: membership folds into a per-company thesis, and the prediction folds into the catalyst.

### Phase 2. Establish the feedback loop

Link discrete ingested ontology events (`event:news`, `event:earnings`, `event:meeting`) to the catalyst they resolve (`occurred`), and attach events and views (`event:fact`, `view:channel_check`, `view:analyst_report`, `view:rumor`) via `claim_evidence` as supporting or contradicting evidence on a thesis or catalyst outcome. The analyst marks whether the discrete catalyst event occurred and, separately, whether its outcome followed. Each can have a different date. Leave an item waiting when the evidence is insufficient. When a catalyst's window passes without the discrete event, record it as did not occur and leave the thesis's status unchanged.

Notes are append-only: a note never changes once ingested, and new information is a new note. Before any job stores a match, ingestion must protect matched events:

- A note with a matched event is never extracted again, whether by a changed file, a forced run or Process. Its records and the match stay, and the run reports the note as skipped and why.
- If that note's file disappears, or is moved and edited, its records and the match stay and the run reports it. One such note never stops the others from being ingested.
- Orphan repair keeps a document that holds a matched event and reports it.
- Notes without a matched event are ingested as they are today.

When new evidence reaches an open thesis, the analyst accepts it, rejects it or leaves it open, and records the reasoning. There is one default user until login exists. Who predicted, graded and settled is stored once it does, along with a lock or a dated history, because a PM's performance depends on both. When the evidence warrants a new fact, record it as a proposed fact and review it before applying it through the existing write workflow. [Scenarios & Prediction](scenarios-and-prediction.md) covers proposals for graph changes and forecasts. Count repeated coverage of the same underlying event as one piece of evidence, and keep rumors labeled as `view:rumor` with their ontology `SUPPORTS` / `CONTRADICTS` edges and author `accuracy` rather than a separate manual source-confirmation gate.

### Later. Score the thesis against the world

The user's loop is: a catalyst occurs, the team accepts the thesis, the team invests, and the team observes the outcome. Phase 2 grades only the first two steps: whether the event happened and whether its outcome followed and the thesis was settled. A later phase grades the thesis itself against its horizon and success test, so each call has three answers: did the catalyst occur, did the team act, and was the thesis right.

Open question: what makes a thesis right for a company?

- Market outcome: the stock beats a stated benchmark over the horizon after the thesis is accepted.
- Fundamental outcome: the mechanism shows up in reported numbers, such as rollout revenue growing.
- Both, recorded separately, which catches a right thesis on the wrong stock and the reverse.

Whatever the answer, the horizon and success test are written down on the thesis when the thesis is accepted, so the grade is set before the outcome is known.

## Draft user journey

### Track a supplier qualification against a thesis

1. In Phase 1, an analyst opens the data center rollout theme and adds a thesis for Supplier A, "the rollout benefits Supplier A's optical modules," as *accept*, with the reason that it already ships 1.6T modules in volume to two hyperscalers.
2. The analyst adds a thesis for Supplier X with the same idea, as *open*. Its 1.6T modules are not yet qualified at any hyperscaler. The analyst is waiting for qualification with a hyperscaler by the end of Q2, because it would unlock volume orders tied to the rollout. Supplier X's thesis stays open with that supporting catalyst. Supplier A and Supplier X qualify separately.
3. A teammate opens the rollout theme, sees both suppliers' theses side by side, and opens Supplier X's to see the qualification catalyst and what the team expects it to do.
4. In Phase 2, Supplier X announces the qualification in May. Ingestion records the announcement as an event. The analyst links it to the catalyst, which becomes occurred. Its outcome stays open, and so does Supplier X's thesis.
5. Two quarters later, channel checks show the hyperscaler has placed only sample orders, because it is sourcing volume from incumbents. The analyst links the evidence, marks the catalyst's outcome as did not follow, and leaves Supplier X's thesis open. The team can see the original expectation, the event that happened, and that the outcome did not follow.

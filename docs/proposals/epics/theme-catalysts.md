# Theme Catalysts

## Outcome

An analyst can record a thesis for a company under a theme, starting it as a candidate, along with the catalyst events that would confirm or break it. When evidence arrives, the team can see whether each event happened, whether its expected outcome followed, whether the company then moved in or out, and which part of the call was right or wrong.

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
- **Event.** Something that happened, with a date.
- **View.** An analyst take, or the pipeline's synthesized consensus for a company. The consensus and its pillars are a thesis's baseline.
- **Source.** A note or document. Sources report events and views. Credibility lives on the source and its author.

A company belongs to a theme only through a thesis. Sources that link a company to a theme suggest it as a candidate. They do not make it part of the theme.

### Claim graph

- **Thesis.** One company's investment idea under one theme, such as "Apple Intelligence will drive an iPhone upgrade cycle" for Apple under on-device AI. Each company qualifies on its own: when two Android makers could both benefit from on-device AI, each gets its own thesis, even with the same wording, and each is judged separately. A thesis has a status of candidate, in, or out. Every status change records a reason. A change comes either from a resolved catalyst or from a direct analyst decision. A direct decision requires a written reason, such as "already ships 1.6T modules in volume to two hyperscalers," so the team can record a company it already considers in without inventing a catalyst. A thesis also records its horizon and success test: when it will be graded and what counts as right.
- **Catalyst.** An observable event the thesis is waiting for, its window, and what it would mean. It belongs to one thesis and cannot exist on its own. It has a polarity, support or detract, an expected outcome, and the reason the event should lead to that outcome. It is graded twice:
  - **Occurred.** Occurred when an analyst links it to an ontology event, did not occur when the window passes, or open.
  - **Followed.** Whether the expected outcome then happened: followed, did not follow, or open, with the evidence for it. A catalyst that did not occur is not graded on this.
- **Proposed fact.** A change to the ontology that a scenario or a resolved catalyst suggests, such as Supplier X becoming a qualified supplier to a hyperscaler. It stays in the claim graph until an analyst reviews it and applies it through the existing write workflow.

| Occurred | Followed | What the team learns |
| --- | --- | --- |
| Occurred | Followed | The call was right. |
| Occurred | Did not follow | The event happened, but the stated reason was wrong or not enough. |
| Did not occur | Not graded | The event or timing call was wrong. The mechanism is still untested. |
| Open | Open | The team is still watching. |

When a catalyst follows, its polarity sets the thesis's move:

| Polarity | Thesis status | Result |
| --- | --- | --- |
| Support | Candidate | Moves in. |
| Support | In | Stays in. The call is confirmed. |
| Detract | In | Moves out. |
| Detract | Candidate | Moves out. The company is dropped from the watch. |

A catalyst is a belief, and the event it waits for is a fact. The event, once it happens, lives in the ontology. When two theses watch the same event, each keeps its own catalyst, with its own window and test for occurrence, and both resolve by linking the same ontology event. One company page shows every thesis and catalyst on that company. One theme page lists every company's thesis side by side.

A catalyst holds one expected outcome. Watching one event for several effects means one catalyst per effect, each linking the same ontology event when it occurs. [Scenarios & Prediction](scenarios-and-prediction.md) adds mutually exclusive outcomes with probabilities on one event, and splits the outcome into its own record then.

## Data entry

The analyst works with companies and themes. Company and theme pages are distinct entry points for different workflows, and the forms create the underlying records.

- **Company page (primary entry point for creating a thesis).** When watching a company, the analyst starts from that company's page (`+` → **Add a thesis**), anchors the thesis to the company under a theme (such as `Apple` under `Edge AI`), and configures it in a one-page builder:
  1. State the thesis and choose *in* (with a reason) or *watching*, and optionally add any custom drivers already in mind.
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

Built by proposal `catalyst-resolution` (2026-11-29) except proposed facts and rumor corroboration. It replaces the catalyst in the model above, one watched event graded twice, with predictions and drivers:

- **Prediction.** A dated outcome that tests one thesis, with a polarity, support or detract, and the reason it tests it. The outcome is open, happened, or did not happen.
- **Driver.** A dated event that makes one prediction's outcome more or less likely, and why. A prediction has any number of drivers, including none, in a flat list. A driver is open, occurred, or did not occur.

The outcome can be graded whether or not a driver happened, and of the two only the outcome moves the thesis. The worker suggests links from each newly ingested note's events, whether it came in by Process, the scan or an `ingest` job, to a driver or an outcome, and the analyst accepts or rejects each on the thesis page. Keep an item open when the evidence is insufficient. When an outcome's date passes, it waits for the analyst's decision, which needs a reason. When a driver's date passes, it closes itself as did not occur, and accepting a late report reopens it. A closed driver never blocks outcome evidence.

When an outcome happens, by an accepted link or a decision, the thesis's status moves as the prediction's polarity sets, with the reason recorded. The first outcome verdict stands. The analyst can still edit the status directly. Retain the original expectation and a dated history of links, verdicts, and status changes, direct edits included, each with its reason. Count repeated coverage of the same underlying event as one piece of evidence in each driver and outcome it bears on.

Every ingested note is final, so linked events never disappear. If its file changes or is deleted, the original facts stay, the note is marked changed or missing, and a change is saved as a new note.

Still to build: when the evidence warrants a new fact, record it as a proposed fact and review it before applying it through the existing write workflow, and corroborate material changes prompted by rumors. [Scenarios & Prediction](scenarios-and-prediction.md) covers proposals for graph changes and forecasts.

### Later. Score the thesis against the world

The user's loop is: a catalyst occurs, the company moves in, the team invests, and the team observes the outcome. Phase 2 grades only the first two steps: whether the event happened and whether its outcome followed and moved the company. A later phase grades the thesis itself against its horizon and success test, so each call has three answers: did the catalyst occur, did the team act, and was the thesis right.

Open question: what makes a thesis right for a company?

- Market outcome: the stock beats a stated benchmark over the horizon after the company moves in.
- Fundamental outcome: the mechanism shows up in reported numbers, such as rollout revenue growing.
- Both, recorded separately, which catches a right thesis on the wrong stock and the reverse.

Whatever the answer, the horizon and success test are written down on the thesis when the company moves in, so the grade is set before the outcome is known.

## Draft user journey

### Track a supplier qualification against a thesis

1. In Phase 1, an analyst opens the data center rollout theme and adds a thesis for Supplier A, "the rollout benefits Supplier A's optical modules," as *in*, with the reason that it already ships 1.6T modules in volume to two hyperscalers.
2. The analyst adds a thesis for Supplier X with the same idea, as *watching*. Its 1.6T modules are not yet qualified at any hyperscaler. The analyst is waiting for qualification with a hyperscaler by the end of Q2, because it would unlock volume orders tied to the rollout. Supplier X's thesis becomes a candidate with that supporting catalyst. Supplier A and Supplier X qualify separately.
3. A teammate opens the rollout theme, sees both suppliers' theses side by side, and opens Supplier X's to see the qualification catalyst and what the team expects it to do.
4. In Phase 2, the analyst records the outcome as a prediction, "a hyperscaler places volume orders by the end of Q4," which supports the thesis, with the qualification as a driver that makes it more likely. Supplier X announces the qualification in May. Ingestion records the announcement as an event, and the analyst accepts the suggested link, so the driver becomes occurred. The outcome stays open, and Supplier X stays a candidate.
5. Two quarters later, the outcome's date passes. Channel checks show the hyperscaler has placed only sample orders, because it is sourcing volume from incumbents. The analyst decides the outcome did not happen, with that reason, and Supplier X stays a candidate. The team can see the original expectation, the driver that happened, and why the company did not move in.

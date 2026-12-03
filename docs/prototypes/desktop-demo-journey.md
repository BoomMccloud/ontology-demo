# Ontalpha Demo: User Journey

A PM uses Ontalpha for three jobs: settle what the news means for our predictions, add what they read or heard, and write down new ideas so they can be proved wrong. Every path ends in a graded prediction, an accepted or rejected thesis, a new thesis, or a clear answer.

This journey follows [ontolog-signal.html](ontolog-signal.html), built on the types in [ontology.md](../architecture/ontology.md) and the claim rules in [claims.md](../architecture/claims.md). Those pages fix the choices and what each one stores. All data is simulated, including the figures attached to real company names.

The page reads a file, in one of two ways:

| Open | Reads | Holds |
| --- | --- | --- |
| `ontolog-signal.html` | [signal-data.js](signal-data.js), written from the database by [signal_data.py](signal_data.py) | Every company, theme, event, view and consensus in `ontology.db`, with mock theses, catalysts and evidence that [signal_mock.py](signal_mock.py) adds to a copy through the worker |
| `ontolog-signal.html?scenario` | [signal-scenario.js](signal-scenario.js), typed | The scripted demo below, fixed at 1 Feb 2027. The journeys name its records |

Refresh the first with:

    uv run python docs/prototypes/signal_mock.py
    uv run python docs/prototypes/signal_data.py --db ontology-signal.db

Neither writes to `ontology.db`. What a person does on the page stays in the browser until a reload.

## The user

One PM who covers several companies across a few themes, on a desktop and a phone. The PM needs to know:

- What happened that affects what we believe?
- Were our predictions right, and if not, which part was wrong?
- Where does our house view differ from the market's?
- What should we watch next?

## The rules

| What changes | Only when |
| --- | --- |
| Events, views, evidence and market consensus | A source is processed |
| A prediction's two verdicts | The PM matches an event or grades the outcome |
| Evidence on our theses | A link is added, removed, or taken in by an answer |
| House view | The PM accepts, rejects or reopens a thesis, with a reason |

- **Everything shown** is read from a stored record or computed from one.
- **Evidence** is an external, dated record linked to a thesis or an outcome. Surveys, tests, channel checks and rumors are evidence. They never make an event occur. Our own notes aren't evidence.
- **A catalyst** is a cause and its effect: an act, why it matters, and the outcome we expect.
- **An act** is something a company or other party does on a date. It occurs only when the PM matches it to an ingested event. An event from before the prediction was added, or with no date, can't match.
- **An outcome** is a number reported after the act. It's graded only after the act occurred, with a record, or by hand and labeled so. Every prediction has a Settle by date.
- **Market consensus** is synthesized from outside views and facts. PM views are left out. It rests on pillars, assumptions that would change it if broken.
- **House view** is the list of our theses, with their statuses and reasons.
- **A rumor** keeps its label. The app shows what backs or contradicts it, and nobody has to confirm it.
- **Undecided** means we haven't accepted or rejected the thesis. **Accept** means we believe the thesis holds for that company, and **Reject** means we don't. Neither is a trade. Accept and Reject are settled, and ask nothing until someone reopens the thesis.
- **Only a new event** raises a question about a prediction, and only on an Undecided thesis. Views are shown and never ask.
- **The app never asks about a thesis.** Only the PM accepts, rejects or reopens one, on the thesis itself.
- A thesis names one company under one theme. The same words for two companies make two theses.
- The app raises reviews. It never grades or moves anything.

## Where things live

| Place | Question it answers | Work done there |
| --- | --- | --- |
| **Home** | What needs my judgment, what new evidence arrived, and what is coming up? | Match events, settle past dates, grade predictions |
| **Recently changed** | What was added or updated? | Open a company or source |
| **Themes** | What's happening across companies? | Compare theses, add one wording to several companies |
| **Sectors** | What do we believe across a sector's companies? | Compare theses, add one to a company without one |
| **Companies** | What do we believe about this company? | Add a thesis, answer questions |
| **House view page** | How well is each thesis supported? | Compare theses, open one |
| **Thesis** (opens over the page) | Why do we believe it, and what would change it? | Edit, link evidence, judge outcomes, decide |
| **Market consensus page** | What does the market believe, and what backs it? | Read every supporting and contradicting record |
| **Source page** | What did this source change? | Answer a simple question, go to the company page for the rest |
| **Search** | Where is it? | Open a company, theme, thesis or source |
| **Ask** | What do we hold on this? | Read an answer from current data |

| | Phone (under 600px) | Tablet (600 to 1179px) | Desktop (1180px and up) |
| --- | --- | --- | --- |
| Navigation | Bottom bar: Home, Themes, Sectors, Companies, Search | The same five in a rail | Left nav: Home, Recently changed, Coverage, Favorites, Recent |
| Review queue | List, then one item | Both side by side from 840px | Both side by side |
| Page sections | Strip above the page | Strip above the page | On this page, at right |
| Search | Its own screen | Its own screen | ⌘K |
| Ask | Full-screen sheet | Full screen below 840px, side panel above | Side panel |

## At a glance

| Journey | Starts when | Ends when |
| --- | --- | --- |
| 1. Daily review | The PM opens the app | Nothing is waiting |
| 2. Add a source | The PM has a note or report | The PM knows what it changed |
| 3. Watch a new idea | The PM forms a hunch | A thesis has events and dates |
| 4. Explore a theme | The PM asks what's happening | A company, a disagreement or a gap stands out |
| 5. Prepare on a company | A meeting or trade is coming | The PM can state both views |
| 6. Learn from past calls | A month or quarter ends | The PM knows which reasoning failed |

All six work in the demo.

## Catalysts in the demo

[workflow_seed.py](workflow_seed.py) holds them, with their dates and starting verdicts. It is their only copy.

## Journey 1. Daily review

**Goal:** clear everything that needs judgment, with enough context to judge it well.

Home opens with four questions, grouped by event: two on iOS 20.3, one on Apple's earnings, and one date passed. New evidence lists four records that ask nothing, such as Groq's channel check. Groq's 15 Feb date sits under Coming up.

[questions.md](questions.md) lists every question, when it's asked, its buttons and the state each leads to.

On the left, each event is a heading with one line for each question it raises. The card on the right shows one question: what we wrote, and what the records say. Hovering a button shows the state it leads to. A toast confirms each answer, with Undo.

| Step | The PM does | What changes | Waiting |
| --- | --- | --- | --- |
| 1 | iOS 20.3, first line, **Yes, this is it** | That catalyst only. The other line still asks | 3 |
| 2 | iOS 20.3, second line, **Yes, this is it** | The second catalyst | 2 |
| 3 | Apple earnings, **Yes, it came true** | Came true | 1 |
| 4 | Battery. Five events are eligible, and three are already matched. **Did not occur** | The prediction is never graded | 0 |
| 5 | Reads New evidence and Coming up, and opens a thesis if one needs a decision | Nothing, until the PM settles one | 0 |

**Undo** stays for eight seconds, or until the PM opens another page.

## Journey 2. Add a source

**Goal:** find out what a source does to our thinking.

1. From any page, the PM chooses **Add source**, then pastes text or chooses a text file.
2. The PM sets the title and date, and chooses **Process source**.
3. The result is a receipt. A one-line headline says whether there's anything to decide, and usually there isn't.

| Part | What it shows | What the PM does |
| --- | --- | --- |
| Headline | Questions this source raised, or "Nothing to decide", or "Saved. It doesn't touch anything we believe" | Reads it, and can leave |
| Our thesis | Each thesis it touches, any question it raised, and the verdicts once answered | Answers a simple question, or goes to the company page |
| What moved | One closed line each for market consensus and rumors | Opens a line if they want the detail |
| What we recorded | The events and views stored from it, closed | Checks the reading |
| Full source | The original text, closed | Reads it |

**Where a question is answered:**

- **Simple:** yes or no about one record, with nothing to type or pick. Answered here, showing only what we expected and what this source says, with a link to the full analysis on the company page.
- **Complex:** anything else. The page shows the question and **Review** on the company page.
- The question table decides which, so a new question sorts itself.
- Only questions this source raised are shown, and only an event raises one. All of them also wait on Home.

**Market consensus** shows a first build, a stance change, or changed pillars, read from the stored versions. A version that only rewords the text isn't shown. For each company, a source either moved consensus or is evidence on it, never both. Evidence on an older version says so.

**Done when:** the PM can say in ten seconds "this changes X" or "this changes nothing".

**If it goes wrong:** empty text, text already saved, and files over 200 KB are refused with the reason.

## Journey 3. Watch a new idea

**Goal:** write a belief so that it can later be proved wrong.

**First, write the belief.**

1. The PM chooses **Add thesis** on a company or theme. The one they came from is filled in. From a theme, one wording can go to several companies.
2. Each company's market consensus and its pillars are shown.
3. The PM writes how our view differs, says whether it's positive or negative for the company, starts it as Undecided, or Accept with a reason, and saves. Each company gets its own thesis. A thesis can be saved with no catalysts.

**Then, say what would settle it.**

4. The thesis opens over the company page, with its Supports and Detracts catalysts. Close, Esc or Back returns to the page. After several companies, the theme opens, and the PM goes to each company from there.
5. The PM chooses **Add what would prove us right** or **Add what would prove us wrong**. The column sets Supports or Detracts.
6. One card adds one catalyst: the event to watch, by, why it matters, what we predict, and settle by. All are required.
7. A hint on the card says what can match it: a dated act about that company, as news, an earnings release or a meeting. The app doesn't check the wording.

**If it's interrupted:** an unsaved thesis, card or wording edit is kept until it's saved, canceled or the page is reloaded.

**Later:** the PM can edit the wording, add catalysts, or remove ones whose event isn't answered. A saved catalyst can't be edited. Removing it and adding another gives it a new added date, so it can't be rewritten to match an event from before.

**Done when:** a colleague could say what would confirm it, what would break it, and by when.

## Journey 4. Explore a theme

**Goal:** see a pattern that one company can't show.

1. The PM opens Themes and filters by needs review, due in 30 days, we disagree or recently changed.
2. The PM opens Edge AI: Apple has two theses that disagree, Samsung has one, and TSMC has one.
3. Coming up shows the next dates across them.
4. The PM opens Samsung's thesis, which opens over Samsung's page.
5. In SRAM latency, Cerebras has no thesis, so the row offers **Add thesis**.

**Done when:** the PM has a company to chase, a disagreement to resolve, or a gap to fill.

## Journey 5. Prepare on a company

**Goal:** state both views, see how well each is supported, and know what would change ours.

1. The PM finds Apple in Favorites, with the number of reviews waiting beside it.
2. Market consensus and House view sit at the top. Market consensus shows its stance and up to three lines of what the market thinks. A longer summary opens in place.
3. House view is a ring of the records linked to our theses, by their stored sentiment: positive, negative, mixed or neutral. Each record counts once, and nothing is weighed or scored. A rejected thesis stops counting until it's reopened. A record also linked to another thesis still counts through that one. It opens the House view page, a grid with one row per thesis: sentiment, status, evidence against, evidence for and predictions graded. A darker cell has more records.
4. **See market consensus** opens the market consensus page, with its pillars and every record on a date line. Choosing one shows it in full and its link to our theses.
5. Choosing a thesis opens it over the page. Each catalyst is a lane from its event to its prediction, with its evidence on it. Choosing a lane shows the chain, any waiting question and its records. The PM can link evidence, match an event, grade a prediction or change the status. Close, Esc or Back returns to the page.
6. To do, Theses, and Events and views sit below.
7. The PM opens **Ask** for "What would change our mind on Apple?" or "How do we differ from the market?"

**Not shown:** Buy or Sell. Nothing stores it. A positive or negative thesis says what it means for the company, and Accept isn't a trade.

**Done when:** the PM can give the market's view, ours, how well each is supported, and the next date that tests them.

## Journey 6. Learn from past calls

**Goal:** learn which part of a call was wrong.

1. The PM opens a theme's Past calls, or asks "Which calls were right or wrong?"
2. Each call shows its two verdicts, and "Graded by hand, no record" where nothing backs the grade.

| Event | Outcome | What the PM learns |
| --- | --- | --- |
| Occurred | Came true | The call was right |
| Occurred | Did not come true | The reason was wrong or not enough |
| Did not occur | Never graded | The event or timing was wrong. The reasoning is untested |
| Occurred | Waiting | No answer yet |

3. There is one default user until login exists, so calls aren't scored per PM.

**Done when:** the PM has changed a live thesis, or is satisfied that none needs it.

## Demo script

About twelve minutes. Open `ontolog-signal.html?scenario`, then choose **Reset the mock** first, in the left nav or at the bottom of Search.

| Step | Do this | Say this | Waiting |
| --- | --- | --- | --- |
| 1 | Open Home | Four questions, each from a known state, under the event they're about | 4 |
| 2 | iOS 20.3, **Yes, this is it** on both lines | One event, two theses, two answers | 2 |
| 3 | Apple earnings, **Yes, it came true** | The earnings ask. The channel check is listed under them | 1 |
| 4 | Battery, **Did not occur** | Choose a record lists the eligible events. The lab test is a fact, so it isn't one of them | 0 |
| 5 | Scroll to New evidence | Weak evidence is shown and never asks | 0 |
| 6 | Apple page, **Add thesis**, the sample idea, **Save thesis** | Here's the market's view, and here's ours | 0 |
| 7 | **Add what would prove us right**, **Use sample text**, **Save**. Then the same for wrong, and **Close** | Here's what would prove us right or wrong, and by when | 0 |
| 8 | **Add source**, supplier call sample, **Process source** | It's a channel check. Home lists it under New evidence | 0 |
| 9 | **Add source**, Apple guidance sample, **Process source** | An event is against us. It's shown, and the PM decides | 0 |
| 10 | Apple page, "Holiday offers pulled iPhone demand forward", **Match an event** on the guidance catalyst, Apple guidance update, **Match**, and **Close** | The event occurred. The prediction waits for its own number | 0 |
| 11 | Upgrade-cycle thesis under Theses, **Change status**, **Reject**, with a reason | Only the PM settles a thesis | 0 |
| 12 | Same thesis, **Change status**, **Reopen**, with a reason, and **Close** | Settled means quiet, until someone reopens it | 0 |
| 13 | **Add source**, Groq sample, **Process source** | Guidance is an event we watch for | 1 |
| 14 | Groq event, **Yes, this is it**. Then **Yes, it came true** | The same record is the event and the evidence | 0 |
| 15 | **Recently changed** in the left nav | Every row is a stored record or its current state | 0 |

**On a phone:** open the same page at phone width. The script works the same way, and Back returns to the same place.

**Step 10** is matched by hand. Which source matches what is written in advance, so nothing suggests a match for a thesis added during the demo. Its result is due in October, so it stays Waiting.

**Before you present:** don't reload. It resets everything, including sources and theses you added.

## What the app has today

| Part of the demo | App today | Still needed |
| --- | --- | --- |
| Theses, catalysts and both verdict fields | Stored | Nothing |
| Adding one wording to several companies | On the theme page | A form on the company page |
| Editing and removing theses and catalysts | On the thesis page | Saved catalysts made read-only |
| Events, views, SUPPORTS and CONTRADICTS | Stored | Nothing |
| Market consensus and pillars | Synthesized with a new version on every rebuild, but includes PM views | PM views left out, a before and after, and a rule for when reworded pillars count as a change |
| Adding and processing notes | Works | The result page, including a wait for consensus after the records are stored |
| Matching an event, grading, evidence, settle by | Stored, with worker jobs that check them | Nothing in storage |
| Undecided, Accept, Reject | Stored as open, accept, reject. A thesis always starts open | The page still lets one start as Accept |
| Positive or negative thesis | Stored, required when a thesis is added | Nothing in storage |
| Rumors | Labeled, weighed by a person author's accuracy, can be supported or contradicted | Showing that on the rumor |
| Hint under the event | None | One fixed line on the catalyst form |
| Suggesting a match or a result | Embeddings and ABOUT edges stored | A similarity check |
| Ask about theses | Covers the ontology only | Access to theses and catalysts |
| Favorites | None found in the web app | Favorites |
| Phone navigation | Not compared | To be checked |

## Where each display comes from

| Display | Stored in |
| --- | --- |
| Events, views, dates, types | Nodes and their facets |
| Company's events and views | ABOUT edges |
| Market consensus, stance, pillars | The active consensus view |
| Its supporting and contradicting sources | SUPPORTS and CONTRADICTS edges |
| Before and after | SUPERSEDES edge to the earlier consensus. The statement that caused it isn't stored |
| What backs or contradicts a rumor | SUPPORTS and CONTRADICTS edges to the rumor view |
| House view ring | `sentiment` on the linked events and views, through `claim_evidence` |
| Positive or negative thesis | `claim_theses.sentiment` |
| Counts in the House view grid | Computed from `claim_evidence` and `claim_catalysts` |
| Evidence over time on the market consensus page | `SUPPORTS` and `CONTRADICTS` edges |
| House view, status, reason | `claim_theses` |
| What we watch for, dates, why it matters, outcome we predict, supports or detracts, verdicts, matched event | `claim_catalysts` |
| Evidence on our theses and outcomes | `claim_evidence` |
| Graded by hand, New evidence for or against | Computed from `claim_evidence` |
| Past due, Prediction, New evidence, Coming up, Past calls | Computed from the dates, verdicts, status and evidence above |
| Event match, and which evidence is suggested | Written in advance. The similarity check isn't built |
| Recently changed | Created times on nodes, updated times on theses and catalysts, and their current state |
| Favorites and recent pages | The browser, not the ontology |

Not offered, because nothing stores them: No on an event match, a history of edits, and who predicted or graded.

## Limits of the demo

These are about the scripted scenario. From the database, records with no stored date are listed beside the date line, there are no sample sources, and text you add is matched on company names only.

- **Samples:** only the five sample sources show a full analysis. Other text is matched on company names and exact repeats.
- **Groq:** its records and consensus are what the pipeline stored from three simulated notes, saved in [groq-run.json](groq-run.json). Extraction errors are kept as stored. Management statements came out as PM views, so our rule leaves them out of consensus evidence, and the supplier call is also a meeting event. The run's NVIDIA and theme records aren't shown. Everything else is made up.
- **Consensus changes:** outside Groq, which source moves consensus, and each version's support lists, are written in advance. The app makes a new version on every rebuild, so a reworded pillar would count as a change.
- **Not designed yet:** waiting for consensus, a long source, a failed run, and correcting a misread.
- **Files:** plain text and Markdown only.
- **Thesis wording:** not checked. Only the hint says what can match an event.
- **Sample idea:** it fills the thesis form and its two cards with made-up text. Nothing is stored until it's saved.
- **Links:** which source matches, supports or contradicts what is written in advance. Questions and answers are worked out from the data.
- **Record types:** text you type is labeled by simple word checks.
- **Match an event:** facts are left out. In `ontology.db`, some real acts are stored as facts, such as "Apple Introduces A20 Pro", so the app would miss them.
- **Authors:** only the rumor and the Morgan Stanley note have one. Accuracy is shown and doesn't change an answer.
- **Ask:** 12 fixed answers, one company at a time, with no memory of earlier questions.
- **Past calls:** the theme page shows a flat list. Ask groups it.
- **Time:** the date never moves, so a date moved later doesn't come due.
- **Display:** Signal style only, with no dark mode. Not tested on a real phone or with a screen reader.

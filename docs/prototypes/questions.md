# Every question and its states

Generated from the `connections` table in `ontolog-signal.html` by `validate_claim_connections.py --write`. Don't edit by hand.

## Needs review

A question is asked only in its state. Each possible state asks one question or none. Nothing asks about a thesis.

### 1. Is this the event we watch for?

`match`, C4, Event match

**Asked when:** Thesis: Undecided. Event: Waiting. Event date: Ahead. Suggested record: Some

| Button | State it leads to |
| --- | --- |
| Yes, this is it | Event: Occurred. Event linked |
| Leave waiting | Nothing changes |

### 2. The date has passed. Is one of our records the event?

`due_some`, C4, Past due

**Asked when:** Thesis: Undecided. Event: Waiting. Event date: Passed. Eligible record: Some

| Button | State it leads to |
| --- | --- |
| Choose a record | Event: Occurred. Event linked. Needs an event |
| Did not occur | Event: Did not occur. Prediction: Never graded |
| Leave waiting | Nothing changes |

### 3. The date has passed and we have no record of it. Mark it Did not occur?

`due_none`, C4, Past due

**Asked when:** Thesis: Undecided. Event: Waiting. Event date: Passed. Eligible record: None

| Button | State it leads to |
| --- | --- |
| Did not occur | Event: Did not occur. Prediction: Never graded |
| Leave waiting | Nothing changes |

### 4. Does this show our prediction came true?

`prediction_event`, C5, Prediction

**Asked when:** Thesis: Undecided. Event: Occurred. Prediction: Waiting. New event linked to the prediction: Some

| Button | State it leads to |
| --- | --- |
| Yes, it came true | Prediction: Came true. This record: Supports. New evidence: Acknowledged |
| No, it did not | Prediction: Did not come true. This record: Contradicts. New evidence: Acknowledged |
| Leave waiting | Nothing changes |

### 5. The settle by date has passed. Did our prediction come true?

`prediction_due`, C5, Prediction

**Asked when:** Thesis: Undecided. Event: Occurred. Prediction: Waiting. New event linked to the prediction: None. Settle by: Passed

| Button | State it leads to |
| --- | --- |
| Came true (only if an eligible record exists) | Prediction: Came true. Needs one or more records. Records: Supports. New evidence: Acknowledged |
| Did not come true (only if an eligible record exists) | Prediction: Did not come true. Needs one or more records. Records: Contradicts. New evidence: Acknowledged |
| Came true, by hand (only if no record is linked) | Prediction: Came true. No record |
| Did not come true, by hand (only if no record is linked) | Prediction: Did not come true. No record |
| Leave waiting | Nothing changes |

### 6. We graded this Came true, and a new event contradicts it. Change the grade?

`again_followed`, C5, Prediction

**Asked when:** Thesis: Undecided. Event: Occurred. Prediction: Came true. New event against the grade: Some

| Button | State it leads to |
| --- | --- |
| Keep Came true | Prediction: Came true. New evidence: Acknowledged |
| Change to Did not come true | Prediction: Did not come true. New evidence: Acknowledged |
| Back to waiting | Prediction: Waiting. New evidence: Acknowledged |

### 7. We graded this Did not come true, and a new event supports it. Change the grade?

`again_not`, C5, Prediction

**Asked when:** Thesis: Undecided. Event: Occurred. Prediction: Did not come true. New event against the grade: Some

| Button | State it leads to |
| --- | --- |
| Keep Did not come true | Prediction: Did not come true. New evidence: Acknowledged |
| Change to Came true | Prediction: Came true. New evidence: Acknowledged |
| Back to waiting | Prediction: Waiting. New evidence: Acknowledged |

## Company page

Actions a person starts. Nothing raises them.

### 1. Which event is it?

`page_event`, C4, Event

**Asked when:** A Waiting event on an Undecided thesis

| Button | State it leads to |
| --- | --- |
| Match an event | Event: Occurred. Event linked. Needs an event |

### 2. Did our prediction come true?

`page_grade`, C5, Prediction

**Asked when:** An event that occurred, a prediction that is Waiting, and no question raised

| Button | State it leads to |
| --- | --- |
| Came true (only if an eligible record exists) | Prediction: Came true. Needs one or more records. Records: Supports. New evidence: Acknowledged |
| Did not come true (only if an eligible record exists) | Prediction: Did not come true. Needs one or more records. Records: Contradicts. New evidence: Acknowledged |
| Came true, by hand (only if no record is linked) | Prediction: Came true. No record |
| Did not come true, by hand (only if no record is linked) | Prediction: Did not come true. No record |

### 3. Accept or reject this thesis?

`page_settle`, C7, Thesis

**Asked when:** An Undecided thesis

| Button | State it leads to |
| --- | --- |
| Accept | Thesis: Accept. Needs a reason. New evidence: Acknowledged |
| Reject | Thesis: Reject. Needs a reason. New evidence: Acknowledged |

### 4. Reopen this thesis?

`page_reopen`, C7, Thesis

**Asked when:** A thesis at Accept or Reject

| Button | State it leads to |
| --- | --- |
| Reopen | Thesis: Undecided. Needs a reason |

### 5. Keep this link?

`page_link`, C6, Evidence

**Asked when:** A New evidence link

| Button | State it leads to |
| --- | --- |
| Confirm (only if the link agrees with the grade) | Link: Acknowledged |
| Remove | Link: Removed |

## States that ask nothing

| Why |
| --- |
| The event's date is ahead and no record is suggested |
| Waiting for an event that shows the result, or for the settle by date |
| Graded, and no new event disagrees |
| The event did not occur, so the outcome is never graded |
| The thesis is settled |

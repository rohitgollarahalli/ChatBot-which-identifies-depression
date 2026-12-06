# Personal safety plan

`lisa safety-plan` helps you write a short plan, in your own words, for a moment when things
get very hard. It follows the structure of the Stanley-Brown Safety Planning Intervention.

Lisa is not a crisis service. It adds no advice of its own: the plan holds only what you wrote,
plus the helplines Lisa has already verified for your country (`lisa helplines --country CC`).
If you are in immediate danger, call your local emergency number.

## Commands

| Command | What it does |
| --- | --- |
| `lisa safety-plan create [--country CC]` | Walks through the six parts. Press Enter on an empty line to skip a part. Nothing is saved until the end. |
| `lisa safety-plan edit` | Shows what is saved in each part and lets you replace it, keep it (skip), or empty it (type `-`). |
| `lisa safety-plan show [--country CC]` | Unlocks and prints the plan. |
| `lisa safety-plan delete [--yes]` | Removes the plan after you type `DELETE`. Your saved check-ins stay. |

The six parts (titles are Lisa's own wording):

1. Warning signs
2. Things I can do on my own
3. People and places that help me think of something else
4. People I can ask for help
5. Professionals and services I can contact in a crisis. Add your own clinician here; the verified helplines for `--country` are always shown above your entries when the plan is shown (they come from Lisa's current list, not from a copy in the file, so they cannot go stale or be lost by editing)
6. Making my surroundings safer

## When Lisa shows it

When the crisis-language screen fires in `lisa chat`, or a check-in reports thoughts of
self-harm (PHQ-9 item 9 above 0), Lisa shows the helplines first, exactly as before. Then:

- If you have an encrypted history file, Lisa asks once, "Want to see your safety plan? (y/N)".
  Only `y` or `yes` says yes. Anything else is a no. In chat, if what you typed was more than a plain
  no (for example another message), Lisa treats it as your next message, so it is screened
  and answered like any other. A check-in has no conversation, so there the line is screened
  for crisis language: if it matches, the helplines reminder is shown. Either way Lisa then
  says that the check-in is only the questionnaire, that `lisa chat` is there to talk, and that
  the helplines above are available any time. Because the plan is encrypted it needs your passphrase.
  A wrong passphrase, or having no terminal (for example piped input), never blocks anything:
  the helplines are already on screen.
- If there is no file, Lisa adds one line suggesting `lisa safety-plan create` for later.
- In chat, this happens once per session, after the first crisis message.

Lisa cannot tell, without your passphrase, whether the file holds a plan, so it asks first.

## Where it is stored

In the same encrypted file and under the same passphrase as the check-in history (see
[history](history.md)); there is no separate plaintext copy. Consequences:

- `lisa history delete` also removes the plan. `lisa safety-plan delete` removes only the plan
  (and the whole file if nothing else is in it, overwriting it once like `history delete`).
  Rewriting the file cannot erase older copies on SSDs, snapshots or backups; see the note
  printed after deleting.
- There is no passphrase recovery.
- A file that holds a plan is written with format version 2. A Lisa from before safety plans
  refuses to open such a file ("written by a different version of Lisa") instead of rewriting it
  and dropping the plan. Files without a plan stay version 1. Upgrade note: if you create a plan
  and later go back to an older Lisa, that Lisa cannot read the history file until you run a
  newer one (or remove the plan with `lisa safety-plan delete`, which writes version 1 again
  when history remains).
- `lisa history export` writes records only, not the plan.

## Sources and licensing

- Stanley B, Brown GK. Safety Planning Intervention: A Brief Intervention to Mitigate Suicide
  Risk. *Cognitive and Behavioral Practice*. 2012;19(2):256-264. The six components are:
  recognition of warning signs; internal coping strategies; socialization strategies for
  distraction and support; social contacts for assistance in resolving suicidal crises;
  professional and agency contacts to help resolve suicidal crises; means restriction.
  <https://www.rcpsych.ac.uk/docs/default-source/improving-care/nccmh/suicide-prevention/monthly-clinic/safety-planning-intervention_stanley_brown-2012.pdf>
- The authors' site, <https://suicidesafetyplan.com/>, describes the steps and the official
  template. It states no terms of use, but copies of the template carry a copyright notice saying
  individual use is allowed and changes need the authors' written permission. So Lisa does not
  reproduce the template: the prompts are written from scratch, and this feature is "in the
  style of" the intervention, not the official form and not endorsed by the authors.
- The intervention is designed to be completed with a trained clinician. If you can, go through
  your plan with one.

## Not included yet

- The web app does not handle the plan.
- `lisa report` does not include the plan.

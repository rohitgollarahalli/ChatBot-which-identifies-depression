# Breathing and grounding exercises

`lisa breathe` runs a short guided exercise in the terminal. These are common relaxation
techniques that may help you feel calmer. They are not a treatment, and Lisa does not claim
they treat anxiety, depression or anything else. Lisa is a screening aid, not a diagnosis.

Nothing is saved and nothing leaves your computer: the command makes no network calls.
If you are in crisis, run `lisa helplines --country CC` or call your local emergency number.

## Commands

| Command | What it does |
| --- | --- |
| `lisa breathe` or `lisa breathe calm` | Slow breathing: in for 5 counts through the nose, out for 5 through the mouth, 30 breaths (about 5 minutes). |
| `lisa breathe box` | Box breathing: in 4, hold 4, out 4, hold 4, for 4 rounds. |
| `lisa breathe 4-7-8` | In 4 through the nose, hold 7, out 8 through the lips, for 4 rounds. |
| `lisa breathe grounding` | The 5-4-3-2-1 grounding exercise: five prompts, one per sense. You press Enter at your own pace; no timer. |

Options: `--rounds N` (1 to 20, for the timed exercises), `--no-animation`, `--country CC`.

## Accessibility

Output is plain text: no colour, no cursor movement, nothing that flashes. By default each
step shows a live countdown on one line, for example `Breathe in through your nose (4): 4 3 2 1`.
With `--no-animation` each step is one line (`Hold gently for 7 seconds.`) and Lisa then waits,
which reads better with a screen reader or in a log. Press Ctrl-C at any time to stop; Lisa
says so and exits normally.

If you feel dizzy or uncomfortable, stop and breathe normally. If you have a heart or lung
condition, ask a clinician before trying breath-holding exercises such as 4-7-8 (the Cleveland
Clinic page notes lightheadedness at first and suggests slowing down).

## After a check-in

After a check-in with a moderate or higher band (or low wellbeing on the WHO-5, or a PHQ-2 at
or above the cut-point), Lisa prints one line pointing to `lisa breathe`. It is not shown when
the self-harm question was above zero: then the helplines and your safety plan are the whole
message.

## Sources (checked 2026-12-05)

- NHS, [Breathing exercises for stress](https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/breathing-exercises-for-stress/):
  breathe in gently through the nose, down into the belly, counting 1 to 5; out through the
  mouth, counting 1 to 5 if that helps; continue for at least 5 minutes. (`calm`)
- Cleveland Clinic, [Box breathing](https://health.clevelandclinic.org/box-breathing-benefits):
  breathe out fully, then in for 4 through the nose, hold 4, out 4, hold 4; repeat 3 to 4
  rounds; stay at a comfortable level without straining. (`box`)
- Cleveland Clinic, [4-7-8 breathing](https://health.clevelandclinic.org/4-7-8-breathing):
  tongue tip behind the upper front teeth; exhale fully; in 4 through the nose, hold 7, out 8;
  four cycles in total. The technique was developed by Andrew Weil. The article quotes an
  expert saying there is some evidence of benefit but no large randomized trials. (`4-7-8`)
- Cleveland Clinic, [5-4-3-2-1 grounding](https://health.clevelandclinic.org/54321-grounding-technique):
  five things you see, four you feel, three you hear, two you smell, one you taste; the numbers
  are a frame for attention, not a strict rule. It is not a standalone treatment. (`grounding`)

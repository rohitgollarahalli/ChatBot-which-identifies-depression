# Breathing and grounding exercises

`lisa breathe` runs a short guided exercise in the terminal. These are common relaxation
techniques that may help you feel calmer. They are not a treatment, and Lisa does not claim
they treat anxiety, depression or anything else. Lisa is a screening aid, not a diagnosis.

Nothing is saved and nothing leaves your computer: the command makes no network calls.
If you are in crisis, run `lisa helplines --country CC` or call your local emergency number.

## Commands

| Command | What it does |
| --- | --- |
| `lisa breathe` or `lisa breathe calm` | Slow breathing: in for 5 counts through the nose, out for 5 through the mouth, 30 breaths (10 seconds each, 5 minutes). |
| `lisa breathe box` | Box breathing: in 4, hold 4, out 4, hold 4, for 4 rounds. |
| `lisa breathe 4-7-8` | In 4 through the nose, hold 7, out 8 through the lips, for 4 rounds. |
| `lisa breathe grounding` | The 5-4-3-2-1 grounding exercise: five prompts, one per sense. You press Enter at your own pace; no timer. |

Options: `--rounds N`, `--no-animation`, `--country CC`. `--rounds` is 1 to 60 for `calm` (default 30) and 1 to 4 for `box` and `4-7-8` (default 4): the sources describe 3 to 4 rounds, and these include breath-holds. It is an error with `grounding`.

## Accessibility

Output is plain text: no colour, no cursor movement, nothing that flashes. By default each
step shows a live countdown on one line, for example `Breathe in through your nose (4): 4 3 2 1`.
With `--no-animation` each step is one line (`Hold gently for 7 seconds.`) and Lisa then waits,
which reads better with a screen reader or in a log. Press Ctrl-C at any time to stop; Lisa
says so and exits normally.

If you feel dizzy, lightheaded or unwell, stop and breathe normally. If you have a heart or
lung condition, check with a doctor before trying breath-holding exercises such as box
breathing or 4-7-8. The 4-7-8 article says you may feel a little lightheaded at first and to
go at a pace that suits you.

## After a check-in

After a finished check-in whose last completed measure is in a moderate or higher band (for
the WHO-5, low or very low wellbeing; for the PHQ-2, at or above the cut-point), Lisa prints
one line pointing to `lisa breathe`. Because it uses the last completed measure, a low WHO-5
followed by a PHQ-9 taken from the offer that scores minimal gives no offer.

It is never shown if you quit the check-in, and never if any answer to the self-harm question
was above zero at any point, even in a measure you did not finish: then the helplines and your
safety plan are the whole message.

## Sources (checked 2026-12-05)

- NHS, [Breathing exercises for stress](https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/breathing-exercises-for-stress/):
  breathe in gently through the nose, down into the belly, counting 1 to 5; out through the
  mouth, counting 1 to 5 if that helps; continue for at least 5 minutes. (`calm`)
- Cleveland Clinic, [Box breathing](https://health.clevelandclinic.org/box-breathing-benefits):
  breathe out fully, then in for 4 through the nose, hold 4, out 4, hold 4; repeat 3 to 4
  rounds; stay at a comfortable level without straining. (`box`)
- Cleveland Clinic, [4-7-8 breathing](https://health.clevelandclinic.org/4-7-8-breathing):
  tongue tip behind the upper front teeth; exhale fully; in 4 through the nose, hold 7, out 8;
  four cycles in total. The article credits the technique to Andrew Weil and says you may feel
  lightheaded at first. (`4-7-8`)
- Cleveland Clinic, [5-4-3-2-1 grounding](https://health.clevelandclinic.org/54321-grounding-technique):
  five things you see, four you feel, three you hear, two you smell, one you taste; the numbers
  are a frame for attention, not a strict rule. The article says it is not a standalone
  treatment and to talk to a professional if anxiety is hard to manage. (`grounding`)

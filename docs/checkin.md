# Check-in (`lisa checkin`)

`lisa checkin` asks the nine questions of the PHQ-9, a published depression
questionnaire, then shows your score, what that band means, what to do next, and a
few self-care points with their sources (NHS and NIMH pages). `--measure gad7` asks the
seven GAD-7 anxiety questions; `--measure phq2` asks the first two PHQ-9 questions and
offers the full PHQ-9 if you score 3 or more. `--country CC` (US, CA, GB, IE, AU or IN)
adds helplines for your country.

```bash
lisa checkin --measure gad7 --country GB
```

- **It is a screening score, not a diagnosis.** Only a doctor or mental-health
  professional can tell you what is going on. The result suggests what to do next, such
  as talking to your doctor from the "moderate" band up.
- **Question 9 asks about thoughts of being better off dead or of hurting yourself.**
  Any answer other than "Not at all" shows crisis resources right away and again with
  your results, whatever the total, and the results then ask you to talk to someone
  today instead of giving the usual band advice. If you leave after such an answer, a
  short helpline reminder is shown before the exit.
- **Nothing is saved unless you ask.** Type `q`, press Ctrl-C or Ctrl-D while answering questions to
  leave; there is no score and no file. After a PHQ-2 at 3 or more, `q` at the "Take the
  PHQ-9 now?" prompt means no; leaving during the PHQ-9 itself keeps the PHQ-2 result
  already shown on screen and says the PHQ-9 was not completed. With `--save`, you are
  asked at the end whether to keep the result in an encrypted history (see [History](history.md)).
- The self-care tips come from NHS and NIMH pages on depression; for the GAD-7 they are
  labelled as general wellbeing tips, many of which apply to anxiety too.
- `--country` accepts `UK` as `GB`; an empty value is ignored, and an unsupported code
  prints a note on stderr and falls back to the generic message.
- The questionnaires are public-domain instruments, shown with their original wording
  and credit: developed by Drs. Robert L. Spitzer, Janet B.W. Williams, Kurt Kroenke and
  colleagues, with an educational grant from Pfizer Inc. No permission required to
  reproduce, translate, display or distribute. Sources: Kroenke, Spitzer & Williams 2001
  (PHQ-9, [PMC1495268](https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/)); Spitzer,
  Kroenke, Williams & Loewe 2006 (GAD-7, Arch Intern Med 166:1092-1097,
  [JAMA](https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/410326));
  Kroenke et al. 2003 (PHQ-2, [PubMed](https://pubmed.ncbi.nlm.nih.gov/14583691/)).
- Helplines were checked on 2026-12-05 and can change. The India number could only be
  confirmed through government press material, not the official site.

Saved results are described in [History](history.md).

Just need a helpline? `lisa helplines --country CC` prints them at once, without the questions.

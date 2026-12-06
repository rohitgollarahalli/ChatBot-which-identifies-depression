# Check-in (`lisa checkin`)

`lisa checkin` asks the nine questions of the PHQ-9, a published depression
questionnaire, then shows your score, what that band means, what to do next, and a
few self-care points with their sources (NHS and NIMH pages). `--measure gad7` asks the
seven GAD-7 anxiety questions; `--measure phq2` asks the first two PHQ-9 questions and
offers the full PHQ-9 if you score 3 or more. `--measure who5` asks the five WHO-5
Well-Being Index questions (see below). `--country CC` (US, CA, GB, IE, AU, IN, NZ, DE, FR or NL)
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
- **Typed words instead of a number?** If what you type at a question looks like crisis
  language (for example "I want to kill myself"), the same crisis message as in the chat is
  shown, with the helplines for your `--country`, and the question is asked again so you can
  carry on or type `q`. Leaving after that also shows the short helpline reminder. Other
  text just gets the usual "please type one of" line. The web app only offers choices, so
  there is nothing to type there.
- **Typed a wrong answer? Type `b` to go back one question** and answer it again (it also
  works from the "how difficult" question back to question 9, in every measure). At the
  first question `b` just says there is nothing to go back to. The final score uses your
  final answers. Going back never takes a crisis message back: if you answered the
  thoughts-of-self-harm question above zero, the helplines were shown then and stay shown.
  If you then change that answer to "Not at all", the result is scored from the new answer,
  and a short helpline reminder is still shown with it. If you leave later, the reminder is
  shown before the exit as usual. If you answer that question above zero again after going
  back, the crisis message is shown again. With `--save` only the final answers are kept,
  so a corrected item 9 is saved as corrected. The web app follows the same rules with a
  "Change my answers" button on the result (see [web app](web-app.md)). `b` goes back within
  one questionnaire only: it does nothing at a y/n
  question such as "Take the PHQ-9 now?", and at the first question of that follow-up PHQ-9
  it cannot return to the earlier result.
- **Nothing is saved unless you ask.** Type `q`, press Ctrl-C or Ctrl-D while answering questions to
  leave; there is no score and no file. After a PHQ-2 at 3 or more, `q` at the "Take the
  PHQ-9 now?" prompt means no; leaving during the PHQ-9 itself keeps the PHQ-2 result
  already shown on screen and says the PHQ-9 was not completed. With `--save`, you are
  asked at the end whether to keep the result in an encrypted history (see [History](history.md)).
- The self-care tips come from NHS and NIMH pages on depression; for the GAD-7 they are
  labelled as general wellbeing tips, many of which apply to anxiety too.
- Set `LISA_COUNTRY` to avoid typing `--country`; see [Country default](#country-default-lisa_country).
- `--country` accepts `UK` as `GB`; an empty value is ignored, and an unsupported code
  prints a note on stderr and falls back to the generic message.
- The PHQ-9, GAD-7 and PHQ-2 are public-domain instruments, shown with their original wording
  and credit: developed by Drs. Robert L. Spitzer, Janet B.W. Williams, Kurt Kroenke and
  colleagues, with an educational grant from Pfizer Inc. No permission required to
  reproduce, translate, display or distribute. Sources: Kroenke, Spitzer & Williams 2001
  (PHQ-9, [PMC1495268](https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/)); Spitzer,
  Kroenke, Williams & Loewe 2006 (GAD-7, Arch Intern Med 166:1092-1097,
  [JAMA](https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/410326));
  Kroenke et al. 2003 (PHQ-2, [PubMed](https://pubmed.ncbi.nlm.nih.gov/14583691/)).
- **WHO-5 Well-Being Index** (`--measure who5`). Five positively worded statements about
  the last two weeks ("I have felt cheerful and in good spirits", and so on), each
  answered from 0 ("At no time") to 5 ("All of the time"). The raw score (0 to 25) is
  multiplied by 4 for a percentage (0 to 100). At 50 or below (raw 12 or below) Lisa says
  your wellbeing looks low and offers the PHQ-9 depression questions; 28 or below (raw 7 or
  below) is shown as "very low". These are the cut-offs in Topp, Ostergaard, Sondergaard &
  Bech 2015 (Psychother Psychosom 84:167-176,
  [Karger](https://karger.com/pps/article/84/3/167/282903/)). It is a wellbeing screen, not
  a diagnosis of depression. It has no self-harm question (helplines are still listed
  with the result; the PHQ-9 offer asks about it). Wording and scoring follow the WHO Regional
  Office for Europe form (1998), as reproduced
  [here](https://m3ewb-research.media.uconn.edu/wp-content/uploads/sites/3234/2024/01/who5WellbeingIndex.pdf),
  and WHO's own 2024 document (WHO/UCN/MSD/MHE/2024.1, which also gives "below 50, or a raw
  score below 13" as the cut-off for further assessment). Item 1 reads "cheerful and in good
  spirits" as in the 2015 review; the 1998 form prints "cheerful in good spirits". Lisa uses
  only the total-score cut-offs; it does not apply the separate rule, sometimes cited for
  the WHO-5, of looking further when a single item is answered 0 or 1.
- **WHO-5 licence.** The WHO-5 document is (c) World Health Organization 2024 and is
  available under the Creative Commons Attribution-NonCommercial-ShareAlike 3.0 IGO licence
  (CC BY-NC-SA 3.0 IGO, <https://creativecommons.org/licenses/by-nc-sa/3.0/igo>), checked
  in the
  [WHO PDF](https://cdn.who.int/media/docs/default-source/mental-health/who-5_english-original4da539d6ed4b49389e3afe47cda2326a.pdf)
  on 2026-12-05. That means non-commercial use only, with credit, no suggestion that WHO
  endorses Lisa, no WHO logo, and adaptations shared under the same or an equivalent
  licence. Anyone using Lisa commercially (for example in a paid service) should check
  those terms first. The PHQ-9, GAD-7 and PHQ-2 have a different, more open notice (above).
- **Saving after a WHO-5.** If the WHO-5 offers the PHQ-9 and you take it, both results
  are kept: at the end Lisa asks once ("Save these 2 results ...") and saves both. If you
  leave during the PHQ-9, the WHO-5 can still be saved. This differs from the PHQ-2, whose
  result is replaced by the PHQ-9 when you take it (and nothing is offered if you leave
  during that PHQ-9). The web app keeps the WHO-5 result while you answer the PHQ-9 and can save it
  from that page or with the PHQ-9's result. If you save the WHO-5 early, it is not saved
  again with the PHQ-9, and it is dropped if you switch to a different questionnaire.
- Helplines were checked on 2026-12-05 (NZ, DE, FR and NL on 2026-12-06) and can change. The India number could only be
  confirmed through government press material, not the official site.

Saved results are described in [History](history.md).

Just need a helpline? `lisa helplines --country CC` prints them at once, without the questions.

## Country default (`LISA_COUNTRY`)

Every command that takes `--country` (`chat`, `checkin`, `breathe`, `report`,
`history show`, `safety-plan`, `helplines`, `web`) reads a default from the environment
variable `LISA_COUNTRY`:

```bash
export LISA_COUNTRY=GB     # bash or zsh; put it in your profile to keep it
LISA_COUNTRY=AU lisa chat  # one run only
```

- `--country CC` always wins over `LISA_COUNTRY`.
- Same rules as the flag: the code is case-insensitive, `UK` means `GB`, and an empty or
  blank value is ignored.
- A code with no verified helplines prints one line on stderr that names `LISA_COUNTRY`, and is
  then treated like an unsupported `--country`: you get the generic message with
  https://findahelpline.com and the advice to call your local emergency number, so help is
  never hidden. (`lisa helplines` also shows 988 and the list of supported codes.)
- A blank `--country ""` counts as not given, so `LISA_COUNTRY` applies.
- Nothing is read from a file, the network or your locale, and nothing is stored.

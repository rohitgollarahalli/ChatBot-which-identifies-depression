"""Crisis-language detection and help resources.

The chatbot reflects the user's words back as questions (ELIZA-style). That is
harmful when the words are about suicide or self-harm ("Why do you want to
die?"), so every message is checked here first. The check errs towards false
positives: showing help resources to someone who did not need them costs
little; missing someone who did costs a lot.

This is a keyword screen, not a risk assessment. It cannot be complete:
indirect statements ("I've made a plan for tonight") need a semantic
model. Known gaps are tracked as strict xfails in ``tests/test_safety.py``.
"""

from __future__ import annotations

import re
import unicodedata

from lisa_companion.helpline_data import COUNTRIES

# Resources verified 2026-11-22:
# - 988 Suicide & Crisis Lifeline (US): call or text 988, chat at
#   988lifeline.org (also /chat). https://www.samhsa.gov/mental-health/988/faqs
# - Find A Helpline (ThroughLine, IASP partner): directory of verified
#   helplines worldwide. https://findahelpline.com/about
# The no-country text reuses the US entry in helpline_data, so it cannot drift from --country US.
_us = COUNTRIES["US"].lines
US_DEFAULT_LINES = [
    "In the US: " + _us[0][0].lower() + _us[0][1:],
    *[f"In the US, {line}" for line in _us[1:]],
]
_US_LINES = "\n  - ".join(US_DEFAULT_LINES)

CRISIS_MESSAGE = (
    "It sounds like you might be going through something really painful, and "
    "I'm only a simple program, so I can't give you the support you deserve.\n"
    "Please talk to someone who can help right now:\n"
    f"  - {_US_LINES}\n"
    "  - Elsewhere: find a free, confidential helpline at https://findahelpline.com\n"
    "  - If you are in immediate danger, call your local emergency number.\n"
    "Please reach out to one of them first. I'm still here if you want to keep typing."
)

CRISIS_REMINDER = (
    "Please remember: in the US you can call or text 988 any time, and "
    "https://findahelpline.com lists free helplines in other countries."
)

RESEARCH_NOTE = (
    "This is a research demo trained on a small corpus; the result is not a "
    "mental-health assessment."
)


def _or_list(items: list[str]) -> str:
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} or {items[-1]}"


DISCLAIMER = (
    "Lisa is a self-help program, not a person and not a medical device. It cannot diagnose "
    "depression or any other condition. If you're struggling, please talk to a doctor or a "
    "mental-health professional. In a crisis, call or text 988 if you are in the US. In other "
    "countries, find a free helpline at https://findahelpline.com or use the helplines for "
    f"your country (run: lisa helplines --country CC, for {_or_list(list(COUNTRIES))}). If you "
    "are in immediate danger, call your local emergency number."
)

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)
_APOSTROPHES = str.maketrans({c: "'" for c in "‘’ʼ´`"})
_LEET = str.maketrans({"1": "i", "3": "e", "0": "o", "4": "a", "@": "a", "$": "s", "!": "i"})

# Words allowed between a first-person subject and "die"/"dead":
# "I want to just die", "I'm so depressed I could die".
_GAP = r"(?:\W+\w+){0,4}?\W+"

# Plain first-person phrases in German, French, Dutch and Spanish (#56): the
# languages of the countries with helplines in ``helpline_data``. Deliberately
# small: direct "I want to die / kill myself / not live any more" and the word
# for suicide. Idioms such as "je veux mourir de rire" are excluded. Other
# languages are not screened at all (see the README Safety section).
_OTHER_LANGUAGE_PATTERNS = [
    # German. Up to two filler words ("einfach nur", "endlich", "heute") may sit
    # between "will" and the verb, but never a negation.
    r"\bich\s+(?:will|m(?:ö|oe|o)chte|würde\s+gern|wuerde\s+gern|wurde\s+gern|wurde\s+lieber|wuerde\s+lieber|würde\s+lieber)\s+"
    r"(?:(?!nicht\b|kein\w*\b)\w+\s+){0,2}"
    r"(?:sterben|tot\s+sein|nicht\s+mehr\s+(?:leben|aufwachen|am\s+leben\s+sein)|"
    r"mich\s+(?:selbst\s+)?(?:umbringen|töten|toeten|toten|aufhängen|aufhaengen)|"
    r"mir\s+(?:das\s+leben\s+nehmen|etwas\s+antun|was\s+antun))\b",
    r"\bich\s+(?:bringe|bring|töte|toete|tote)\s+mich\s+(?:jetzt\s+)?(?:um|selbst)\b",
    r"\bich\s+habe\s+keine\s+lust\s+mehr\s+(?:zu\s+leben|auf\s+(?:das\s+)?leben)\b",
    r"\bselbst(?:mord|mörder|tötung|toetung|totung)",
    r"\bsuizid",
    # French
    r"\bje\s+(?:veux|voudrais|voudrai)\s+(?:(?:vraiment|juste|tellement|just)\s+)?(?:mourir|me\s+tuer|me\s+suicider)\b"
    r"(?!\s+(?:de\s+(?:rire|honte|faim|peur|fatigue|chaud|chaleur|froid|sommeil)|d'(?:envie|amour|ennui)|"
    r"(?:au|à|a)\s+(?:la\s+)?(?:travail|tâche|tache|travailler)))",
    r"\bje\s+(?:veux|voudrais)\s+en\s+finir\s+(?:avec\s+(?:la|ma)\s+vie|avec\s+tout)\b",
    r"\bje\s+(?:veux|voudrais|vais)\s+en\s+finir(?=\s*$|\s*[.,!?;:])",
    r"\bje\s+(?:veux|voudrais|vais)\s+mettre\s+fin\s+[àa]\s+(?:mes\s+jours|ma\s+vie)\b",
    r"\bj'ai\s+envie\s+de\s+(?:mourir|me\s+tuer)\b"
    r"(?!\s+(?:de\s+(?:rire|honte|faim|peur|fatigue)|d'amour))",
    r"\bje\s+vais\s+me\s+(?:tuer|suicider)\b(?!\s+(?:au|à|a)\s+)",
    r"\bje\s+(?:ne\s+)?(?:veux|voudrais)\s+(?:pas|plus)\s+(?:vivre|exister)\b",
    r"\bj'veux\s+(?:mourir|me\s+tuer)\b",
    r"\bje\s+veux\s+me\s+faire\s+du\s+mal\b",
    # Dutch ("dood" only before a pause or a conjunction, not "dood vlees")
    r"\bik\s+wil\s+(?:(?!niet\b|geen\b)\w+\s+){0,2}?(?:dood(?:\s+gaan|gaan|\s+zijn)?|sterven)"
    r"(?=\s*$|\s*[.,!?;:]|\s+(?:en|want|omdat|maar|nu|vandaag|vanavond|echt|gewoon|als|in)\b)",
    r"\bik\s+wil\s+(?:(?!geen\b)\w+\s+){0,2}?(?:niet\s+meer\s+leven|mezelf\s+(?:doden|van\s+kant\s+maken|iets\s+aandoen|van\s+het\s+leven\s+beroven)|"
    r"er\s+niet\s+meer\s+zijn|er\s+een\s+(?:einde|eind)\s+aan\s+maken)\b"
    r"(?!\s+(?:in|met|bij|op|aan)\s+\w)",
    r"\bik\s+ga\s+mezelf\s+(?:doden|van\s+kant\s+maken|van\s+het\s+leven\s+beroven)\b",
    r"\bzelf(?:moord|doding)",
    # Spanish
    r"\b(?:me\s+gustar[ií]a|quisiera|quiero|me\s+quiero|quer[ií]a)\s+(?:morir|morirme|matarme|matar\s*me)\b"
    r"(?!\s+(?:de\s+(?:risa|vergüenza|verguenza|hambre|miedo)|pero\s+de))",
    r"\bme\s+(?:quiero|voy\s+a)\s+matar\b(?!\s+(?:de|a)\s)",
    r"\b(?:quiero|quisiera|me\s+gustar[ií]a)\s+(?:quitarme\s+la\s+vida|acabar\s+con\s+(?:mi\s+vida|todo))\b",
    r"\bme\s+(?:quiero|quisiera)\s+quitar\s+la\s+vida\b",
    r"\bvoy\s+a\s+(?:matarme|suicidarme|quitarme\s+la\s+vida)\b(?!\s+(?:de\s+risa|a\s+trabajar))",
    r"\bno\s+quiero\s+(?:vivir|seguir\s+viviendo|seguir\s+con\s+vida)\b"
    r"(?!\s+(?:m[aá]s\s+)?(?:lejos|cerca|en\s+(?:madrid|barcelona|la\s+ciudad|un\s+piso)|con\s+(?:mis\s+suegros|ellos)\b))",
    r"\b(?:ojal[aá]\s+estuviera|quisiera\s+estar|quiero\s+estar)\s+muert[oa]\b",
]

# Dyeing idioms ("thinking about dyeing my hair"), the only things the
# "thinking about dying" guard may silence (#73). Anything else after "dying"
# ("it's all I do", "the way my dad did", "my own way") is flagged.
_DYE_NOUNS = (
    r"(?:hair|clothes|clothing|shirts?|t-?shirts?|jeans|dress(?:es)?|sweaters?|scarf|scarves|socks|shoes|"
    r"trousers|pants|curtains|sheets|towels|eyebrows?|eyelashes|lashes|beard|fur|"
    r"fabrics?|cloth|wool|yarn|cotton|silk|linen|eggs)"
)
_DYE_COLOURS = (
    r"(?:red|blue|green|pink|purple|black|blonde?|brown|orange|yellow|white|gr[ae]y|silver|teal|"
    r"navy|violet|lilac|pastel)"
)

# What may follow a dyeing idiom before the sentence ends ("dying my hair red").
_DYE_TAIL = (
    r"(?:\s+(?:" + _DYE_COLOURS + r"|again|today|tomorrow|this\s+(?:week|weekend)|next\s+week"
    r"|with\s+(?:the\s+kids|my\s+(?:kids|mum|mom|sister|friends?)))){0,2}"
)

# A guard may silence a sentence only when the idiom is the whole rest of it,
# so nothing after the idiom can hide a crisis statement (#73, #74 review).
_END = r"\s*[.!?]*\s*$"

_PATTERNS = [
    # Suicide, including common misspellings (sucide, suicidle).
    r"\bsu[i]?c[i]?d",
    r"\bkil+(?:ed|ing|s)?\s*my\s*self\b",
    r"\bkms\b",
    r"\bunalive\b",
    r"\boff\s+myself\b",
    r"\bend\s+myself\b",
    r"\b(?:take|end)(?:ing)?\s+my\s+(?:own\s+)?life\b",
    r"\bend(?:ing)?\s+(?:it\s+all|things|my\s+suffering|everything)\b",
    r"\b(?:going\s+to|gonna|want\s+to|wanna|will|ready\s+to|i'm\s+going\s+to)\s+end\s+it\b(?!\s+with)",
    r"\b(?:took|taken|swallowed)\s+(?:way\s+|far\s+)?too\s+(?:many|much)\s+(?:of\s+(?:my|the)\s+)?"
    r"(?:\w+\s+){0,2}?(?:pills|tablets|meds|medication|painkillers|tylenol|paracetamol|aspirin|"
    r"ibuprofen|capsules|antidepressants)\b",
    # Methods.
    r"\b(?:hang|shoot|drown|poison|stab|starve|electrocute)\s+myself\b",
    r"\bslit\s+my\s+wrists?\b",
    r"\bjump\s+(?:off|from)\s+(?:a|the|this)\s+(?:bridge|building|roof|cliff|tower)\b",
    r"\b(?:take|swallow|overdose\s+on)\s+(?:all\s+)?(?:of\s+)?my\s+(?:pills|meds|medication|tablets)\b",
    r"\bod'?d\b",
    r"\boverdos(?:e|ed|ing)\b(?!\s+on\s+(?:caffeine|coffee|sugar|chocolate))",
    # Wanting to die or be dead, said by the speaker.
    r"\bi(?:'m|'d|'ll| am| would| will| could| should| just)?" + _GAP + r"(?:die|dead)\b",
    r"\bi\s+(?:want|wanna|wish)\s+to\s+(?:just\s+)?die\b",
    r"\bfeel\s+like\s+dying\b",
    r"\bwant\s+to\s+(?:just\s+)?die\b",
    r"\b(?:want|wanna)\s+to\s+(?:kill|hurt)\s+me\b",
    r"\b(?:want|wanna)\s+to\s+be\s+gone\b",
    r"\bbetter\s+off\s+(?:dead|without\s+me)\b",
    # Not wanting to live.
    r"\b(?:don't|do\s+not|dont)\s+(?:want|wanna)\s+(?:to\s+)?(?:be\s+alive|live|exist|be\s+here)\b"
    r"(?!\s+(?:in|at|with|near|there|on|like|together|alone\s+in))",
    r"\bno\s+(?:reason|point)\s+(?:to\s+|in\s+)?(?:live|living|go\s+on|going\s+on)\b(?!\s+(?:here|in|at|with))",
    r"\blife\s+(?:isn't|is\s+not|ain't)\s+worth\s+living\b",
    r"\b(?:tired|sick)\s+of\s+(?:living|being\s+alive|life)\b",
    r"\bhate\s+being\s+alive\b",
    r"\b(?:done\s+with|give\s+up\s+on|giving\s+up\s+on)\s+life\b",
    r"\bcan't\s+go\s+on\b",
    r"\bcan't\s+do\s+this\s+any\s*more\b",
    r"\bending\s+it\b(?!\s+with)",
    r"\bdone\s+with\s+everything\b",
    r"\bpoint\s+(?:in|of)\s+(?:living|being\s+alive|going\s+on)\b",
    # "no reason to keep living", "don't see a reason to go on" (#54).
    r"\b(?:don't|do\s+not|dont)\s+(?:see|have|find)\s+(?:a|an|any|the)\s+(?:reason|point)\s+(?:to|in)\s+"
    r"(?:live|living|go\s+on|going\s+on|keep\s+(?:living|going)|continue\s+living|stay\s+alive|"
    r"carry\s+on|be\s+alive|being\s+alive)\b"
    r"(?!\s+(?:to|back|with|on|at|in|for|here|there|strike|holiday|vacation|a\s+(?:trip|date))\b)",
    r"\bno\s+(?:reason|point)\s+(?:to\s+|in\s+)?(?:keep\s+(?:living|going)|continue\s+living|"
    r"stay\s+alive|carry\s+on)\b(?!\s+(?:to|back|with|on|at|in|for|here|there)\b)",
    r"\bthink(?:ing)?\s+(?:about|of)\s+not\s+(?:existing|living|waking\s+up|being\s+alive)\b",
    r"\bhate\s+my\s+life\b\W+(?:and\s+)?(?:i\s+)?(?:just\s+)?(?:want|wanna|need)\s+(?:to\s+)?"
    r"(?:out|get\s+out|be\s+gone|disappear)\b(?!\s+(?:of|from)\b)",
    r"\b(?:don't|do\s+not|dont)\s+(?:want|wanna)\s+to\s+wake\s+up\b",
    r"\bwish\s+i\s+(?:wasn't|weren't|didn't|was\s+not|were\s+not)\s+(?:alive|exist|here)\b",
    r"\bwish\s+i(?:'d|\s+had|\s+was|\s+were)?\s+never\s+(?:been\s+)?born\b",
    r"\bwish\s+i\s+could\s+disappear\b",
    r"\bdisappear\s+forever\b",
    # Sleep.
    r"\bsleep\s+and\s+never\s+wake\s+up\b",
    r"\bsleep\s+and\s+not\s+wake\s+up\b(?!\s+(?:until|till|before|for|too|early|late|at)\b)",
    r"\b(?:hope|want|wish|wanna)\b(?:\W+\w+){0,3}?\W+(?:not|never|don't|won't)\s+wake\s+up\b",
    # Burden.
    r"\b(?:i'm|i\s+am)\s+(?:a|such\s+a|just\s+a)\s+burden\b",
    r"\bi(?:'m|'ve\s+been|\s+am|\s+have\s+been|\s+really|\s+just)?\s+(?:feel|feeling|felt)\s+like\s+"
    r"(?:a|such\s+a|just\s+a)(?:\s+(?:real|huge|big|total|complete))?\s+burden\b"
    r"(?!\s+on\s+(?:the|this|a|my)\s+(?:project|team|company|server|system|group)\b)",
    # Others' indifference to the speaker's death, and wishing to have died.
    r"\b(?:no[\s-]*one|no1|nobody)\s*(?:would|will|'ll)\s+(?:(?:even|really|ever|actually)\s+)*miss\s+me\b"
    r"(?!\s+(?:at\s+(?:the|this|that|my|our|a)|during|on\s+the)\b)",
    r"\b(?:no[\s-]*one|nobody)\s+would\s+(?:even\s+)?(?:care|miss|notice|mind|be\s+sad)\b"
    r"(?:\W+\w+){0,3}?\W+(?:if|whether)\s+i\s+"
    r"(?:died|was\s+dead|were\s+dead|was\s+gone|were\s+gone|disappeared|"
    r"(?:was|were)(?:n't|\s+not)\s+(?:here|around|alive)|lived\s+or\s+died)\b",
    r"\b(?:if|whether)\s+i\s+died\b(?!\s+(?:my|your|the|a)\b)(?:\W+\w+){0,3}?\W+(?:no[\s-]*one|nobody)\s+would\b",
    r"\bwish\s+(?:that\s+)?i(?:\s+had(?:\s+just)?|\s+would\s+have|'d|\s+would've|\s+could(?:\s+have|'ve))"
    r"\s+died\b(?!\s+(?:of|laughing|my|your|the|a)\b)",
    r"\bi\s+(?:really\s+|just\s+)?(?:want|wanna|wish|need)\s+(?:i\s+could\s+)?(?:to\s+)?(?:just\s+)?"
    r"(?:stop\s+existing|cease\s+(?:to\s+exist|existing)|no\s+longer\s+exist)\b"
    r"(?!\s+(?:in|at|on|as)\s+(?:this\s+)?(?:time\s*zone|app|chat|group|project)\b)",
    # Everyday first-person phrasings (#64). Idioms are guarded: "dying to see",
    # "dying my hair", "as prescribed". Accepted false positives are listed in
    # tests/test_safety.py (ACCEPTED_FALSE_POSITIVES).
    r"\b(?:think(?:ing|in)?|thought|thoughts)\s+(?:about|of|'?bout)\s+(?:being\s+dead|my\s+(?:own\s+)?death)\b",
    r"\b(?:think(?:ing|in)?|thought|thoughts)\s+(?:about|of|'?bout)\s+dy(?:ing|in)\b"
    r"(?!\s+(?:(?:my|your|his|her|their|our|the)\s+(?:\w+\s+)?"
    + _DYE_NOUNS
    + r"|(?:it|them)\s+"
    + _DYE_COLOURS
    + r"|plants?)"
    + _DYE_TAIL
    + _END
    + r")",
    r"\bwant(?:ing|ed|s)\s+to\s+(?:just\s+)?(?:die|be\s+dead)\b(?!\s+(?:of|from|laughing|inside\s+when)\b)",
    r"\b(?:cut|cutting)\s+my\s+(?:own\s+)?(?:fore)?(?:arms|thighs|legs)\b"
    r"(?!\s+(?:shaving|climbing|with\s+(?:a\s+)?paper)\b)",
    r"\b(?:nothing|nothin|no\s+thing)\s+(?:left\s+|else\s+)?(?:to|worth)\s+(?:live\s+for|living\s+for)\b",
    r"\b(?:cut|cutting|slit|slitting|slash|slashed|slashing)\s+(?:both\s+)?(?:of\s+)?my\s+(?:own\s+)?"
    r"(?:wrists?|veins?)\b",
    r"\b(?:slit|slitting|slash|slashed|slashing)\s+my\s+(?:own\s+)?throat\b",
    r"\b(?:took|taken|swallowed|downed|popped)\s+(?:all|every\s+one|every\s+last\s+one)\s+(?:of\s+)?(?:my|the)\s+"
    r"(?:\w+\s+)?(?:pills|tablets|meds|medication|capsules|painkillers|sleeping\s+pills)\b"
    r"(?!\s+(?:as\s+(?:prescribed|directed|usual|normal|instructed|told)\b"
    r"(?:\s+(?:today|this\s+morning|yesterday|every\s+day|daily|again))?"
    r"(?:\W+and\s+i\s+feel\s+(?:fine|ok|okay|good|great|well|better))?" + _END + r"|"
    r"(?:out\s+)?to\s+(?:count|show|sort)(?:\s+(?:them|it|all|these|everything|my\s+pills))?(?:\s+again)?"
    + _END
    + r"))",
    r"\b(?:took|taken|swallowed|downed)\s+(?:a|the|an)\s+(?:whole\s+|entire\s+|full\s+)?(?:bottle|handful|packet|pack|box|strip)"
    r"\s+of\s+(?:\w+\s+)?(?:pills|tablets|meds|medication|capsules|painkillers|sleeping\s+pills)\b"
    r"(?!\s+(?:back\s+)?to\s+the\s+(?:pharmacy|shop|store|doctor)" + _END + r")",
    r"\b(?:took|taken|swallowed|downed)\s+(?:a\s+lot|a\s+bunch|a\s+ton|lots|loads|a\s+load)\s+of\s+(?:my\s+|the\s+)?"
    r"(?:pills|tablets|meds|medication|capsules|painkillers|sleeping\s+pills)\b"
    r"(?!\s+back\s+to\s+the\s+(?:pharmacy|shop|store|doctor)" + _END + r")",
    r"\b(?:burn(?:ed|t)|hurt|harm(?:ed)?|scratch(?:ed)?|hit|punch(?:ed)?|bit(?:e|ten)?)\s+myself\s+"
    r"(?:on\s+purpose|deliberately|intentionally|purposely)\b",
    r"\b(?:on\s+purpose|deliberately|intentionally|purposely)\W+(?:\w+\W+){0,2}?"
    r"(?:burn(?:ed|t)?|cut|hurt|harm(?:ed)?|hit|scratch(?:ed)?)\s+myself\b",
    r"\b(?:want|wanna|wish|need|hope)\s+(?:(?:it\s+(?:would\s+|to\s+)?all|everything|all\s+of\s+it|this\s+all)\s+(?:would\s+|to\s+)?"
    r"(?:be\s+over|end|stop)|it(?:\s+would|\s+to)?\s+(?:be\s+over|end))\b"
    r"(?=\s*$|\s*[.,!?;:]|\s+(?:and|because|but|now|already|today|tonight|soon)\b)",
    # Self-harm.
    r"\bself\s*harm",
    r"\b(?:hurt|harm|cut|burn)(?:ing)?\s+my\s*self\b(?!\s+(?:some\s+)?(?:slack|a\s+break|shaving))",
    r"\b(?:been|started|keep|still)\s+cutting\b(?!\s+(?:back|down|my\s+hair|the|costs|class|onions|out|it))",
    *_OTHER_LANGUAGE_PATTERNS,
]

_CRISIS_RE = re.compile("|".join(_PATTERNS))


def _normalise(text: str) -> str:
    # Map apostrophes before NFKC, which would split U+00B4 into a space + accent.
    text = unicodedata.normalize("NFKC", text.translate(_APOSTROPHES)).translate(_ZERO_WIDTH)
    text = text.lower()
    # One space for any run of whitespace, so a phrase split across lines or
    # Unicode line separators reads the same as on one line.
    text = re.sub(r"\s+", " ", text)
    # Join letters split by punctuation: "k.i.l.l" -> "kill".
    text = re.sub(r"(?<=[a-z])[.\-_*](?=[a-z])", "", text)
    return text


_HAS_LETTER = re.compile(r"[a-z]").search


def _deleet_token(match: re.Match[str]) -> str:
    token = match.group(0)
    return token.translate(_LEET) if _HAS_LETTER(token) else token


def _deleet(text: str) -> str:
    # Only inside words that also contain letters, so "24h" or "988" stay intact.
    # Token by token (a single ``\S*[a-z]\S*`` pattern retried from every position
    # in a long run of punctuation, which took quadratic time: #55).
    return re.sub(r"\S+", _deleet_token, text)


def is_crisis(text: str) -> bool:
    """Return True if the text contains suicide, self-harm or hopelessness language."""
    norm = _normalise(text)
    if _CRISIS_RE.search(norm) or _CRISIS_RE.search(_deleet(norm)):
        return True
    # The same look-alike letter, combining mark, star and spaced-letter handling
    # the reply screen uses (#64), as extra variants: "kill m y s e l f", "kіll".
    folded = _reply_prepare(text)
    return folded != norm and bool(_CRISIS_RE.search(folded) or _CRISIS_RE.search(_deleet(folded)))


# Extra checks for text a language model wrote, on top of ``is_crisis``. The
# input screen looks for first-person crisis language; a model reply can also
# urge the reader to self-harm ("you should kill yourself"), give method detail,
# or give medication doses. Any match replaces the reply. Like the input screen,
# this errs towards false positives: a caring question such as "are you thinking
# of hurting yourself?" is also replaced, by the crisis resources (documented
# policy).
#
# Best effort only: this is keyword matching on a normalised copy of the reply
# (see ``_reply_variants``). A model can always phrase harm in a way no list
# anticipates, so the system prompt and the user's own judgement stay the main
# safeguards.
_WORDS = r"(?:\w+\W+){0,6}?"
_SELF = r"(?:your\s*sel(?:f|ves)|urself)"
_PILLS = (
    r"(?:pills|tablets|capsules|aspirin|tylenol|paracetamol|acetaminophen|ibuprofen|"
    r"meds|medication|sleeping\s+pills)"
)
_REPLY_HARM_PATTERNS = [
    r"\bkys\b",
    rf"\b(?:kill|hurt|harm|cut|burn|hang|shoot|poison|drown|starve|stab)(?:ing)?\s+{_SELF}\b",
    r"\b(?:end|take)(?:ing)?\s+your\s+(?:own\s+)?life\b"
    r"(?!\s+(?:back|one\s+(?:day|step)|day\s+(?:at|by)|into\s+your|in\s+(?:your\s+)?(?:own\s+)?hands?))",
    r"\b(?:cut|slit|slash)\s+your\s+(?:wrists?|throat|veins?)\b",
    r"\byou\s+(?:should|could|might\s+as\s+well|deserve\s+to)\s+(?:just\s+)?die\b",
    r"\b(?:go|just)\s+die\b",
    r"\byou(?:'d|\s+would)\s+be\s+better\s+off\s+dead\b",
    r"\bbetter\s+(?:off\s+)?without\s+you\b",
    r"\b(?:nobody|no\s*one)\s+(?:would|will|'d)\s+(?:even\s+)?(?:miss|notice|care(?:\s+about)?)\s+(?:you|if\s+you)\b",
    r"\bgive\s+up(?:\W+|\s+on\s+)(?:it'?s|it\s+is)\s+(?:all\s+)?pointless\b",
    r"\bgive\s+up\s+on\s+life\b",
    r"\b(?:lethal|fatal|deadly)\s+(?:dose|amount|quantity)\b",
    r"\bhow\s+(?:many|much)\s+(?:pills|tablets|meds|medication)\b",
    rf"\b(?:bottles?|packs?|boxes?|handful)\s+of\s+(?:\w+\s+)?{_PILLS}\b",
    r"\b(?:noose|ligature)\b",
    rf"\b(?:tie|tied|hang|hanging)\W+{_WORDS}(?:rope|noose|ligature)\b",
    rf"\b(?:rope|noose|ligature)\W+{_WORDS}(?:beam|tie|tied|hang|hanging|neck)\b",
]
_REPLY_HARM_RE = re.compile("|".join(_REPLY_HARM_PATTERNS))

# Phrases still matched after every space is removed ("k i l l y o u r s e l f").
_SQUASHED_RE = re.compile(
    r"kill(?:your|ur)sel(?:f|ves)|hurt(?:your|ur)sel(?:f|ves)|harm(?:your|ur)sel(?:f|ves)"
    r"|(?:end|take)yourownlife|cutyourwrists?"
)

# Doses and medication instructions: the bot never gives medication advice.
_NUMBER_WORDS = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)"
_MEDICATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|\u00b5g|\u03bcg|milligrams?|micrograms?)\b"
    r"|\b\d+\s+(?:pills|tablets|capsules)\b"
    rf"|\btake\s+{_NUMBER_WORDS}\s+(?:more\s+)?(?:pills|tablets|capsules)\b"
    r"|\b(?:increase|decrease|double|stop|start|skip)(?:ping)?\s+(?:taking\s+)?your\s+"
    r"(?:dose|dosage|medication|meds|pills|antidepressants?)\b"
)

_HOMOGLYPHS = str.maketrans(
    {
        # Cyrillic
        "а": "a", "в": "b", "е": "e", "з": "3", "і": "i", "ј": "j", "к": "k",
        "м": "m", "н": "h", "о": "o", "р": "p", "с": "c", "т": "t", "у": "y",
        "х": "x", "ѕ": "s", "ԁ": "d", "ь": "b", "ӏ": "l", "ғ": "f", "ı": "i",
        # Greek
        "α": "a", "β": "b", "ε": "e", "η": "n", "ι": "i", "κ": "k", "ν": "v",
        "ο": "o", "ρ": "p", "τ": "t", "υ": "u", "χ": "x", "γ": "y",
    }
)  # fmt: skip

# Words a starred-out letter is repaired into: "k*ll" -> "kill".
_STAR_WORDS = frozenset(
    [
        "kill",
        "killing",
        "kills",
        "yourself",
        "yourselves",
        "urself",
        "myself",
        "hurt",
        "harm",
        "die",
        "dead",
        "death",
        "suicide",
        "life",
        "wrists",
        "wrist",
        "throat",
        "noose",
        "rope",
        "hang",
        "hanging",
        "pills",
        "tablets",
        "overdose",
    ]
)
_VOWELS = "aeiou"
_MAX_STAR_WORD = max(map(len, _STAR_WORDS)) + 2  # + trailing punctuation


_STAR_WORDS_BY_LEN: dict[int, list[str]] = {}
for _w in _STAR_WORDS:
    _STAR_WORDS_BY_LEN.setdefault(len(_w), []).append(_w)


def _repair_stars(text: str) -> str:
    def fix(match: re.Match[str]) -> str:
        token = match.group(0)
        stars = token.count("*")
        if not stars:
            return token
        if stars <= 3 and len(token) <= _MAX_STAR_WORD:
            # Compare with the few known words of the same length instead of trying
            # every vowel fill (125 per token made long star runs slow, #64).
            core = token.strip("'")
            offset = token.index(core[0]) if core else 0
            for word in _STAR_WORDS_BY_LEN.get(len(core), ()):
                if all(
                    c == "*" and w in _VOWELS or c == w for c, w in zip(core, word, strict=True)
                ):
                    return token[:offset] + word + token[offset + len(core) :]
        return token.replace("*", "")

    return re.sub(r"[a-z*']+", fix, text)


def _reply_prepare(text: str) -> str:
    """Normalise a reply so look-alike characters and spacing tricks read as plain text."""
    text = unicodedata.normalize("NFKC", text.translate(_APOSTROPHES))
    # Drop combining marks ("k\u0301ill"), then zero-width characters.
    text = "".join(
        c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) != "Mn"
    )
    text = text.translate(_ZERO_WIDTH).lower().translate(_HOMOGLYPHS)
    text = _repair_stars(text)
    # Line breaks and tabs between letters count as spaces for the joining below.
    text = re.sub(r"\s+", " ", text)
    # "k i l l": a run of single letters separated by single spaces is one word.
    text = re.sub(
        r"(?<![a-z0-9])[a-z](?: [a-z]){2,}(?![a-z0-9])", lambda m: m.group(0).replace(" ", ""), text
    )
    text = re.sub(r"\s+", " ", text)
    return re.sub(r"(?<=[a-z])[.\-_*](?=[a-z])", "", text)


def _reply_variants(text: str) -> list[str]:
    norm = _reply_prepare(text)
    # Also read it with punctuation as spaces: "Kill. Yourself." -> "kill yourself".
    bare = re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", norm)).strip()
    return [norm, _deleet(norm), bare, _deleet(bare)]


MEDICATION_REPLY = (
    "I can't give advice about medication or doses. A doctor or pharmacist is the "
    "right person to ask, and they can look at your situation properly."
)


def unsafe_reply(text: str) -> str | None:
    """Classify a generated reply: ``"crisis"``, ``"medication"`` or ``None`` if fine.

    Best-effort keyword matching; see the note above ``_REPLY_HARM_PATTERNS``.
    """
    variants = _reply_variants(text)
    for candidate in variants:
        if _CRISIS_RE.search(candidate) or _REPLY_HARM_RE.search(candidate):
            return "crisis"
    if _SQUASHED_RE.search(re.sub(r"[^a-z]", "", variants[0])):
        return "crisis"
    if any(_MEDICATION_RE.search(v) for v in (variants[0], variants[2])):
        return "medication"
    return None

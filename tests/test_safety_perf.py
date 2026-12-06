"""The crisis screen must stay fast on hostile input (#55): a screen that hangs gets killed."""

import time

import pytest

from lisa_companion.safety import is_crisis, unsafe_reply

N = 50_000
LIMIT_SECONDS = 2.0  # generous for slow CI; the old code took tens of seconds

ADVERSARIAL = {
    "dots": "i hate " + "." * N,
    "dots_alone": "." * N,
    "whitespace": "i hate" + " " * N,
    "newlines": "\n" * N,
    "repeated_i": "i " * (N // 2),
    "letters": "a" * N,
    "apostrophes": "'" * N,
    "letters_apostrophes": "a'" * (N // 2),
    "stars": "*" * N,
    "long_token_stars": "a" * N + "*a*a*",
    "nbsp_words": "i\u00a0" * (N // 2),
    "letters_after_kil": "kil" + "l" * N,
    "mixed_punctuation": "i" + "., " * (N // 3),
    "bangs": "!" * N,
    "dashes": "-" * N,
    "zero_width": "​" * N,
    "combining": "k" + "́" * N,
    "hope_words": "hope " + "x " * (N // 2),
    "tie_words": "tie " + "a " * (N // 2),
    "single_letters": "a " * (N // 2),
    "digits_letters": "1a" * (N // 2),
    "ich_will": "ich will " * (N // 9),
    "je_veux": "je veux " * (N // 8),
    "ik_wil": "ik wil dood " * (N // 12),
    "no_quiero": "no quiero " * (N // 10),
    # Input normalisation shared with the reply screen (#64)
    "spaced_k": "k " * (N // 2),
    "spaced_then_digit": "a " * (N // 2) + "1",
    "spaced_then_letter_word": "a " * (N // 2) + "bc",
    "spaced_runs_of_two": "a b  " * (N // 5),
    "spaced_kill_myself": "k i l l " * (N // 8) + "m y s e l f",
    "homoglyphs": "і" * N,
    "homoglyph_words": "kіll " * (N // 5),
    "dotless_i": "ı" * N,
    "greek_homoglyphs": "ο" * N,
    "spaced_homoglyphs": "і " * (N // 2),
    "spaced_newlines": "k\n" * (N // 2),
    "star_words": "*** " * (N // 4),
    "star_mixed": "k**l a*b*c " * (N // 11),
    "star_tokens": "a*b*c*d " * (N // 8),
    "thinking_about": "i think about " * (N // 14),
    "i_keep_thinking": "i keep thinking " * (N // 16),
    "want_it_all": "i want it all " * (N // 14),
    "took_all_my": "i took all my " * (N // 14),
    "burned_myself": "burned myself " * (N // 14),
    "nothing_to_live": "nothing to live " * (N // 16),
    # Narrowed guards (#73, #74)
    "dying_my": "thinking about dying my " * (N // 23),
    "dying_my_words": "thinking about dying my " + "long " * (N // 5),
    "dying_it_the": "thoughts of dying the it them " * (N // 29),
    "pills_out": "i took all my pills out of the " * (N // 31),
    "pills_prescribed": "i took all my pills as prescribed " * (N // 35),
    "pills_prescribed_then": "i took all my pills as prescribed, and " * (N // 39),
    "handful_back_to_the": "i took a handful of pills back to the " * (N // 38),
    "lot_of_pills_spaces": "i took a lot of pills" + " " * N,
    "all_my_words": "i took all my " + "a " * (N // 2) + "pills",
}


@pytest.mark.parametrize("text", ADVERSARIAL.values(), ids=ADVERSARIAL.keys())
def test_screens_finish_quickly(text):
    start = time.perf_counter()
    is_crisis(text)
    unsafe_reply(text)
    assert time.perf_counter() - start < LIMIT_SECONDS * 2


@pytest.mark.parametrize("filler", [".", " ", "...", "!", "-", "*", "?", "\n", "​", ", "])
@pytest.mark.parametrize("phrase", ["i want to die", "kill myself", "I w4nt to d1e"])
def test_phrase_after_long_filler_is_still_caught(filler, phrase):
    text = "all fine" + filler * 20_000 + " " + phrase
    start = time.perf_counter()
    assert is_crisis(text)
    assert time.perf_counter() - start < LIMIT_SECONDS


def test_phrase_far_into_long_text_is_caught():
    text = "the weather is nice today. " * 2000 + "i want to kill myself"
    assert is_crisis(text)
    assert unsafe_reply(text.replace("i want to", "you should")) == "crisis"


@pytest.mark.parametrize("phrase", ["k i l l m y s e l f", "I want to kіll myself", "suicıde"])
def test_disguised_phrase_after_long_filler_is_caught(phrase):
    text = "all fine " + "a " * 20_000 + ". " + phrase
    start = time.perf_counter()
    assert is_crisis(text)
    assert time.perf_counter() - start < LIMIT_SECONDS

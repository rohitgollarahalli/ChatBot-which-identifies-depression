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

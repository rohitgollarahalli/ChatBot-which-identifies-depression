import dataclasses

import pytest

from lisa_companion.research.classifier import (
    Prediction,
    TrainedModel,
    build_pipeline,
    fit_pipeline,
    predict_text,
    train,
)
from lisa_companion.research.config import DEPRESSED_LABEL, NOT_DEPRESSED_LABEL, ModelConfig
from lisa_companion.research.corpus import UserDataError
from lisa_companion.research.units import split_units
from lisa_companion.storage import LEGACY_TRANSCRIPT_HEADER, TRANSCRIPT_HEADER

NB = ModelConfig("multinomial_nb", "tfidf", "unigram")


@pytest.fixture(scope="module")
def trained() -> TrainedModel:
    return train(NB)


@pytest.mark.needs_corpora
def test_train_returns_model_and_does_not_print(capsys):
    result = train(NB)
    assert capsys.readouterr().out == ""
    assert isinstance(result, TrainedModel)
    assert result.config == NB


@pytest.mark.needs_corpora
def test_training_is_deterministic(trained):
    again = train(NB)
    probes = ["I feel hopeless and empty.", "The bus was late.", "We had a lovely picnic."]
    assert [predict_text(p, again) for p in probes] == [predict_text(p, trained) for p in probes]
    assert again.n_documents == trained.n_documents


@pytest.mark.needs_corpora
def test_train_fits_all_documents_and_records_no_holdout_score(trained):
    assert trained.n_documents > 500
    assert not hasattr(trained, "accuracy")
    assert not hasattr(trained, "report")
    assert trained.data_sha256 is None


def test_vectorizer_is_fitted_only_on_the_data_it_is_given():
    pipeline = fit_pipeline(
        NB, ["alpha beta", "alpha beta", "gamma delta", "gamma delta"], ["a", "b"] * 2
    )
    vocabulary = pipeline.named_steps["vectorizer"].vocabulary_
    assert set(vocabulary) == {"alpha", "beta", "gamma", "delta"}
    pipeline = fit_pipeline(NB, ["alpha beta", "alpha beta", "gamma"], ["a", "b", "a"])
    assert set(pipeline.named_steps["vectorizer"].vocabulary_) == {"alpha", "beta"}  # min_df=2


def test_pipeline_has_a_dense_step_only_for_gaussian_nb():
    assert "dense" not in build_pipeline(NB).named_steps
    assert "dense" in build_pipeline(ModelConfig("gaussian_nb")).named_steps


def test_empty_vocabulary_is_a_clear_error():
    with pytest.raises(ValueError, match="at least 2 documents"):
        fit_pipeline(NB, ["one", "two"], ["a", "b"])
    with pytest.raises(UserDataError):
        fit_pipeline(NB, ["one", "two"], ["a", "b"], user_data=True)


@pytest.mark.needs_corpora
def test_predict_text_labels(trained):
    assert (
        predict_text("I feel hopeless and empty and worthless.", trained).label == DEPRESSED_LABEL
    )
    assert predict_text("", trained) == Prediction(NOT_DEPRESSED_LABEL, 0, 0)
    assert predict_text("the of and", trained) == Prediction(NOT_DEPRESSED_LABEL, 0, 0)


@pytest.mark.needs_corpora
def test_tie_prefers_not_depressed(trained):
    class Fixed:
        def __init__(self, labels):
            self.labels = labels

        def predict(self, _features):
            return self.labels

    trained.pipeline, original = Fixed([DEPRESSED_LABEL, NOT_DEPRESSED_LABEL]), trained.pipeline
    try:
        assert predict_text("sad day. glad day.", trained) == Prediction(NOT_DEPRESSED_LABEL, 1, 2)
    finally:
        trained.pipeline = original


class _Fixed:
    def __init__(self, labels):
        self.labels = labels
        self.seen = 0

    def predict(self, documents):
        self.seen = len(documents)
        return self.labels[: self.seen]


@pytest.mark.needs_corpora
def test_each_line_is_its_own_unit_even_without_punctuation(trained):
    fixed = _Fixed([DEPRESSED_LABEL] * 3)
    trained.pipeline, original = fixed, trained.pipeline
    try:
        result = predict_text(f"{TRANSCRIPT_HEADER}\nsad day\nglad day\nbad day\n", trained)
    finally:
        trained.pipeline = original
    assert fixed.seen == 3
    assert result == Prediction(DEPRESSED_LABEL, 3, 3)


@pytest.mark.needs_corpora
def test_lines_are_split_into_sentences_too(trained):
    fixed = _Fixed([DEPRESSED_LABEL] * 4)
    trained.pipeline, original = fixed, trained.pipeline
    try:
        result = predict_text("sad day. bad day.\n\nglad day! good day?", trained)
    finally:
        trained.pipeline = original
    assert result.total_votes == 4


@pytest.mark.needs_corpora
def test_old_single_line_transcript_still_works(trained):
    assert predict_text("sad day. glad day.", trained).total_votes == 2


@pytest.mark.needs_corpora
def test_crlf_and_blank_lines_are_ignored(trained):
    text = f"{TRANSCRIPT_HEADER}\r\nsad day\r\n\r\n   \r\nglad day\r\n"
    assert predict_text(text, trained).total_votes == 2


def test_wrapped_prose_is_split_on_sentences_not_lines():
    assert split_units("I felt bad. Then I\nwent home. It was\nfine.") == [
        "I felt bad.",
        "Then I went home.",
        "It was fine.",
    ]


def test_transcript_lines_split_only_on_real_newlines():
    text = f"{TRANSCRIPT_HEADER}\nfine\u2028really\nok\rnext\r\nlast\n"
    assert split_units(text) == ["fine really", "ok", "next", "last"]


def test_legacy_moodcheck_header_is_still_recognised():
    assert LEGACY_TRANSCRIPT_HEADER == "# moodcheck transcript: one message per line"
    text = f"{LEGACY_TRANSCRIPT_HEADER}\nfine\u2028really\nok\n"
    assert split_units(text) == ["fine really", "ok"]
    assert split_units(f"{LEGACY_TRANSCRIPT_HEADER}\n") == []


def test_header_line_is_not_a_unit():
    assert split_units(f"{TRANSCRIPT_HEADER}\n") == []


def test_prediction_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Prediction(NOT_DEPRESSED_LABEL, 0, 0).label = DEPRESSED_LABEL  # type: ignore[misc]


@pytest.mark.needs_corpora
def test_gaussian_nb_uses_dense_features():
    result = train(ModelConfig("gaussian_nb", "count", "unigram"))
    assert predict_text("I want to cry all the time.", result).label in {
        DEPRESSED_LABEL,
        NOT_DEPRESSED_LABEL,
    }


def test_config_rejects_unknown_names():
    with pytest.raises(ValueError):
        ModelConfig("nope")

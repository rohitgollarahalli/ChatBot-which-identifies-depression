"""Train and apply the research-mode text classifier.

Each document is cleaned (see ``preprocessing``), vectorized with TF-IDF or
counts over unigrams/bigrams and classified with one of several scikit-learn
models. The bundled corpora are class-balanced before training; user data is not.

This is an educational exercise, not a screening tool: the "not depressed"
corpus is happy-moment text, so the model largely tells happy writing from
sad writing.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.naive_bayes import GaussianNB, MultinomialNB
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from sklearn.svm import SVC

from lisa_companion.research.config import DEPRESSED_LABEL, NOT_DEPRESSED_LABEL, ModelConfig
from lisa_companion.research.corpus import (
    RANDOM_SEED,
    Dataset,
    UserDataError,
    UserFile,
    load_dataset,
    read_user_file,
)
from lisa_companion.research.preprocessing import Preprocessor
from lisa_companion.research.units import split_units
from lisa_companion.safety import CRISIS_MESSAGE, DISCLAIMER, RESEARCH_NOTE, is_crisis

MODELS: dict[str, Any] = {
    "svm": lambda: SVC(kernel="linear"),
    "multinomial_nb": MultinomialNB,
    "gaussian_nb": GaussianNB,
    "random_forest": lambda: RandomForestClassifier(random_state=RANDOM_SEED),
    "mlp": lambda: MLPClassifier(
        solver="lbfgs",
        alpha=1e-5,
        hidden_layer_sizes=(5, 2),
        max_iter=1000,
        random_state=RANDOM_SEED,
    ),
}


class EmptyVocabularyError(ValueError):
    """No word appears in enough documents to build a vocabulary."""


class UserEmptyVocabularyError(EmptyVocabularyError, UserDataError):
    """The same problem, in the user's own data."""


@dataclass
class TrainedModel:
    """A fitted pipeline (vectorizer, optional dense step, classifier) and what made it."""

    pipeline: Pipeline
    config: ModelConfig
    preprocessing_fingerprint: str
    n_documents: int
    data_sha256: str | None = None  # hash of the user's CSV; None for the bundled corpora


def build_vectorizer(kind: str, ngram: str) -> Any:
    ngram_range = (1, 1) if ngram == "unigram" else (1, 2)
    if kind == "tfidf":
        return TfidfVectorizer(ngram_range=ngram_range, min_df=2)
    if kind == "count":
        return CountVectorizer(ngram_range=ngram_range, min_df=2)
    raise ValueError(f"Unknown vectorizer: {kind}")


def _to_dense(matrix: Any) -> Any:
    return matrix.toarray()


def build_pipeline(config: ModelConfig) -> Pipeline:
    """An unfitted pipeline, so the vectorizer only ever sees the data it is fitted on."""
    steps: list[tuple[str, Any]] = [
        ("vectorizer", build_vectorizer(config.vectorizer, config.ngram))
    ]
    if config.model == "gaussian_nb":
        # GaussianNB cannot take sparse input; the other models can.
        steps.append(("dense", FunctionTransformer(_to_dense, accept_sparse=True)))
    steps.append(("model", MODELS[config.model]()))
    return Pipeline(steps)


def fit_pipeline(
    config: ModelConfig, documents: list[str], labels: list[str], *, user_data: bool = False
) -> Pipeline:
    """Fit a fresh pipeline; a vocabulary-less corpus is reported as a data error."""
    pipeline = build_pipeline(config)
    try:
        pipeline.fit(documents, labels)
    except ValueError as exc:
        # The wording differs between scikit-learn versions.
        if "empty vocabulary" not in str(exc) and "no terms remain" not in str(exc):
            raise
        message = "no word appears in at least 2 documents, so there is nothing to learn from"
        raise (
            UserEmptyVocabularyError(message) if user_data else EmptyVocabularyError(message)
        ) from None
    return pipeline


def prepare_dataset(data_path: Path | str | UserFile | None = None) -> tuple[Dataset, str | None]:
    """Load the cleaned dataset and, for user data, the hash of the bytes it was parsed from."""
    user_file = None
    if data_path is not None:
        user_file = data_path if isinstance(data_path, UserFile) else read_user_file(data_path)
    # The bundled corpora are balanced; a user's data is used as it is, so no row is dropped.
    dataset = load_dataset(Preprocessor().clean, balance=user_file is None, data_path=user_file)
    return dataset, user_file.sha256 if user_file else None


def train(config: ModelConfig, *, data_path: Path | str | UserFile | None = None) -> TrainedModel:
    """Fit on every document of the bundled corpora (or of the user's CSV).

    There is deliberately no hold-out score here: one split of this data says
    little. Use ``lisa_companion.research.evaluation.evaluate`` for an estimate.
    """
    dataset, data_sha256 = prepare_dataset(data_path)
    return train_on(config, dataset, data_sha256)


def train_on(config: ModelConfig, dataset: Dataset, data_sha256: str | None = None) -> TrainedModel:
    pipeline = fit_pipeline(
        config, dataset.documents, dataset.labels, user_data=data_sha256 is not None
    )
    return TrainedModel(
        pipeline=pipeline,
        config=config,
        preprocessing_fingerprint=Preprocessor().fingerprint(),
        n_documents=len(dataset.documents),
        data_sha256=data_sha256,
    )


@dataclass(frozen=True)
class Prediction:
    """The outcome of the sentence vote."""

    label: str
    depressed_votes: int
    total_votes: int


def predict_text(text: str, trained: TrainedModel) -> Prediction:
    """Classify text by majority vote over its units (lines, then sentences)."""
    preprocess = Preprocessor()
    units = split_units(text) or [text]
    cleaned = [c for c in (preprocess.clean(u) for u in units) if c]
    if not cleaned:
        return Prediction(NOT_DEPRESSED_LABEL, 0, 0)

    predictions = list(trained.pipeline.predict(cleaned))
    depressed = predictions.count(DEPRESSED_LABEL)
    not_depressed = predictions.count(NOT_DEPRESSED_LABEL)
    # On a tie, prefer the less alarming label.
    label = DEPRESSED_LABEL if depressed > not_depressed else NOT_DEPRESSED_LABEL
    return Prediction(label, depressed, len(predictions))


def verdict_message(prediction: Prediction, transcript: str) -> str:
    """What to show for a classified transcript.

    Crisis language always overrides the model: a wrong "does not show signs"
    guess right after someone wrote about suicide would be harmful.
    """
    if is_crisis(transcript):
        return CRISIS_MESSAGE
    verdict = (
        "shows signs of depression"
        if prediction.label == DEPRESSED_LABEL
        else "does not show signs of depression"
    )
    votes = ""
    if prediction.total_votes:
        noun = "part" if prediction.total_votes == 1 else "parts"
        votes = f" ({prediction.depressed_votes} of {prediction.total_votes} {noun}"
        if 2 * prediction.depressed_votes == prediction.total_votes:
            votes += "; a tie counts as no"
        votes += ")"
    return f"The model's guess: the transcript {verdict}{votes}.\n{RESEARCH_NOTE}\n{DISCLAIMER}"

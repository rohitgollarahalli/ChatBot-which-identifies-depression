"""Honest evaluation of the research-mode classifiers.

``evaluate`` runs grouped, stratified k-fold cross-validation: a fresh pipeline
(vectorizer included) is fitted on each fold's training part only, and documents
that share a leakage group never sit on both sides of a split. It also trains on
all data and counts how many of the neutral probe sentences are called depressed.

The numbers measure how well a model separates these sources of text. They say
nothing about whether anyone is depressed.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, pstdev

from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.model_selection import StratifiedGroupKFold

from lisa_companion.research.classifier import (
    EmptyVocabularyError,
    fit_pipeline,
    predict_text,
    prepare_dataset,
    train_on,
)
from lisa_companion.research.config import (
    DEPRESSED_LABEL,
    MODEL_NAMES,
    NGRAM_NAMES,
    NOT_DEPRESSED_LABEL,
    VECTORIZER_NAMES,
    ModelConfig,
)
from lisa_companion.research.corpus import RANDOM_SEED, Dataset, UserFile
from lisa_companion.research.probe import load_probe_sentences

CAVEAT = (
    "Caveat: these numbers measure how well a model separates these sources of text, "
    "not whether anyone is depressed."
)
GROUPS_CAVEAT_BUNDLED = (
    "Groups for the Reddit text are paragraph-level (see the data card), so leakage between "
    "train and test is reduced, not eliminated."
)
GROUPS_CAVEAT_USER = (
    "Leakage control is only as good as the group column in your file; rows without a "
    "group each count as their own group."
)
METRICS = ("accuracy", "precision", "recall", "f1", "macro_f1")
LABEL_ORDER = (NOT_DEPRESSED_LABEL, DEPRESSED_LABEL)


class EvaluationError(ValueError):
    """The data cannot be cross-validated (for example too few groups per class)."""


@dataclass(frozen=True)
class FoldResult:
    fold: int
    n_test: int
    accuracy: float
    precision: float  # of the depressed class
    recall: float  # of the depressed class
    f1: float  # of the depressed class
    macro_f1: float


@dataclass(frozen=True)
class EvaluationReport:
    config: ModelConfig
    user_data: bool
    n_documents: int
    folds_requested: int
    folds_used: int
    folds: tuple[FoldResult, ...]
    # Rows are the true class, columns the predicted class, both in LABEL_ORDER,
    # summed over the folds.
    confusion: tuple[tuple[int, int], tuple[int, int]]
    # Out-of-fold recall of each source's own label (bundled data only).
    source_recall: dict[str, float]
    probe_false_positives: int
    probe_total: int

    def summary(self, metric: str) -> tuple[float, float]:
        """Mean and (population) standard deviation of ``metric`` over the folds."""
        values = [getattr(fold, metric) for fold in self.folds]
        return mean(values), pstdev(values)

    @property
    def notes(self) -> tuple[str, ...]:
        if self.folds_used == self.folds_requested:
            return ()
        return (
            f"Only {self.folds_used} folds were possible (asked for {self.folds_requested}): "
            "with more, some fold would have had a single class in its training or test part.",
        )


def _usable_splits(dataset: Dataset, folds: int) -> list[tuple[list[int], list[int]]] | None:
    """The splits for ``folds`` folds, or None if any part would hold a single class."""
    splitter = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=RANDOM_SEED)
    labels = dataset.labels
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            splits = [
                (train.tolist(), test.tolist())
                for train, test in splitter.split(dataset.documents, labels, dataset.groups)
            ]
    except ValueError:
        return None
    for train, test in splits:
        if any(len({labels[i] for i in part}) < 2 for part in (train, test)):
            return None
    return splits


def _choose_splits(dataset: Dataset, folds: int) -> list[tuple[list[int], list[int]]]:
    # More folds than distinct groups can never work, so do not walk down from, say, 1000.
    start = min(folds, len(set(dataset.groups)))
    for count in range(start, 1, -1):
        splits = _usable_splits(dataset, count)
        if splits is not None:
            return splits
    raise EvaluationError(
        "cannot cross-validate: even with 2 folds, some fold would contain only one class. "
        "The data needs more documents or more groups of each class "
        "(documents in the same group are always kept together)."
    )


def _evaluate_dataset(
    config: ModelConfig, dataset: Dataset, data_sha256: str | None, folds: int
) -> EvaluationReport:
    if folds < 2:
        raise ValueError("folds must be at least 2")
    user_data = data_sha256 is not None
    splits = _choose_splits(dataset, folds)
    documents, labels = dataset.documents, dataset.labels

    predicted: list[str] = [""] * len(documents)
    results: list[FoldResult] = []
    for number, (train, test) in enumerate(splits, start=1):
        try:
            pipeline = fit_pipeline(
                config,
                [documents[i] for i in train],
                [labels[i] for i in train],
                user_data=user_data,
            )
        except EmptyVocabularyError:
            raise EvaluationError(
                f"fold {number} of {len(splits)} could not be fitted: its training part was too "
                "small (no word appears in at least 2 of its documents). The data needs more "
                "documents, or try fewer --folds."
            ) from None
        truth = [labels[i] for i in test]
        guess = list(pipeline.predict([documents[i] for i in test]))
        for i, label in zip(test, guess, strict=True):
            predicted[i] = label
        precision, recall, f1, _ = precision_recall_fscore_support(
            truth, guess, labels=[DEPRESSED_LABEL], zero_division=0
        )
        results.append(
            FoldResult(
                fold=number,
                n_test=len(test),
                accuracy=float(accuracy_score(truth, guess)),
                precision=float(precision[0]),
                recall=float(recall[0]),
                f1=float(f1[0]),
                macro_f1=float(f1_score(truth, guess, average="macro", zero_division=0)),
            )
        )

    matrix = confusion_matrix(labels, predicted, labels=list(LABEL_ORDER))
    confusion = (
        (int(matrix[0][0]), int(matrix[0][1])),
        (int(matrix[1][0]), int(matrix[1][1])),
    )

    source_recall: dict[str, float] = {}
    if not user_data:
        for source in sorted(set(dataset.sources)):
            rows = [i for i, s in enumerate(dataset.sources) if s == source]
            hits = sum(1 for i in rows if predicted[i] == labels[i])
            source_recall[source] = hits / len(rows)

    # The probe goes through predict_text, the same path users get.
    try:
        trained = train_on(config, dataset, data_sha256)
    except EmptyVocabularyError:
        raise EvaluationError(
            "the model could not be fitted on all the data: no word appears in at least "
            "2 documents. The data needs more documents."
        ) from None
    probes = load_probe_sentences()
    false_positives = sum(predict_text(s, trained).label == DEPRESSED_LABEL for s in probes)
    return EvaluationReport(
        config=config,
        user_data=user_data,
        n_documents=len(documents),
        folds_requested=folds,
        folds_used=len(splits),
        folds=tuple(results),
        confusion=confusion,
        source_recall=source_recall,
        probe_false_positives=false_positives,
        probe_total=len(probes),
    )


def evaluate(
    config: ModelConfig, *, data_path: Path | str | UserFile | None = None, folds: int = 5
) -> EvaluationReport:
    """Cross-validate ``config`` on the bundled corpora or on the user's CSV."""
    dataset, data_sha256 = prepare_dataset(data_path)
    return _evaluate_dataset(config, dataset, data_sha256, folds)


def all_configs() -> list[ModelConfig]:
    return [
        ModelConfig(model, vectorizer, ngram)
        for model in MODEL_NAMES
        for vectorizer in VECTORIZER_NAMES
        for ngram in NGRAM_NAMES
    ]


def evaluate_all(
    *, data_path: Path | str | UserFile | None = None, folds: int = 5
) -> list[EvaluationReport]:
    """Evaluate every model x vectorizer x ngram combination (loads the data once)."""
    dataset, data_sha256 = prepare_dataset(data_path)
    return [_evaluate_dataset(config, dataset, data_sha256, folds) for config in all_configs()]


_SHORT = {"reddit_depression": "reddit", "happydb": "happydb", "goemotions_neutral": "goemo"}


def _pm(report: EvaluationReport, metric: str) -> str:
    avg, spread = report.summary(metric)
    return f"{avg:.2f}±{spread:.2f}"


def _caveats(reports: list[EvaluationReport]) -> list[str]:
    user = reports[0].user_data
    lines = [CAVEAT, GROUPS_CAVEAT_USER if user else GROUPS_CAVEAT_BUNDLED]
    lines.extend(dict.fromkeys(note for r in reports for note in r.notes))
    return lines


def _probe_label(user: bool) -> str:
    return (
        "Neutral probe (our own text, so a check on the bundled-style task, not on your data)"
        if user
        else "Neutral probe"
    )


def format_report(report: EvaluationReport) -> str:
    """Plain-text report for one configuration."""
    config = report.config
    data = "your data" if report.user_data else "bundled data"
    lines = [
        f"Evaluation of {config.model} / {config.vectorizer} / {config.ngram} "
        f"({data}, {report.n_documents} documents)",
        f"Grouped, stratified {report.folds_used}-fold cross-validation "
        f"(vectorizer refitted on each fold's training part). Depressed-class metrics.",
        "",
        "fold  tested  accuracy  precision  recall  f1    macro-f1",
    ]
    for f in report.folds:
        lines.append(
            f"{f.fold:<5} {f.n_test:<7} {f.accuracy:<9.2f} {f.precision:<10.2f} "
            f"{f.recall:<7.2f} {f.f1:<5.2f} {f.macro_f1:.2f}"
        )
    lines.append(
        f"mean±std  {_pm(report, 'accuracy')}  {_pm(report, 'precision')}  "
        f"{_pm(report, 'recall')}  {_pm(report, 'f1')}  {_pm(report, 'macro_f1')}"
    )
    (tn, fp), (fn, tp) = report.confusion
    lines += [
        "",
        "Confusion matrix, summed over folds (rows: true class, columns: predicted)",
        f"                 {NOT_DEPRESSED_LABEL:>13} {DEPRESSED_LABEL:>9}",
        f"{NOT_DEPRESSED_LABEL:>16} {tn:>13} {fp:>9}",
        f"{DEPRESSED_LABEL:>16} {fn:>13} {tp:>9}",
    ]
    if report.source_recall:
        lines += ["", "Out-of-fold recall by source (share classified as the source's own label)"]
        lines += [f"  {name:<20} {value:.2f}" for name, value in report.source_recall.items()]
    lines += [
        "",
        f"{_probe_label(report.user_data)}: {report.probe_false_positives} of "
        f"{report.probe_total} everyday sentences predicted depressed (model trained on all data; "
        "ideal is 0)",
        "",
        *_caveats([report]),
    ]
    return "\n".join(lines)


def format_table(reports: list[EvaluationReport]) -> str:
    """Compact comparison table of several reports (mean±std over the folds)."""
    user = reports[0].user_data
    sources = list(reports[0].source_recall)
    head = (
        f"{'model':<15} {'vectorizer':<10} {'ngram':<8} {'accuracy':<10} {'precision':<10} "
        f"{'recall':<10} {'f1':<10} {'macro-f1':<10}"
    )
    for name in sources:
        head += f" {'rec:' + _SHORT.get(name, name):<12}"
    head += " probe FP"
    lines = [
        f"Grouped, stratified cross-validation, {reports[0].folds_used} folds; "
        f"{'your data' if user else 'bundled data'}, {reports[0].n_documents} documents. "
        "Depressed-class metrics, mean±std (population std) over folds.",
        head,
    ]
    for r in reports:
        row = (
            f"{r.config.model:<15} {r.config.vectorizer:<10} {r.config.ngram:<8} "
            f"{_pm(r, 'accuracy'):<10} {_pm(r, 'precision'):<10} {_pm(r, 'recall'):<10} "
            f"{_pm(r, 'f1'):<10} {_pm(r, 'macro_f1'):<10}"
        )
        for name in sources:
            row += f" {r.source_recall[name]:<12.2f}"
        row += f" {r.probe_false_positives}/{r.probe_total}"
        lines.append(row)
    legend = ", ".join(f"rec:{_SHORT.get(n, n)} = {n}" for n in sources)
    lines += [
        "",
        f"Out-of-fold recall by source: {legend}." if sources else "",
        f"{_probe_label(user)}: sentences predicted depressed (ideal 0).",
        *_caveats(reports),
    ]
    return "\n".join(lines)

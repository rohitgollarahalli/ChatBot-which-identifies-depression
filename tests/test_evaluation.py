import pytest

from lisa_companion.research import evaluation
from lisa_companion.research.config import ModelConfig
from lisa_companion.research.corpus import (
    SOURCE_HAPPYDB,
    SOURCE_NEUTRAL,
    SOURCE_REDDIT,
    Dataset,
    UserDataError,
    load_dataset,
    read_user_file,
)
from lisa_companion.research.evaluation import (
    EvaluationError,
    EvaluationReport,
    evaluate,
    format_report,
    format_table,
)
from lisa_companion.research.preprocessing import Preprocessor

NB = ModelConfig("multinomial_nb", "tfidf", "unigram")


@pytest.fixture(scope="module")
def report() -> EvaluationReport:
    return evaluate(NB)


@pytest.mark.needs_corpora
def test_default_is_five_folds_over_all_documents(report):
    dataset = load_dataset(Preprocessor().clean)
    assert report.folds_requested == report.folds_used == len(report.folds) == 5
    assert report.n_documents == len(dataset.documents)
    assert sum(f.n_test for f in report.folds) == len(dataset.documents)
    assert report.notes == ()


@pytest.mark.needs_corpora
def test_confusion_matrix_sums_to_the_dataset_size(report):
    assert sum(sum(row) for row in report.confusion) == report.n_documents
    (tn, fp), (fn, tp) = report.confusion
    assert tn + fp == fn + tp  # balanced classes


@pytest.mark.needs_corpora
def test_metrics_are_probabilities_and_summary_matches_folds(report):
    for metric in evaluation.METRICS:
        values = [getattr(f, metric) for f in report.folds]
        assert all(0.0 <= v <= 1.0 for v in values)
        avg, spread = report.summary(metric)
        assert min(values) <= avg <= max(values)
        assert spread >= 0


@pytest.mark.needs_corpora
def test_probe_count_is_within_range(report):
    assert report.probe_total == 60
    assert 0 <= report.probe_false_positives <= 60


@pytest.mark.needs_corpora
def test_bundled_report_has_recall_per_source(report):
    assert set(report.source_recall) == {SOURCE_REDDIT, SOURCE_HAPPYDB, SOURCE_NEUTRAL}
    assert all(0.0 <= v <= 1.0 for v in report.source_recall.values())


@pytest.mark.needs_corpora
def test_evaluation_is_deterministic(report):
    assert evaluate(NB) == report


@pytest.mark.needs_corpora
def test_fewer_folds_can_be_requested():
    result = evaluate(NB, folds=3)
    assert result.folds_used == 3 and len(result.folds) == 3
    assert sum(sum(row) for row in result.confusion) == result.n_documents


@pytest.mark.needs_corpora
def test_fewer_than_two_folds_is_rejected():
    with pytest.raises(ValueError, match="at least 2"):
        evaluate(NB, folds=1)


@pytest.mark.needs_corpora
def test_gaussian_nb_and_svm_evaluate():
    for model in ("gaussian_nb", "svm"):
        result = evaluate(ModelConfig(model, "count", "unigram"), folds=2)
        assert result.folds_used == 2


def _toy(groups_a, groups_b) -> Dataset:
    docs, labels, groups = [], [], []
    for label, names in (("depressed", groups_a), ("not_depressed", groups_b)):
        for i, group in enumerate(names):
            docs.append(f"{label} word{i % 3} common text")
            labels.append(label)
            groups.append(group)
    return Dataset(docs, labels, groups, ["user"] * len(docs))


def test_falls_back_to_fewer_folds_and_says_so():
    # Two groups per class cannot fill five folds with both classes in each part.
    dataset = _toy(["a", "a", "b", "b"], ["c", "c", "d", "d"])
    result = evaluation._evaluate_dataset(NB, dataset, "x" * 64, folds=5)
    assert result.folds_used == 2
    assert any("Only 2 folds" in note for note in result.notes)
    assert "Only 2 folds" in format_report(result)


def test_impossible_split_raises_a_clear_error():
    dataset = _toy(["a"] * 4, ["b"] * 4)  # one group per class: no fold can hold both
    with pytest.raises(EvaluationError, match="only one class"):
        evaluation._evaluate_dataset(NB, dataset, "x" * 64, folds=5)


@pytest.mark.needs_corpora
def test_report_text_states_the_caveats_and_values(report):
    text = format_report(report)
    assert "not whether anyone is depressed" in text
    assert "reduced, not eliminated" in text
    assert "Neutral probe" in text
    assert f"{report.probe_false_positives} of 60" in text
    assert "Confusion matrix" in text
    assert SOURCE_HAPPYDB in text and SOURCE_NEUTRAL in text


@pytest.mark.needs_corpora
def test_table_has_one_row_per_report_and_the_caveat(report):
    table = format_table([report, report])
    assert table.count("multinomial_nb") == 2
    assert "not whether anyone is depressed" in table
    assert "probe FP" in table


def test_all_configs_cover_every_combination():
    configs = evaluation.all_configs()
    assert len(configs) == len(set(configs)) == 5 * 2 * 2


def _csv(tmp_path):
    names = [
        *("alpha", "bravo", "charlie", "delta", "echo", "foxtrot"),
        *("golf", "hotel", "india", "juliet", "kilo", "lima"),
    ]
    rows = ["text,label,group"]
    for i, name in enumerate(names):
        rows.append(f"i feel sad and alone with {name},depressed,d{i}")
        rows.append(f"we had a nice walk and lunch with {name},not_depressed,n{i}")
    path = tmp_path / "mine.csv"
    path.write_text("\n".join(rows) + "\n")
    return path


def test_user_data_evaluation(tmp_path):
    path = _csv(tmp_path)
    result = evaluate(NB, data_path=path, folds=3)
    assert result.user_data and result.n_documents == 24
    assert result.source_recall == {}
    text = format_report(result)
    assert "your data" in text
    assert "group column in your file" in text
    assert "not on your data" in text  # the probe is labelled as a check on our own text
    assert "alpha" not in text  # no content is ever printed


def test_user_data_errors_are_user_data_errors(tmp_path):
    with pytest.raises(UserDataError):
        evaluate(NB, data_path=tmp_path / "missing.csv")


def test_user_file_is_read_once(tmp_path, monkeypatch):
    path = _csv(tmp_path)
    user_file = read_user_file(path)
    path.write_text("changed")  # the bytes already read are what get used
    result = evaluate(NB, data_path=user_file, folds=3)
    assert result.n_documents == 24


def test_fold_count_is_capped_at_the_number_of_groups(monkeypatch):
    dataset = _toy(["a", "a", "b", "b", "e", "e"], ["c", "c", "d", "d", "f", "f"])
    asked = []
    real = evaluation._usable_splits

    def spy(data, folds):
        asked.append(folds)
        return real(data, folds)

    monkeypatch.setattr(evaluation, "_usable_splits", spy)
    evaluation._choose_splits(dataset, 1000)
    assert asked and max(asked) <= 6


def test_imbalanced_user_data_evaluates_with_stratified_folds(tmp_path):
    rows = ["text,label,group"]
    names = [chr(97 + i) * 3 for i in range(18)]
    for i, name in enumerate(names):
        rows.append(f"we had a nice walk and lunch with {name},not_depressed,n{i}")
    for i, name in enumerate(names[:6]):
        rows.append(f"i feel sad and alone with {name},depressed,d{i}")
    path = tmp_path / "imb.csv"
    path.write_text("\n".join(rows) + "\n")
    result = evaluate(NB, data_path=path, folds=3)
    assert result.n_documents == 24
    (tn, fp), (fn, tp) = result.confusion
    assert tn + fp == 18 and fn + tp == 6


def _unique_word_toy() -> Dataset:
    docs, labels, groups = [], [], []
    for i in range(8):
        for label in ("depressed", "not_depressed"):
            docs.append(f"{label[:3]}word{i}x")
            labels.append(label)
            groups.append(f"{label}{i}")
    return Dataset(docs, labels, groups, ["user"] * len(docs))


@pytest.mark.parametrize("sha", [None, "x" * 64])
def test_a_fold_that_cannot_be_fitted_is_an_evaluation_error(sha):
    with pytest.raises(EvaluationError, match=r"[Ff]old 1.*too small"):
        evaluation._evaluate_dataset(NB, _unique_word_toy(), sha, folds=2)

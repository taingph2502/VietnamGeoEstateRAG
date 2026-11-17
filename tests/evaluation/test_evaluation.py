import ast
import math
from pathlib import Path

import pytest

from geoestate.evaluation import labels as labels_module
from geoestate.evaluation.labels import Corpus, grade
from geoestate.evaluation.metrics import bootstrap_difference, ndcg, percentile, reciprocal_rank
from geoestate.evaluation.questions import EvaluationError, Question, load_questions
from geoestate.evaluation.report import Context, render
from geoestate.evaluation.run import evaluate
from geoestate.pipeline.load import load
from geoestate.search.service import Mode, SearchService

QUESTIONS = Path(__file__).parents[2] / "evaluation" / "queries.json"


def question(**fields):
    return Question(
        **{"id": "T", "group": "g", "split": "dev", "query": "", "required": {}} | fields
    )


@pytest.fixture(scope="module")
def corpus(connection, dataset):
    load(connection, dataset)
    return Corpus.load(connection)


def test_ndcg():
    grades = {1: 3, 2: 1}
    assert ndcg([1, 2], grades) == 1
    assert ndcg([9, 8], grades) == 0
    assert ndcg([2, 1], grades) == pytest.approx((1 + 7 / math.log2(3)) / (7 + 1 / math.log2(3)))
    with pytest.raises(ValueError, match="không có tin đúng"):
        ndcg([1], {})


def test_reciprocal_rank_ignores_weak_matches():
    assert reciprocal_rank([5, 2, 1], {2: 1, 1: 3}) == pytest.approx(1 / 3)
    assert reciprocal_rank([5], {1: 3}) == 0


def test_percentile_and_bootstrap():
    assert percentile([4, 1, 3, 2], 0.5) == 2
    assert percentile([4, 1, 3, 2], 0.95) == 4
    mean, low, high = bootstrap_difference([1, 1, 0.5, 1], [0.5, 0, 0.5, 1], samples=500)
    assert mean == 0.375
    assert low <= mean <= high


def test_question_set():
    questions = load_questions(QUESTIONS)
    assert len(questions) == 195
    groups = {q.group for q in questions}
    for group in groups:
        splits = [q.split for q in questions if q.group == group]
        assert splits.count("test") == pytest.approx(len(splits) / 3, abs=1)


def test_unknown_key_is_rejected(tmp_path):
    path = tmp_path / "queries.json"
    path.write_text(
        '[{"id": "1", "group": "g", "split": "dev", "query": "x", "required": {"prise": [1, 2]}}]'
    )
    with pytest.raises(EvaluationError, match="prise"):
        load_questions(path)


def test_labels_do_not_use_search_code():
    tree = ast.parse(Path(labels_module.__file__).read_text(encoding="utf-8"))
    modules = [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not [m for m in modules if m and ("search" in m or "graph" in m)]


def test_conditional_grades(corpus):
    grades = grade(
        question(
            required={"property_type": ["apartment"], "places": ["Quận 7"], "price": [None, 6]},
            preferred={"features": ["pool", "gym"]},
        ),
        corpus,
    )
    assert grades == {90000001: 3, 90000022: 2, 90000003: 1, 90000004: 1, 90000021: 1}


def test_relation_grades(corpus):
    near = question(required={}, targets=({"near": ["metro:Thủ Đức"]},))
    grades = grade(near, corpus)
    assert grades[90000016] == 3
    assert 90000001 not in grades
    project = question(targets=({"project": "Vườn Xanh Mẫu"},))
    assert set(grade(project, corpus)) == {90000001, 90000002, 90000003, 90000022}
    with pytest.raises(EvaluationError):
        grade(question(targets=({"near": ["metro:Không có"]},)), corpus)


@pytest.fixture
def service(corpus, connection, embedder, sample):
    return SearchService(connection, embedder, sample.directory)


def test_report_has_ids_but_no_listing_content(service, corpus, dataset):
    questions = [
        question(
            query="chung cư ở Bình Thạnh",
            required={
                "property_type": ["apartment"],
                "places": ["Phường Bình Thạnh", "Quận Bình Thạnh"],
            },
        ),
        question(id="U", query="nhà dưới 1 tỷ", required={"price": [None, 1]}),
    ]
    evaluation = evaluate(questions, corpus, service, list(Mode))
    assert evaluation.without_answer == ("U",)
    assert [e.question.id for e in evaluation.parsing_errors] == ["U"]
    context = Context("dev", dataset.data_date, dataset.input_hash, "m", "v", "w")
    text = render(evaluation, context)
    assert "90000007" in text
    assert not [i.title for i in dataset.listings if i.title in text]


def test_evaluation_stops_when_a_component_is_off(service, corpus, embedder, monkeypatch):
    monkeypatch.setattr(embedder, "model", "khác", raising=False)
    with pytest.raises(EvaluationError, match="embedding"):
        evaluate([question(query="nhà")], corpus, service, [Mode.VECTOR])

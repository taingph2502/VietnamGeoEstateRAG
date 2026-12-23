import ast
import json
import math
from pathlib import Path

import pytest

from geoestate.domain.text import fold
from geoestate.evaluation import judging
from geoestate.evaluation import labels as labels_module
from geoestate.evaluation.labels import Corpus, grade
from geoestate.evaluation.metrics import (
    bootstrap_difference,
    ndcg,
    percentile,
    reciprocal_rank,
    share_interval,
)
from geoestate.evaluation.questions import EvaluationError, Question, load_questions
from geoestate.evaluation.report import Context, _graph_rule, render
from geoestate.evaluation.run import Evaluation, Outcome, evaluate
from geoestate.pipeline.load import load
from geoestate.search.graph import GraphSearch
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


def test_bootstrap_draws_whole_clusters():
    first, second = [1, 1, 1, 0, 0, 0], [0] * 6
    _, low, high = bootstrap_difference(first, second, samples=500, clusters=list("aaabbb"))
    assert (low, high) == (0, 1)
    _, low, high = bootstrap_difference(first, second, samples=500)
    assert 0 < low < high < 1


def test_share_interval():
    low, high = share_interval(60, 61)
    assert (round(low, 3), round(high, 3)) == (0.913, 0.997)
    assert share_interval(5, 5)[1] == 1


@pytest.mark.parametrize(
    ("split", "count", "relations"),
    [("extended", 300, 200), ("round2", 300, 200), ("round3", 200, 100), ("round4", 140, 0)],
)
def test_large_question_set(split, count, relations):
    questions = load_questions(QUESTIONS.with_name(f"{split}.json"))
    assert len(questions) == count
    assert sum(bool(q.targets) for q in questions) == relations
    assert {q.split for q in questions} == {split}
    assert all(q.wording for q in questions)
    assert len({q.query for q in questions}) == count
    assert not {q.query for q in questions} & {q.query for q in load_questions(QUESTIONS)}


@pytest.mark.parametrize(
    ("earlier", "later"), [("extended", "round2"), ("extended", "round3"), ("round2", "round3")]
)
def test_each_round_uses_new_names_and_questions(earlier, later):
    old, new = (load_questions(QUESTIONS.with_name(f"{s}.json")) for s in (earlier, later))

    def names(questions):
        values = [v for q in questions for t in q.targets for v in t.values()]
        found = {n for v in values for n in (v if isinstance(v, list) else [v])}
        return {n for n in found if isinstance(n, str) and not n.startswith("metro:")}

    assert not names(old) & names(new)
    assert not {fold(q.query) for q in old} & {fold(q.query) for q in new}


def test_round4_repeats_no_earlier_question():
    earlier = {
        fold(q.query)
        for name in ("queries", "extended", "round2", "round3")
        for q in load_questions(QUESTIONS.with_name(f"{name}.json"))
    }
    assert not earlier & {fold(q.query) for q in load_questions(QUESTIONS.with_name("round4.json"))}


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


def test_large_report_separates_relation_questions(
    corpus, dataset, connection, embedder, sample, graph_loaded, graph_driver
):
    graph = GraphSearch(graph_driver, connection)
    service = SearchService(connection, embedder, sample.directory, graph=graph)
    questions = [
        question(
            query="căn hộ Vườn Xanh Mẫu",
            required={"property_type": ["apartment"]},
            targets=({"project": "Vườn Xanh Mẫu"},),
            wording="g:0",
        ),
        question(id="U", group="h", query="nhà", required={}, wording="h:0"),
    ]
    evaluation = evaluate(questions, corpus, service, list(Mode))
    context = Context("extended", dataset.data_date, dataset.input_hash, "m", "v", "w")
    text = render(evaluation, context)
    assert "| Câu quan hệ | 1 |" in text
    assert "| Câu khó viết tay | 1 |" in text


def test_evaluation_stops_when_a_component_is_off(service, corpus, embedder, monkeypatch):
    monkeypatch.setattr(embedder, "model", "khác", raising=False)
    with pytest.raises(EvaluationError, match="embedding"):
        evaluate([question(query="nhà")], corpus, service, [Mode.VECTOR])


@pytest.mark.parametrize(
    ("relation", "other", "verdict"),
    [
        ([1.0, 0.9, 1.0], [0.8, 0.8], "đạt"),
        ([1.0, 0.0, 0.5], [0.8, 0.8], "không đạt"),  # Khoảng tin cậy chứa 0.
        ([1.0, 0.9, 1.0], [0.8, 0.7], "không đạt"),  # Nhóm khác giảm quá 0,02.
    ],
)
def test_graph_rule(relation, other, verdict):
    def outcomes(scores, others):
        groups = [("relation", s) for s in scores] + [("location", s) for s in others]
        return [Outcome(question(group=g), (), None, s, None, 0) for g, s in groups]

    evaluation = Evaluation(
        {
            Mode.HYBRID: outcomes([0.5, 0.5, 0.5], [0.8, 0.8]),
            Mode.HYBRID_GRAPH: outcomes(relation, other),
        },
        [],
        "",
        (),
    )
    lines = _graph_rule(evaluation, ["relation", "location"])
    assert lines[-1] == f"**Kết quả theo luật: {verdict}.**"


def test_judgments(tmp_path):
    path = tmp_path / "judgments.csv"
    path.write_text("question_id,listing_id,score\nT,1,2\nT,2,0\n", encoding="utf-8")
    judgments = judging.read_judgments(path)
    assert judging.scores({Mode.TEXT: {"T": [1, 2]}}, judgments) == {Mode.TEXT: {"T": (1.0, 1.0)}}
    with pytest.raises(EvaluationError, match="chưa chấm"):
        judging.scores({Mode.TEXT: {"T": [1, 3]}}, judgments)
    path.write_text("question_id,listing_id,score\nT,1,3\n", encoding="utf-8")
    with pytest.raises(EvaluationError, match="không hợp lệ"):
        judging.read_judgments(path)


def test_sheet_hides_how_listings_were_found(
    corpus, connection, embedder, sample, graph_loaded, graph_driver, tmp_path
):
    graph = GraphSearch(graph_driver, connection)
    service = SearchService(connection, embedder, sample.directory, graph=graph)
    path = tmp_path / "sheet.jsonl"
    count = judging.write_sheet(path, connection, service, [question(query="căn hộ Quận 7")])
    sheet = json.loads(path.read_text(encoding="utf-8"))
    assert sheet.keys() == {"question", "query", "listings"}
    assert count == len(sheet["listings"]) > 0
    assert not {"score", "mode", "rank"} & sheet["listings"][0].keys()

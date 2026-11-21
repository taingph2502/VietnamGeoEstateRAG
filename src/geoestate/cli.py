"""Lệnh `geoestate`."""

import argparse
import sys
from pathlib import Path

import neo4j
import psycopg

from geoestate.config import Settings, get_settings
from geoestate.embedding import Embedder, EmbeddingError
from geoestate.evaluation import judging
from geoestate.evaluation.labels import Corpus
from geoestate.evaluation.questions import EvaluationError, load_questions
from geoestate.evaluation.report import Context, render
from geoestate.evaluation.run import evaluate
from geoestate.graph import open_graph
from geoestate.pipeline.build import build
from geoestate.pipeline.models import PipelineError
from geoestate.pipeline.prepare import prepare
from geoestate.search.rank import Weights
from geoestate.search.service import Mode, open_service


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="geoestate")
    commands = parser.add_subparsers(required=True)

    data = commands.add_parser("data", help="Dữ liệu").add_subparsers(required=True)
    prepare_command = data.add_parser("prepare", help="Chép dữ liệu thô từ dự án cũ")
    prepare_command.add_argument("--source", type=Path, default=Path("references/CS2307"))
    prepare_command.set_defaults(run=_prepare)
    build_command = data.add_parser("build", help="Dựng lại cơ sở dữ liệu")
    build_command.add_argument("--sample", action="store_true", help="Dùng data/sample")
    build_command.set_defaults(run=_build)

    search_command = commands.add_parser("search", help="Tìm tin bằng một câu tiếng Việt")
    search_command.add_argument("query")
    search_command.add_argument("--mode", type=Mode, choices=list(Mode), default=Mode.HYBRID_GRAPH)
    search_command.add_argument("--limit", type=int, default=5)
    search_command.set_defaults(run=_search)

    evaluate_command = commands.add_parser("evaluate", help="Đo chất lượng tìm kiếm")
    evaluate_command.add_argument(
        "--split", choices=["dev", "test"], default="dev", help="test chỉ chạy khi chốt mốc"
    )
    evaluate_command.add_argument("--directory", type=Path, default=Path("evaluation"))
    evaluate_command.set_defaults(run=_evaluate)

    judge_command = commands.add_parser("judge", help="Chấm bổ sung theo evaluation/judging.md")
    judge_command.add_argument(
        "action", choices=["sheet", "report"], help="sheet: xuất bảng chấm; report: tính điểm"
    )
    judge_command.add_argument("--directory", type=Path, default=Path("evaluation"))
    judge_command.set_defaults(run=_judge)
    return parser


def _prepare(arguments: argparse.Namespace, settings: Settings) -> None:
    count = prepare(arguments.source, settings.data_dir / "raw")
    print(f"Đã chép {count} dòng tin vào {settings.data_dir / 'raw'}.")


def _build(arguments: argparse.Namespace, settings: Settings) -> None:
    build(settings, arguments.sample, lambda line: print(line, flush=True))


def _search(arguments: argparse.Namespace, settings: Settings) -> None:
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings) as driver,
    ):
        service = open_service(connection, Embedder(settings), settings.data_dir, driver)
        response = service.search(arguments.query, limit=arguments.limit, mode=arguments.mode)
    print("Hiểu là: " + ("; ".join(c.label for c in response.conditions) or "không có điều kiện"))
    for change in response.relaxations:
        print(f"Đã nới: {change}")
    for note in response.notes:
        print(f"Lưu ý: {note}")
    for component in response.degraded:
        print(f"Đang tắt: {component}")
    for position, result in enumerate(response.results, start=1):
        print(f"\n{position}. {result.listing.title}\n   {result.explanation.text}")
        print(f"   {result.listing.source_url}")
    print(f"\n{len(response.results)} tin, dữ liệu ngày {response.data_date}.")


def _evaluate(arguments: argparse.Namespace, settings: Settings) -> None:
    questions = load_questions(arguments.directory / "queries.json")
    embedder = Embedder(settings)
    weights = Weights()
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings) as driver,
    ):
        input_hash = connection.execute("SELECT input_hash FROM build_info").fetchone()[0]
        service = open_service(connection, embedder, settings.data_dir, driver, weights=weights)
        evaluation = evaluate(
            [q for q in questions if q.split == arguments.split],
            Corpus.load(connection),
            service,
            list(Mode),
        )
    context = Context(
        split=arguments.split,
        data_date=service.data_date,
        input_hash=input_hash,
        embedding_model=embedder.model,
        embedding_version=embedder.version(),
        weights=f"RRF {weights.rrf:g}, mong muốn {weights.preference:g}",
    )
    path = arguments.directory / "reports" / f"{arguments.split}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(evaluation, context), encoding="utf-8", newline="\n")
    print(f"Đã ghi {path}")


def _judge(arguments: argparse.Namespace, settings: Settings) -> None:
    questions = judging.judged_questions(load_questions(arguments.directory / "queries.json"))
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings) as driver,
    ):
        service = open_service(connection, Embedder(settings), settings.data_dir, driver)
        if arguments.action == "sheet":
            path = settings.data_dir / "build" / "judging.jsonl"
            count = judging.write_sheet(path, connection, service, questions)
            print(f"Đã ghi {count} cặp cần chấm vào {path}")
            return
        ranked = judging.ranked_ids(service, questions)
    judgments = judging.read_judgments(arguments.directory / "judgments.csv")
    results = judging.scores(ranked, judgments)
    path = arguments.directory / "reports" / "judgments.md"
    path.write_text(judging.render(questions, results, judgments), encoding="utf-8", newline="\n")
    print(f"Đã ghi {path}")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    arguments = _parser().parse_args()
    try:
        arguments.run(arguments, get_settings())
    except (PipelineError, EmbeddingError, EvaluationError) as error:
        sys.exit(f"Lỗi: {error}")
    except (neo4j.exceptions.DriverError, neo4j.exceptions.Neo4jError) as error:
        sys.exit(f"Lỗi: Neo4j ({error})")
    except psycopg.OperationalError as error:
        sys.exit(f"Lỗi: không kết nối được PostgreSQL ({error})")


if __name__ == "__main__":
    main()

"""Lệnh `geoestate`."""

import argparse
import sys
from pathlib import Path

import psycopg

from geoestate.config import get_settings
from geoestate.embedding import EmbeddingError
from geoestate.pipeline.build import build
from geoestate.pipeline.models import PipelineError
from geoestate.pipeline.prepare import prepare


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="geoestate")
    data = parser.add_subparsers(required=True).add_parser("data", help="Dữ liệu")
    commands = data.add_subparsers(dest="command", required=True)
    prepare_command = commands.add_parser("prepare", help="Chép dữ liệu thô từ dự án cũ")
    prepare_command.add_argument("--source", type=Path, default=Path("references/CS2307"))
    build_command = commands.add_parser("build", help="Dựng lại cơ sở dữ liệu")
    build_command.add_argument("--sample", action="store_true", help="Dùng data/sample")
    return parser


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    arguments = _parser().parse_args()
    settings = get_settings()
    try:
        if arguments.command == "prepare":
            count = prepare(arguments.source, settings.data_dir / "raw")
            print(f"Đã chép {count} dòng tin vào {settings.data_dir / 'raw'}.")
        else:
            build(settings, arguments.sample, lambda line: print(line, flush=True))
    except (PipelineError, EmbeddingError) as error:
        sys.exit(f"Lỗi: {error}")
    except psycopg.OperationalError as error:
        sys.exit(f"Lỗi: không kết nối được PostgreSQL ({error})")


if __name__ == "__main__":
    main()

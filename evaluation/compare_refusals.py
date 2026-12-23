"""So cách hiểu lời từ chối trước và sau khi sửa, từ hai file do `refusals.py` ghi.

uv run python evaluation/compare_refusals.py <file trước> <file sau>
"""

import json
import sys
from collections import Counter
from pathlib import Path

from geoestate.evaluation.metrics import bootstrap_difference, share_interval

OUTCOMES = ("đúng", "bỏ, có báo", "bỏ, không báo", "ngược")


def line(name: str, before: list[bool], after: list[bool]) -> None:
    shown = []
    for values in (before, after):
        low, high = share_interval(sum(values), len(values))
        shown.append(f"{sum(values)}/{len(values)} ({low:.0%} đến {high:.0%})")
    mean, low, high = bootstrap_difference([int(v) for v in after], [int(v) for v in before])
    print(
        f"{name}: trước {shown[0]}, sau {shown[1]}; chênh {mean:+.0%} ({low:+.0%} đến {high:+.0%})"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    before, after = (json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:3])
    if [r["id"] for r in before] != [r["id"] for r in after]:
        raise SystemExit("Hai file không cùng bộ câu hỏi")
    refusals = [[r for r in rows if r["group"] == "refusal"] for rows in (before, after)]
    traps = [[r for r in rows if r["group"] == "no_refusal"] for rows in (before, after)]
    line("Hiểu ngược", *([r["refusal"] == "ngược" for r in rows] for rows in refusals))
    line("Loại đúng", *([r["refusal"] == "đúng" for r in rows] for rows in refusals))
    line("Câu gài mất mong muốn", *([bool(r["lost"]) for r in rows] for rows in traps))
    line("Câu từ chối mất mong muốn khác", *([bool(r["lost"]) for r in rows] for rows in refusals))
    for name, rows in zip(("trước", "sau"), refusals, strict=True):
        counts = Counter(r["refusal"] for r in rows)
        print(f"  {name}:", ", ".join(f"{o} {counts[o]}" for o in OUTCOMES))
        print("    ngược:", " ".join(r["id"] for r in rows if r["refusal"] == "ngược") or "–")
    for name, rows in zip(("trước", "sau"), traps, strict=True):
        print(f"  câu gài {name}, mất:", " ".join(r["id"] for r in rows if r["lost"]) or "–")
    print("  câu gài có báo:", " ".join(r["id"] for r in traps[1] if r["unsure"]) or "–")


if __name__ == "__main__":
    main()

"""So hai báo cáo đo cùng bộ vòng 3: code trước và sau khi sửa.

    uv run python evaluation/compare_round3.py <báo cáo trước> <báo cáo sau>

Mỗi câu được so với chính nó, nên chênh lệch không lẫn độ khó của câu.
Quy tắc nằm trong `round3.md`.
"""

import re
import sys
from pathlib import Path

from geoestate.evaluation.metrics import bootstrap_difference, share_interval
from geoestate.evaluation.questions import load_questions

_SCORE = re.compile(r"^\| (G\d+) \| (\d,\d+) \|", re.MULTILINE)
_ERROR = re.compile(r"^\| (G\d+) \| ([^|]*[^|\d, ][^|]*|–) \| ([^|]*) \|$", re.MULTILINE)


def read(path: str) -> tuple[dict[str, float], dict[str, tuple[str, str]], str]:
    text = Path(path).read_text(encoding="utf-8")
    label_hash = re.search(r"Mã băm nhãn `(\w+)`", text)[1]
    # Bảng mã tin nằm cuối báo cáo và là của chế độ `hybrid_graph`.
    scores = _SCORE.findall(text[text.index("## Mã tin trả về ở chế độ `hybrid_graph`") :])
    errors = _ERROR.findall(text[text.index("| Câu phân tích sai |") : text.index("## Giới hạn")])
    return (
        {i: float(score.replace(",", ".")) for i, score in scores},
        {i: (missing, extra) for i, missing, extra in errors},
        label_hash,
    )


def main() -> None:
    old, new = read(sys.argv[1]), read(sys.argv[2])
    if old[2] != new[2]:
        raise SystemExit("Hai báo cáo dùng nhãn khác nhau")
    questions = load_questions(Path("evaluation/round3.json"))

    pairs = [q for q in questions if q.group == "two_places"]
    before, after = ([scores[q.id] for q in pairs] for scores in (old[0], new[0]))
    mean, low, high = bootstrap_difference(after, before, clusters=[q.wording for q in pairs])
    print(f"two_places, {len(pairs)} câu, nDCG@10 của hybrid_graph")
    print(f"  trước {sum(before) / len(pairs):.3f}, sau {sum(after) / len(pairs):.3f}")
    print(f"  chênh {mean:+.3f} ({low:.3f} đến {high:.3f})")
    changes = [a - b for a, b in zip(after, before, strict=True)]
    print(f"  tăng {sum(c > 0.001 for c in changes)}, giảm {sum(c < -0.001 for c in changes)}")

    for group in ("refusal", "no_refusal"):
        ids = [q.id for q in questions if q.group == group]
        print(f"{group}, {len(ids)} câu")
        for name, (_, errors, _) in (("trước", old), ("sau", new)):
            right = sum(i not in errors for i in ids)
            # Sót điều loại trừ, hoặc loại trừ thứ người hỏi không từ chối.
            reversed_ids = [i for i in ids if "excluded" in " ".join(errors.get(i, ()))]
            low, high = share_interval(right, len(ids))
            print(
                f"  {name}: đúng mọi điều kiện {right}/{len(ids)} ({low:.3f} đến {high:.3f}),"
                f" sai về từ chối {len(reversed_ids)}: {' '.join(reversed_ids) or '–'}"
            )


if __name__ == "__main__":
    main()

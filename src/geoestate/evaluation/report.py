"""Viết báo cáo. Chỉ có số liệu và mã tin, không có nội dung tin."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import combinations

from geoestate.evaluation.metrics import CUTOFF, bootstrap_difference, percentile
from geoestate.evaluation.run import Evaluation, Outcome

_LIMITS = """## Giới hạn

- Nhãn tự động dùng cùng trường dữ liệu với bộ lọc, nên điểm cao chủ yếu cho thấy hệ thống hiểu đúng
  câu hỏi và lấy đúng dữ liệu, không chứng minh người dùng hài lòng.
- Câu nhóm `semantic_intent` hầu như chỉ có nhãn về loại nhà. Điểm của nhóm này không đo được ý
  "yên tĩnh", "thoáng mát"; phần đó cần Claude chấm bổ sung.
- Nhãn quan hệ tính từ tọa độ, là nguồn mà cạnh `NEAR` của đồ thị cũng dùng, nên có lợi cho đồ thị.
- Tiện nghi lấy từ chữ trong tin. Tin không nhắc tới chưa chắc là không có.
- Luật hiểu câu hỏi được viết sau khi đã đọc toàn bộ 150 câu cũ. Độ chính xác phân tích trên các
  câu cũ vì vậy cao hơn so với câu hỏi hoàn toàn mới, kể cả ở tập kiểm tra.
- Không có người thật kiểm chứng.
"""


@dataclass(frozen=True)
class Context:
    """Những gì cần để chạy lại đúng phép đo này."""

    split: str
    data_date: date
    input_hash: str
    embedding_model: str
    embedding_version: str
    weights: str


def _mean(values: Sequence[float | None]) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def _show(value: float | None) -> str:
    return "–" if value is None else f"{value:.3f}".replace(".", ",")


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    align = ["---", *["---:"] * (len(header) - 1)]
    return "\n".join("| " + " | ".join(row) + " |" for row in (header, align, *rows))


def _summary(outcomes: list[Outcome]) -> list[str]:
    times = [o.milliseconds for o in outcomes]
    return [
        _show(_mean([o.satisfied for o in outcomes])),
        _show(_mean([o.ndcg for o in outcomes])),
        _show(_mean([o.mrr for o in outcomes])),
        _show(sum(not o.listing_ids for o in outcomes) / len(outcomes)),
        f"{percentile(times, 0.5):.0f}",
        f"{percentile(times, 0.95):.0f}",
    ]


def render(evaluation: Evaluation, context: Context) -> str:
    modes = list(evaluation.outcomes)
    first = evaluation.outcomes[modes[0]]
    groups = list(dict.fromkeys(o.question.group for o in first))
    wrong = {error.question.id for error in evaluation.parsing_errors}

    sections = [
        f"# Đánh giá tìm kiếm: tập {'phát triển' if context.split == 'dev' else 'kiểm tra'}",
        f"""- Dữ liệu ngày {context.data_date}, mã băm `{context.input_hash[:16]}`
- Embedding `{context.embedding_model}`, phiên bản `{context.embedding_version}`
- Trọng số: {context.weights}
- Mã băm nhãn `{evaluation.label_hash[:16]}`
- {len(first)} câu hỏi; {len(evaluation.without_answer)} câu không có tin đúng nên không tính \
nDCG và MRR{": " + ", ".join(evaluation.without_answer) if evaluation.without_answer else ""}""",
        "## Tổng hợp",
        _table(
            [
                "Chế độ",
                f"Thỏa điều kiện @{CUTOFF}",
                f"nDCG@{CUTOFF}",
                f"MRR@{CUTOFF}",
                "Không kết quả",
                "p50 (ms)",
                "p95 (ms)",
            ],
            [[f"`{mode}`", *_summary(evaluation.outcomes[mode])] for mode in modes],
        ),
        "Tỷ lệ thỏa điều kiện chỉ tính trên các câu có kết quả.",
    ]

    if len(modes) > 1:
        rows = []
        for a, b in combinations(modes, 2):
            pairs = [
                (y.ndcg, x.ndcg)
                for x, y in zip(evaluation.outcomes[a], evaluation.outcomes[b], strict=True)
                if x.ndcg is not None
            ]
            mean, low, high = bootstrap_difference(*zip(*pairs, strict=True))
            rows.append([f"`{b}` − `{a}`", _show(mean), f"{_show(low)} đến {_show(high)}"])
        sections += [
            f"## Chênh lệch nDCG@{CUTOFF}",
            _table(["So sánh", "Chênh trung bình", "Khoảng tin cậy 95%"], rows),
        ]

    rows = []
    for group in groups:
        in_group = [o.question.id for o in first if o.question.group == group]
        scores = [
            _show(_mean([o.ndcg for o in evaluation.outcomes[m] if o.question.group == group]))
            for m in modes
        ]
        right = sum(i not in wrong for i in in_group)
        rows.append([f"`{group}`", str(len(in_group)), *scores, f"{right}/{len(in_group)}"])
    sections += [
        f"## nDCG@{CUTOFF} và phân tích câu hỏi theo nhóm",
        _table(["Nhóm", "Số câu", *(f"`{m}`" for m in modes), "Phân tích đúng"], rows),
        f"Phân tích đúng hoàn toàn {len(first) - len(wrong)}/{len(first)} câu "
        f"({_show(1 - len(wrong) / len(first))}). Một câu chỉ được tính là đúng khi mọi điều kiện "
        "khớp với khai báo.",
    ]
    if evaluation.parsing_errors:
        sections.append(
            _table(
                ["Câu phân tích sai", "Thiếu", "Thừa"],
                [
                    [e.question.id, e.missing or "–", e.unexpected or "–"]
                    for e in evaluation.parsing_errors
                ],
            )
        )
    sections += [
        _LIMITS.strip(),
        f"## Mã tin trả về ở chế độ `{modes[-1]}`",
        _table(
            ["Câu", f"nDCG@{CUTOFF}", "Mã tin"],
            [
                [o.question.id, _show(o.ndcg), " ".join(map(str, o.listing_ids)) or "–"]
                for o in evaluation.outcomes[modes[-1]]
            ],
        ),
    ]
    return "\n\n".join(sections) + "\n"

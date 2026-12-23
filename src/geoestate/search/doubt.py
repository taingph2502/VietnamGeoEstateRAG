"""Tìm những điều hệ thống định coi là muốn, nhưng người dùng có thể đang từ chối.

Các luật trong `understand` chỉ nhận những lời từ chối quen thuộc. Module này không cố hiểu thêm; nó
chỉ hỏi: quanh cụm này có lời phủ định nào chưa giải thích được không? Nếu có thì không dùng cụm đó.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from geoestate.search.wording import DISLIKE, aligned_fold


@dataclass(frozen=True)
class Wish:
    """Cụm chữ đã đọc thành một điều kiện."""

    start: int
    end: int
    is_excluded: bool = False
    is_type: bool = False
    is_near: bool = False
    is_ignored: bool = False  # Người dùng nói không cần


_WHO = r"(?:minh|em|toi|tui|anh|chi|vo|chong|ba me|bo me|gia dinh|ca nha)"
# Dấu hiệu từ chối. Có dấu thì phân biệt được "đừng" với "dùng", "loại" với "loài".
_CUES = re.compile(
    rf"\b(?:không|ko|hông|hổng|đừng|chẳng|chả|chán|trừ|miễn(?!\s+(?:là|sao))"
    rf"|loại(?!\s+(?:nhà|căn|hình|nào|này|gì|\d)))\b|{DISLIKE}+"
    r"|\b(?:thì|nên|là|quá|xin)\s+(?:\w+\s+)?(?:thôi\b|chịu\b(?!\s+(?:được|khó)))"
)
_PLAIN_CUES = re.compile(
    rf"\b(?:khong|ko|dung(?=\s+(?:gan|o|lay|mua|cho|gui|dua))|chang)\b|{DISLIKE}+"
    r"|\b(?:thi|nen|qua|xin)\s+(?:\w+\s+)?thoi\b"
)
# Có chữ phủ định nhưng không phải từ chối.
_NOT = r"(?:khong|ko|chang|cha|hong)"
_HARMLESS = re.compile(
    rf"\b{_NOT}\s+{DISLIKE}+"
    rf"|\b{_NOT}\s+(?:(?:qua\s+|o\s+|cach\s+)?xa|can(?!\s*(?:nha|dau|nhe|a|lam)?\s*$)"
    r"|sao|quan trong|voi|gap|biet|ranh|ro"
    r"|thanh van de|van de|de y|nhat thiet|yeu cau|bat buoc|doi hoi|thay|tim|kiem|ra|gi bang"
    r"|dau bang|dau hon|the thieu|chi|nhung|phai lo|kip|du tien|du|qua|hon|vuot|duoi)\b"
    rf"|\b(?:hay|hoac)\s+{_NOT}\b"
    rf"|(?<!\bthi )\b{_NOT}"  # "có căn hộ nào không?"
    r"(?=(?:\s+(?:ban|a|nhi|vay|shop|em|anh|chi|ad|ta|the|nhe|nha))*\s*$)"
    rf"|^\s*{_NOT}\s+(?:thi|duoc thi|co thi)\b"
    rf"|{DISLIKE}+\s+(?:di\s+)?xa\b"
)
# "không có gara cũng được"; "ở đâu cũng được trừ quận 12" thì vẫn là từ chối.
_NO_MATTER = re.compile(
    rf"(?<!\bdau)(?<!\bnao)(?<!\bgi)\s+(?:thi\s+)?cung\s+(?:duoc|ok|on|{_NOT}\s+(?:sao|van de"
    r"|thanh van de))\b"
)
_VERB = (
    r"(?:lay|mua|thich|nhan|xem|chiu|ham|muon|o|chon|tinh|xet|hop|kham|khoai|me|ung|ua|dam|ve|toi"
    r"|den|can|chap nhan|gioi thieu|goi y|quan tam|phu hop|song|vao|nam|duoc|gan|sat|canh|ke|dinh"
    r"|co nhu cau|hung thu|theo|kham noi|gui|dua|cho|dung|phai|thuoc|nghi|uu tien)"
)
# Chữ không phải tân ngữ: sau chúng, lời từ chối vẫn nói về cụm đứng trước.
_LIGHT = (
    r"(?:duoc|noi|quen|lam|dau|nua|nhe|nha|a|may|gi|toi|den|luon|giup|gium|dum|minh|em|tui|anh|chi"
    r"|voi|cho|ra|vao|nhieu|qua|roi|het|thoi|trong|lua chon|danh sach|ke hoach|tieu chi|gu|cua"
    r"|nhu cau|di|ve|ha|xem|o|bao gio|kia|do|ay|khoi)"
)
_ABOUT_BEFORE = re.compile(rf"\s*(?:{_VERB}\b)?(?:\s*\b{_LIGHT}\b)*\s*$")
_VERB_FIRST = re.compile(rf"\s*{_VERB}\b")
_REASON = re.compile(r"\b(?:vi|de|cho|do|boi|nhu)\b")
_NEW_WISH = re.compile(r"\b(?:nen|vi|de|thi|chi|ma|nhung|tim|kiem|can|muon|chu)\b")
_BARE_REFUSAL = re.compile(
    rf"\s*(?:(?:thi|nen)\s+)?(?:{_WHO}\s+)*(?:xin\s+)?"
    rf"(?:thoi|{DISLIKE}+|(?:{_NOT}|dung)\s+{_VERB})(?:\s*(?:{_LIGHT}\b|{DISLIKE}+))*\s*"
)
_ATTACHED = re.compile(r"\s+(?:(?:o|tai|gan|sat|canh|khu|ben)\s+)*")
_AND = re.compile(r"\s*(?:/|&|va|hoac|hay|voi)\s*(?:(?:gan|sat|canh|o|khu)\s+)?")
_CLAUSE = re.compile(r"[^,.;!?|\n]+")


@dataclass(frozen=True)
class _Cue:
    start: int
    end: int
    is_strong: bool  # Tự nó đã là từ chối: "né", "trừ", "loại", "thì thôi"


def _cues(text: str, low: str, start: int, end: int) -> Iterator[_Cue]:
    pattern = _PLAIN_CUES if text.replace(DISLIKE, "").isascii() else _CUES
    harmless = [(start + m.start(), start + m.end()) for m in _HARMLESS.finditer(low[start:end])]
    for match in pattern.finditer(text.lower(), start, end):
        if not any(a < match.end() and match.start() < b for a, b in harmless):
            weak = re.match(rf"(?:{_NOT}|dung)\b", low[match.start() : match.end()])
            yield _Cue(match.start(), match.end(), weak is None)


def _is_about(low: str, clause_end: int, cue: _Cue, wish: Wish) -> bool:
    """Lời phủ định `cue` có thể đang nhắm vào `wish` không."""
    if cue.start < wish.start:
        between = low[cue.end : wish.start]
        verb = None if cue.is_strong else _VERB_FIRST.match(between)
        if not cue.is_strong and verb is None:
            return False  # "không ngập ở quận 7" là lời tả
        rest = between[verb.end() :] if verb else between
        return len(rest.split()) <= 4 and not _NEW_WISH.search(rest)
    between, tail = low[wish.end : cue.start], low[cue.end : clause_end]
    if _REASON.search(between):
        return False  # "gần bệnh viện vì mẹ không khỏe"
    if not _ABOUT_BEFORE.match(tail):
        # "chung cư mình không mặn mà": động từ lạ nhưng có người đứng ra từ chối.
        return bool(re.search(rf"\b{_WHO}\s*$", between)) and len(tail.split()) <= 2
    return True


def unsure(text: str, wishes: Sequence[Wish]) -> list[Wish]:
    """Các cụm không nên coi là muốn, cũng không đủ chắc để loại.

    Args:
        text: Câu đã qua `standardize`, các con số đã được thay bằng khoảng trắng.
    """
    low = aligned_fold(text)
    found: dict[Wish, None] = {}
    previous: list[Wish] = []
    for clause in _CLAUSE.finditer(text):
        start, end = clause.span()
        inside = sorted(
            (w for w in wishes if start <= w.start and w.end <= end), key=lambda w: w.start
        )
        wanted = [w for w in inside if not w.is_excluded and not w.is_ignored]
        if previous and not inside and _BARE_REFUSAL.fullmatch(low, start, end):
            found[previous[-1]] = None  # "gần trường học ồn lắm, thôi khỏi"
        previous = wanted if inside and inside[-1] in wanted else []

        cues = list(_cues(text, low, start, end))
        if _NO_MATTER.search(low, start, end):
            found |= dict.fromkeys(w for w in inside if w.is_excluded)
            continue
        used = set()
        for wish in inside:
            if (wish.is_excluded or wish.is_ignored) and cues:
                nearest = min(cues, key=lambda c: max(wish.start - c.end, c.start - wish.end))
                used.add(nearest)
                # "không lấy chung cư quận 9": từ chối chung cư, quận 9, hay chỉ chung cư ở đó?
                following = next((w for w in wanted if w.start >= wish.end), None)
                if (
                    wish.is_type
                    and nearest.end <= wish.start
                    and following
                    and _ATTACHED.fullmatch(low, wish.end, following.start)
                ):
                    found |= {wish: None, following: None}
        for cue in cues:
            if cue in used:
                continue
            before = [w for w in wanted if w.end <= cue.start][-1:]
            after = [w for w in wanted if w.start >= cue.end][:1]
            for wish in after + before:
                if _is_about(low, end, cue, wish):
                    found[wish] = None
                    break
    # "biệt thự và shophouse thì mình không màng": nghi một thứ thì nghi cả thứ nối với nó.
    ordered = sorted((w for w in wishes if not w.is_excluded), key=lambda w: w.start)
    for wish, following in zip(reversed(ordered[:-1]), reversed(ordered[1:]), strict=True):
        if following in found and _AND.fullmatch(low, wish.end, following.start):
            found[wish] = None
    return list(found)

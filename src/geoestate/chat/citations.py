"""Lọc câu trả lời đang chảy: chỉ mã tin có thật trong kết quả công cụ mới tới người dùng."""

import re
from collections.abc import Collection

# Đoạn cuối có thể còn dở: một từ, hoặc một cụm trong ngoặc vuông.
_UNFINISHED = re.compile(r"(?:!?\[[^\]\n]{0,200}(?:\]\S*)?|\S+)$")
_LINK = re.compile(r"!?\[([^\]\n]*)\]\([^)\n]*\)")
_URL = re.compile(r"(?:https?://|www\.)\S+")
# Mã tin của nguồn luôn có 8 chữ số. Giá tiền viết có dấu chấm nên không trùng dạng này.
_REFERENCE = re.compile(
    r"\[\s*(?:mã\s+)?tin\b([^\]\n]*)\]|(?<![\d.,])(\d{8})(?!\d|[.,]\d)", re.IGNORECASE
)
_BRACKETS = str.maketrans("【】", "[]")


class CitationFilter:
    """Nhận từng đoạn chữ, trả phần đã chắc chắn, với trích dẫn viết lại thành `[tin:mã]`.

    Đường dẫn cũng bị bỏ: model chỉ được dẫn tới tin bằng mã, và nội dung tin có thể chứa chỉ dẫn
    chèn liên kết lạ.
    """

    def __init__(self, known: Collection[int], asked: Collection[int] = ()):
        """`known` được đọc lại mỗi lần, nên thêm mã vào đó thì có hiệu lực ngay.

        `asked` là các số người dùng tự gõ. Nhắc lại chúng ("không tìm thấy tin 99999999") không
        phải là bịa, nhưng chỉ được viết thành chữ thường, không thành trích dẫn.
        """
        self._known = known
        self._asked = asked
        self._pending = ""
        self.cited: list[int] = []
        self.dropped: list[int] = []

    def feed(self, text: str) -> str:
        self._pending += text.translate(_BRACKETS)
        unfinished = _UNFINISHED.search(self._pending)
        end = unfinished.start() if unfinished else len(self._pending)
        ready, self._pending = self._pending[:end], self._pending[end:]
        return self._clean(ready)

    def flush(self) -> str:
        ready, self._pending = self._pending, ""
        return self._clean(ready)

    def _clean(self, text: str) -> str:
        text = _LINK.sub(self._unlink, text)
        return _REFERENCE.sub(self._cite, _URL.sub("", text))

    @staticmethod
    def _unlink(match: re.Match) -> str:
        label = match[1]
        return f"[{label}]" if re.match(r"\s*(?:mã\s+)?tin\b", label, re.IGNORECASE) else label

    def _cite(self, match: re.Match) -> str:
        numbers = [int(n) for n in re.findall(r"\d+", match[1] if match[2] is None else match[2])]
        if not numbers:
            return match[0]
        kept = []
        for number in numbers:
            if number in self._known:
                kept.append(f"[tin:{number}]")
                if number not in self.cited:
                    self.cited.append(number)
            elif number in self._asked:
                kept.append(str(number))
            else:
                self.dropped.append(number)
        return " ".join(kept)

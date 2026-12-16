"""Soạn bộ câu hỏi vòng 2 `round2.json`, sau khi sửa lỗi tìm thấy ở bộ mở rộng.

    uv run python evaluation/draft_round2.py

Dùng cách lấy tên ngẫu nhiên và luật nhãn của `draft_extended.py`, nhưng mọi khuôn câu, câu viết tay
và tên đều mới. Chỉ đọc bảng tin và code tạo nhãn. Quy tắc nằm trong `round2.md`.
"""

import json
import random
from collections import Counter
from pathlib import Path

import draft_extended as base
import psycopg
from draft_extended import ask, old_ward, place

from geoestate.config import get_settings
from geoestate.evaluation.labels import Corpus, grade
from geoestate.evaluation.questions import Question

SEED = 20261227
base.WARD_NAMES = {*base.WARD_NAMES, "Việt"}  # Phần tên quá ngắn để nhận ra dự án.
MAX_ATTEMPTS = 2000

base.NEAR = [
    "mỗi ngày phải chở con qua {p}, kiếm {t} cho tiện",
    "{t} đi vài phút là tới {p}",
    "{t} mà ra {p} cho lẹ",
    "ai có {t} chỗ {p} không",
    "mình hay ghé {p}, tìm {t} loanh quanh đó",
    "cần mua gấp {t} kế {p}",
    "ưu tiên {t} gần {p}",
    "{t} đầu đường ra {p}",
    "{t} gần {p} càng tốt",
    "cơ quan mình ngay {p}, giờ muốn mua {t}",
    "{t} thuận tiện tới {p}",
    "{t} bước ra là {p}",
    "tìm mua {t}, vị trí gần {p}",
    "{t} phía {p}",
    "{t} không cách {p} bao xa",
    "xung quanh {p} có {t} nào ổn không",
    "{t} vị trí ngay sát {p}",
    "ba mẹ mình ở gần {p}, muốn mua {t} ở gần ông bà",
    "{t} chung quanh {p}",
    "kiếm {t}, miễn sao gần {p} là được",
]
base.TWO_PLACES = [
    "{t} gần {p}, gần {q}",
    "{t} tiện qua lại {p} và {q}",
    "mình hay tới {p}, vợ hay tới {q}, nên mua {t} ở đâu",
    "{t} ở khoảng giữa {p} với {q}",
    "{t} gần {p} mà cũng gần {q}",
    "{t} cách {p} và {q} đều không xa",
    "vừa tiện tới {p} vừa tiện tới {q}, có {t} nào không",
    "{t} gần {p} hoặc {q} đều được, tốt nhất gần cả hai",
    "sáng đi {p}, chiều ghé {q}, cần {t} gần hai chỗ này",
    "{t} quanh khu {p}, {q}",
]
base.DISTANCE = [
    "{t} cách {p} chừng {d} đổ lại",
    "{t} cách {p} chưa tới {d}",
    "{t} cách {p} trong khoảng {d}",
    "tìm {t} trong phạm vi {d} tính từ {p}",
    "{t} đi {p} không quá {d}",
    "lấy {p} làm tâm, bán kính {d}, có {t} nào không",
    "{t} gần {p}, đừng quá {d}",
    "{t} tới {p} dưới {d}",
    "quanh {p} {d} có {t} nào bán không",
    "{t} cách {p} nhiều nhất là {d}",
]
base.IN_PROJECT = [
    "{t} bên {p}",
    "{p}, {t}",
    "ai bán {t} ở {p} không",
    "đang nhắm {p}, có {t} nào không",
    "muốn về {p} ở, tìm {t}",
    "tìm {t}, chỉ xem {p} thôi",
    "{t} nằm trong {p}",
    "cho mình xem mấy {t} của {p}",
    "{t} thuộc dự án {p}",
    "giá {t} ở {p} giờ sao, cho xem vài căn",
]
base.NEAR_PROJECT = [
    "{t} gần chỗ {p}",
    "{t} xung quanh dự án {p}",
    "{t} kế bên {p}",
    "bạn mình ở {p}, mình muốn mua {t} gần đó",
    "{t} cách {p} vài bước chân",
    "{t} gần khu {p}",
    "{t} ở khu vực gần {p}",
    "{t} đối diện dự án {p}",
    "tìm {t} loanh quanh {p}",
    "{t} ngay cạnh dự án {p}",
]
base.SAME_WARD = [
    "{t} cùng phường {p}",
    "{t} ở cùng phường với dự án {p}",
    "{p} thuộc phường nào thì tìm {t} ở phường đó",
    "{t} trong cùng một phường với {p}",
    "{t} chung phường dự án {p}",
    "tìm {t} cùng phường với khu {p}",
    "có {t} nào cùng phường với {p} không",
    "muốn mua {t} cùng phường với {p}",
]
base.STREET = [
    "{t} nằm trên đường {p}",
    "tuyến đường {p} có {t} không",
    "{t} tại đường {p}",
    "{t} ngay đường {p}",
    "ai bán {t} đường {p} không",
    "{t} thuộc đường {p}",
    "cho xem {t} ở {p}, ý là đường {p}",
    "{t} địa chỉ đường {p}",
    "mình muốn ở đường {p}, tìm {t}",
    "{t} khu đường {p}",
]
base.CATEGORY_SHARE = {"metro": 10, "mall": 2, "market": 13, "hospital": 11, "university": 9,
                       "school": 8, "park": 7, "supermarket": 0}  # fmt: skip

A, H, S, V = base.APARTMENT, base.HOUSE, base.STREET_HOUSE, base.VILLA
F, N, T = base.SHOPHOUSE, base.ANY_HOUSE, base.TOWNHOUSE
HANDWRITTEN = {
    "hard_number": [
        ask("căn hộ tầm ba tỷ mấy đổ xuống, tối đa 4 tỷ", A, price=[None, 4]),
        ask("nhà riêng kịch trần 9 tỷ", H, price=[None, 9]),
        ask("chung cư 2PN giá mềm dưới 2 tỷ 7", A, price=[None, 2.7], bed=2),
        ask("nhà riêng đâu đó 6 tỷ", H, about=6),
        ask("tiền mình chỉ có 3 tỷ thôi, mua căn hộ nào được", A, price=[None, 3]),
        ask("vay thêm nữa là được 5 tỷ, tìm căn hộ 2 phòng ngủ trong tầm đó", A, about=5, bed=2),
        ask("nhà riêng giá từ 5 tỷ đến dưới 8 tỷ", H, price=[5, 8]),
        ask("căn hộ 2 tỷ 5 đến 3 tỷ", A, price=[2.5, 3]),
        ask("biệt thự hơn 20 tỷ", V, price=[20, None]),
        ask("nhà mặt tiền không quá hai mươi lăm tỷ", S, price=[None, 25]),
        ask("căn hộ ba phòng ngủ, tối đa sáu tỷ", A, price=[None, 6], bed=3),
        ask("nhà riêng từ 4 phòng ngủ đổ lên, dưới 10 tỷ", H,
            price=[None, 10], bed=[4, None]),
        ask("chung cư rộng cỡ 100 mét vuông đổ lên", A, area=[100, None]),
        ask("căn hộ nhỏ thôi, dưới 45m2", A, area=[None, 45]),
        ask("nhà riêng 50m2 tới 80m2, dưới 9 tỷ", H, price=[None, 9], area=[50, 80]),
        ask("căn hộ từ 60 đến 75 m2, 2 phòng ngủ", A, area=[60, 75], bed=2),
        ask("nhà riêng đất trên 120m2", H, area=[120, None]),
        ask("chung cư 1 phòng ngủ hoặc 2 phòng ngủ, dưới 3 tỷ", A, price=[None, 3], bed=[1, 2]),
        ask("căn hộ 3 ngủ 2 tắm", A, bed=3, bath=[2, None]),
        ask("nhà riêng 4 phòng ngủ 4 toilet dưới 12 tỷ", H,
            price=[None, 12], bed=4, bath=[4, None]),
        ask("nhà riêng 3 tỷ mấy", H, price=[3, 4]),
        ask("can ho duoi 3ty8, 2 phong ngu", A, price=[None, 3.8], bed=2),
        ask("nha rieng tu 6 toi 9 ty", H, price=[6, 9]),
        ask("chung cư giá max 2.8 tỷ", A, price=[None, 2.8]),
        ask("nhà riêng 7 tỷ quay đầu", H, price=[None, 7]),
        ask("căn hộ chưa đến 2 tỷ", A, price=[None, 2]),
        ask("nhà riêng tối thiểu 3 phòng ngủ, tối thiểu 3 phòng tắm, dưới 9 tỷ", H,
            price=[None, 9], bed=[3, None], bath=[3, None]),
        ask("shophouse khoảng mười tỷ", F, about=10),
        ask("nhà riêng 1900 triệu tới 4 tỷ", H, price=[1.9, 4]),
        ask("nhà mặt phố ngân sách mười lăm tỷ", S, price=[None, 15]),
    ],
    "hard_place": [
        ask("chung cư quận 7 với quận 8", A, at=place("Quận 7", "Quận 8")),
        ask("nhà riêng khu Bình Thạnh dưới 8 tỷ", H, price=[None, 8], at=place("Bình Thạnh")),
        ask("quận 10 có nhà riêng nào dưới 9 tỷ không", H,
            price=[None, 9], at=place("Quận 10")),
        ask("nhà riêng Q.Tân Phú", H, at=["Quận Tân Phú"]),
        ask("căn hộ q.2 2pn", A, bed=2, at=place("Quận 2")),
        ask("nhà riêng quận mười hai dưới 6 tỷ", H, price=[None, 6], at=place("Quận 12")),
        ask("mua nhà riêng ở Phú Nhuận hoặc Tân Bình", H, at=place("Phú Nhuận", "Tân Bình")),
        ask("nhà riêng bên Nhà Bè dưới 6 tỷ", H, price=[None, 6], at=place("Nhà Bè")),
        ask("căn hộ Thuận An, Bình Dương", A, at=["Thành phố Thuận An", "Phường Thuận An"]),
        ask("nhà phường Hiệp Bình", N, at=place("Hiệp Bình")),
        ask("can ho quan 4 duoi 4 ty", A, price=[None, 4], at=place("Quận 4")),
        ask("nha rieng binh tan duoi 6 ty", H, price=[None, 6], at=place("Bình Tân")),
        ask("nhà riêng quận 1 hay quận 3 gì cũng được", H, at=place("Quận 1", "Quận 3")),
        ask("chung cư phường An Khánh dưới 10 tỷ", A, price=[None, 10], at=place("An Khánh")),
        ask("sống ở Gò Vấp quen rồi, tìm nhà riêng dưới 7 tỷ", H,
            price=[None, 7], at=place("Gò Vấp")),
        ask("nhà riêng P. Tân Hưng", H, at=place("Tân Hưng")),
        ask("nhà ở Linh Đông dưới 8 tỷ", N, price=[None, 8], at=old_ward("Linh Đông")),
        ask("căn hộ Bình Hưng dưới 4 tỷ", A, price=[None, 4], at=place("Bình Hưng")),
        ask("chung cư quận 6 hoặc quận 11", A, at=place("Quận 6", "Quận 11")),
        ask("nhà phường Bình Trưng dưới 10 tỷ", N, price=[None, 10], at=place("Bình Trưng")),
        ask("nhà riêng quận 5 dưới 15 tỷ", H, price=[None, 15], at=place("Quận 5")),
        ask("Q9 nhà riêng dưới 5 tỷ", H, price=[None, 5], at=place("Quận 9")),
        ask("nhà riêng quận tư", H, at=place("Quận 4")),
        ask("căn hộ thành phố Dĩ An 2PN", A, bed=2, at=["Thành phố Dĩ An"]),
        ask("nhà riêng xã Nhà Bè dưới 5 tỷ", H, price=[None, 5], at=["Xã Nhà Bè"]),
    ],
    "hard_negation": [
        ask("nhà riêng quận 12, đừng gần bệnh viện", H,
            at=place("Quận 12"), no_near=["hospital"]),
        ask("căn hộ dưới 3 tỷ, ngoài Dĩ An ra thì đâu cũng được", A,
            price=[None, 3], no_at=place("Dĩ An")),
        ask("nhà riêng Tân Bình, không muốn dính tới chợ búa", H,
            at=place("Tân Bình"), no_near=["market"]),
        ask("mua nhà dưới 10 tỷ ở quận 7, chung cư thì mình không xem", N,
            price=[None, 10], at=place("Quận 7"), no_types=A),
        ask("căn hộ quận 7 dưới 6 tỷ, tránh xa chợ giùm mình", A,
            price=[None, 6], at=place("Quận 7"), no_near=["market"]),
        ask("nhà riêng dưới 6 tỷ, quận nào cũng được nhưng không phải quận 12 và quận 9", H,
            price=[None, 6], no_at=place("Quận 12", "Quận 9")),
        ask("nhà ở quận 2 dưới 15 tỷ, không tính shophouse", N,
            price=[None, 15], at=place("Quận 2"), no_types=F),
        ask("nhà Gò Vấp dưới 9 tỷ, bỏ mấy căn mặt tiền", N,
            price=[None, 9], at=place("Gò Vấp"), no_types=S),
        ask("căn hộ 2PN dưới 5 tỷ, không lấy Vinhomes Grand Park", A,
            price=[None, 5], bed=2, no_projects=["Vinhomes Grand Park"]),
        ask("nhà riêng Bình Thạnh, gần trường học mà không gần chợ", H,
            at=place("Bình Thạnh"), near=["school"], no_near=["market"]),
        ask("nhà riêng quận 8, không nằm sát trạm xe buýt", H,
            at=place("Quận 8"), no_near=["bus_stop"]),
        ask("nhà quận 9 dưới 12 tỷ nhưng không mua biệt thự", N,
            price=[None, 12], at=place("Quận 9"), no_types=V),
        ask("căn hộ dưới 4 tỷ, quận 9 thì không", A, price=[None, 4], no_at=place("Quận 9")),
        ask("can ho duoi 4 ty khong o quan 9", A, price=[None, 4], no_at=place("Quận 9")),
        ask("nhà riêng Phú Nhuận, ghét ở gần chợ vì ồn", H,
            at=place("Phú Nhuận"), no_near=["market"]),
        ask("căn hộ quận 7, metro gần hay không không quan trọng", A, at=place("Quận 7")),
        ask("nhà riêng quận 12 dưới 7 tỷ, gần chợ quá thì thôi", H,
            price=[None, 7], at=place("Quận 12"), no_near=["market"]),
        ask("tất cả nhà ở quận 3 dưới 20 tỷ trừ nhà mặt phố", N,
            price=[None, 20], at=place("Quận 3"), no_types=S),
        ask("chung cư Bình Tân, không cần hồ bơi", A, at=place("Bình Tân")),
        ask("nhà riêng dưới 5 tỷ, miễn không phải Bình Tân", H,
            price=[None, 5], no_at=place("Bình Tân")),
    ],
    "hard_combo": [
        ask("con sắp vào lớp 1, tìm nhà riêng gần trường học, Gò Vấp, dưới 8 tỷ", H,
            price=[None, 8], at=place("Gò Vấp"), near=["school"]),
        ask("căn hộ quận 2 có hồ bơi, 3 phòng ngủ, dưới 15 tỷ", A,
            price=[None, 15], bed=3, at=place("Quận 2"), features=["pool"]),
        ask("nhà riêng Bình Tân có chỗ đậu xe hơi, dưới 9 tỷ", H,
            price=[None, 9], at=place("Bình Tân"), features=["parking"]),
        ask("chung cư quận 7 có phòng gym, gần trung tâm thương mại", A,
            at=place("Quận 7"), near=["mall"], features=["gym"]),
        ask("căn hộ Quận 9 đầy đủ nội thất, 2PN, tầm 3 tỷ", A,
            about=3, bed=2, at=place("Quận 9"), furnished=True),
        ask("nhà riêng Quận 12 sổ hồng đầy đủ, 3 phòng ngủ, dưới 6 tỷ", H,
            price=[None, 6], bed=3, at=place("Quận 12"), legal=["deed"]),
        ask("biệt thự quận 7 có sân vườn, trên 150m2", V,
            area=[150, None], at=place("Quận 7"), features=["garden"]),
        ask("căn hộ có ban công ở Tân Phú dưới 4 tỷ rưỡi", A,
            price=[None, 4.5], at=place("Tân Phú"), features=["balcony"]),
        ask("nhà mặt tiền quận 10 trên 60m2, dưới 40 tỷ", S,
            price=[None, 40], area=[60, None], at=place("Quận 10")),
        ask("người già ở nên cần nhà gần bệnh viện, quận 5 hoặc quận 10, có thang máy", N,
            at=place("Quận 5", "Quận 10"), near=["hospital"], features=["elevator"]),
        ask("căn hộ gần metro, 2 phòng ngủ, dưới 5 tỷ, có hồ bơi", A,
            price=[None, 5], bed=2, near=["metro"], features=["pool"]),
        ask("căn hộ view sông Bình Thạnh dưới 12 tỷ", A,
            price=[None, 12], at=place("Bình Thạnh"), features=["river_view"]),
        ask("nhà riêng có sân thượng, Tân Bình, 4 phòng ngủ trở lên", H,
            bed=[4, None], at=place("Tân Bình"), features=["terrace"]),
        ask("nhà phố quận 7 khoảng 12 tỷ, gần trường học", T,
            about=12, at=place("Quận 7"), near=["school"]),
        ask("căn hộ cho sinh viên, gần trường đại học, dưới 2 tỷ rưỡi", A,
            price=[None, 2.5], near=["university"]),
        ask("shophouse quận 9 dưới 20 tỷ, gần công viên", F,
            price=[None, 20], at=place("Quận 9"), near=["park"]),
        ask("nhà riêng 2 đến 3 phòng ngủ, Nhà Bè, dưới 6 tỷ, có gara", H,
            price=[None, 6], bed=[2, 3], at=place("Nhà Bè"), features=["garage"]),
        ask("chung cư quận 8 gần siêu thị, 2PN 2WC, dưới 3 tỷ", A,
            price=[None, 3], bed=2, bath=[2, None], at=place("Quận 8"), near=["supermarket"]),
        ask("can ho quan 7 co ho boi, 2 phong ngu, duoi 5 ty", A,
            price=[None, 5], bed=2, at=place("Quận 7"), features=["pool"]),
        ask("nhà riêng Phú Nhuận dưới 10 tỷ, gần công viên và trường học", H,
            price=[None, 10], at=place("Phú Nhuận"), near=["park", "school"]),
        ask("vợ chồng mới cưới có 2 tỷ 8, muốn căn hộ 2 phòng ngủ ở quận 9", A,
            price=[None, 2.8], bed=2, at=place("Quận 9")),
        ask("căn hộ quận 4 view thành phố, dưới 7 tỷ", A,
            price=[None, 7], at=place("Quận 4"), features=["city_view"]),
        ask("nhà riêng quận 3 gần chợ, dưới 12 tỷ, từ 3 phòng ngủ", H,
            price=[None, 12], bed=[3, None], at=place("Quận 3"), near=["market"]),
        ask("căn hộ Dĩ An có hồ bơi, dưới 2 tỷ", A,
            price=[None, 2], at=place("Dĩ An"), features=["pool"]),
        ask("nhà Tân Phú sổ hồng riêng, diện tích từ 60m2, tầm 9 tỷ", N,
            about=9, area=[60, None], at=place("Tân Phú"), legal=["deed"]),
    ],
}  # fmt: skip


class Drafter(base.Drafter):
    def __init__(self, corpus: Corpus):
        super().__init__(corpus)
        self.random = random.Random(SEED)
        for question in json.loads(Path("evaluation/extended.json").read_text(encoding="utf-8")):
            for target in question.get("targets", ()):
                for value in target.values():
                    names = value if isinstance(value, list) else [value]
                    self.known |= {
                        n for n in names if isinstance(n, str) and not n.startswith("metro:")
                    }

    def say_place(self, category: str, name: str) -> str:
        said = super().say_place(category, name)
        # Người gõ nhanh hay viết tắt và bỏ tên thành phố.
        if self.random.random() < 0.5:
            said = said.replace(" Thành phố Hồ Chí Minh", "")
        if self.random.random() < 0.2:
            said = said.replace("đại học ", "ĐH ").replace("Đại học ", "ĐH ")
            said = said.replace("bệnh viện ", "BV ")
        return said

    def fill(self, group: str, count: int, attempt) -> None:
        start = len(self.questions)
        for _ in range(MAX_ATTEMPTS):
            if len(self.questions) - start == count:
                return
            attempt(group)
        raise RuntimeError(f"Hết tên mới cho {group}: {len(self.questions) - start}/{count}")


def main() -> None:
    with psycopg.connect(get_settings().postgres_dsn) as connection:
        corpus = Corpus.load(connection)
    drafter = Drafter(corpus)
    drafter.draft()
    questions = drafter.questions + [
        {"group": group, **item, "wording": f"{group}:{number}"}
        for group, items in HANDWRITTEN.items()
        for number, item in enumerate(items)
    ]
    print(dict(Counter(q["group"] for q in questions)))
    lines, counts = [], []
    for number, item in enumerate(questions, start=1):
        item = {"id": f"F{number:03}", "group": item.pop("group"), "split": "round2", **item}
        found = grade(Question(**item), corpus)
        counts.append(len(found))
        if not found:
            print("Không có tin đúng:", item["id"], item["query"])
        lines.append("  " + json.dumps(item, ensure_ascii=False))
    Path("evaluation/round2.json").write_text(
        "[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8", newline="\n"
    )
    print(len(lines), "câu; số tin đúng ít nhất", min(counts), "; bị loại", dict(drafter.rejected))


if __name__ == "__main__":
    main()

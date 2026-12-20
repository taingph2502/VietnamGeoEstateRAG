"""Soạn bộ câu hỏi vòng 3 `round3.json`: câu gần hai nơi và câu có lời từ chối.

    uv run python evaluation/draft_round3.py

Dùng cách lấy tên ngẫu nhiên và luật nhãn của `draft_extended.py`, nhưng khuôn câu, câu viết tay và
tên đều mới. Chỉ đọc bảng tin và code tạo nhãn. Quy tắc nằm trong `round3.md`.
"""

import json
import random
from collections import Counter
from pathlib import Path

import draft_extended as base
import draft_round2 as round2
import psycopg
from draft_extended import ask, place

from geoestate.config import get_settings
from geoestate.evaluation.labels import Corpus, grade
from geoestate.evaluation.questions import Question

SEED = 20261228

base.TWO_PLACES = [
    "{t} gần cả {p} lẫn {q}",
    "{t} vừa gần {p} vừa gần {q}",
    "mình làm ở {p}, chồng làm ở {q}, tìm {t} tiện cho cả hai",
    "{t} nằm giữa {p} và {q}",
    "có {t} nào gần {p} và gần luôn {q} không",
    "{t} đi {p} hay {q} đều gần",
    "cần {t}, gần {p} với {q} càng tốt",
    "con mình hay tới {p}, mình làm gần {q}, nên muốn mua {t}",
    "{t} ở gần {p}, đồng thời không xa {q}",
    "tìm {t} quanh {p} và {q}",
    "{t} sát {p}, tiện ra {q}",
    "nhà nội ở gần {p}, nhà ngoại ở gần {q}, kiếm {t} ở giữa",
    "{t} thuận đường tới {p} lẫn {q}",
    "muốn mua {t} mà gần {p}, gần cả {q} nữa",
    "{t} cạnh {p}, cũng gần {q}",
    "{t} khu vực {p} và {q}",
    "gần {p} và {q} có {t} nào đang bán không",
    "{t} lân cận {p}, {q}",
    "hai vợ chồng một người làm ở {p}, một người làm ở {q}, tìm {t}",
    "{t} đi bộ hay chạy xe tới {p} và {q} đều nhanh",
]

A, H, S, V = base.APARTMENT, base.HOUSE, base.STREET_HOUSE, base.VILLA
F, N = base.SHOPHOUSE, base.ANY_HOUSE
GRAND = ["Vinhomes Grand Park"]
HANDWRITTEN = {
    # Có một thứ bị từ chối.
    "refusal": [
        ask("nhà Tân Bình dưới 12 tỷ, chung cư thì gia đình mình không ở", N,
            price=[None, 12], at=place("Tân Bình"), no_types=A),
        ask("mình không ở chung cư đâu, tìm nhà quận 8 dưới 7 tỷ", N,
            price=[None, 7], at=place("Quận 8"), no_types=A),
        ask("tìm nhà Gò Vấp dưới 10 tỷ, chung cư xin đừng giới thiệu", N,
            price=[None, 10], at=place("Gò Vấp"), no_types=A),
        ask("nhà quận 12, chung cư không nằm trong lựa chọn của mình", N,
            at=place("Quận 12"), no_types=A),
        ask("nhà Bình Tân dưới 8 tỷ, đừng gửi chung cư cho mình", N,
            price=[None, 8], at=place("Bình Tân"), no_types=A),
        ask("chung cư mình ở chán rồi, giờ tìm nhà Tân Phú dưới 9 tỷ", N,
            price=[None, 9], at=place("Tân Phú"), no_types=A),
        ask("chỉ mua nhà, không mua chung cư, quận 9 dưới 8 tỷ", N,
            price=[None, 8], at=place("Quận 9"), no_types=A),
        ask("nhà Phú Nhuận dưới 15 tỷ, căn hộ thì không xét", N,
            price=[None, 15], at=place("Phú Nhuận"), no_types=A),
        ask("nhà quận 2, căn hộ chung cư thì bỏ qua giúp em", N,
            at=place("Quận 2"), no_types=A),
        ask("nhà dưới 7 tỷ ở Thủ Đức, miễn không phải chung cư", N,
            price=[None, 7], at=place("Thủ Đức"), no_types=A),
        ask("nhà quận 7 dưới 20 tỷ, biệt thự thì mình không có nhu cầu", N,
            price=[None, 20], at=place("Quận 7"), no_types=V),
        ask("nhà quận 9 dưới 15 tỷ, mình không tìm biệt thự", N,
            price=[None, 15], at=place("Quận 9"), no_types=V),
        ask("nhà Nhà Bè, loại biệt thự ra giúp mình", N, at=place("Nhà Bè"), no_types=V),
        ask("nhà quận 2 dưới 25 tỷ, biệt thự to quá mình không cần", N,
            price=[None, 25], at=place("Quận 2"), no_types=V),
        ask("nhà quận 9, shophouse thì không nhé", N, at=place("Quận 9"), no_types=F),
        ask("mua nhà để ở nên không lấy shophouse, quận 7 dưới 18 tỷ", N,
            price=[None, 18], at=place("Quận 7"), no_types=F),
        ask("nhà quận 2, đừng cho mình xem shophouse", N, at=place("Quận 2"), no_types=F),
        ask("nhà Bình Thạnh dưới 12 tỷ, nhà mặt tiền thì thôi khỏi", N,
            price=[None, 12], at=place("Bình Thạnh"), no_types=S),
        ask("nhà quận 10, mình không khoái nhà mặt phố", N, at=place("Quận 10"), no_types=S),
        ask("nhà Tân Bình dưới 15 tỷ, nhà mặt tiền ồn nên mình không thích", N,
            price=[None, 15], at=place("Tân Bình"), no_types=S),
        ask("nhà Gò Vấp dưới 8 tỷ, nhà mặt phố mình không lấy đâu nha", N,
            price=[None, 8], at=place("Gò Vấp"), no_types=S),
        ask("nhà quận 3, tránh giùm mình nhà mặt tiền", N, at=place("Quận 3"), no_types=S),
        ask("nhà quận 9 dưới 20 tỷ, không lấy biệt thự hay shophouse", N,
            price=[None, 20], at=place("Quận 9"), no_types=V + F),
        ask("nhà quận 7, biệt thự và shophouse thì mình không quan tâm", N,
            at=place("Quận 7"), no_types=V + F),
        ask("nha quan 12 duoi 7 ty, chung cu thi thoi", N,
            price=[None, 7], at=place("Quận 12"), no_types=A),
        ask("nha go vap, minh khong thich nha mat tien", N, at=place("Gò Vấp"), no_types=S),
        ask("nhà riêng quận 8, ở cạnh chợ thì mình chịu", H,
            at=place("Quận 8"), no_near=["market"]),
        ask("nhà riêng Tân Phú dưới 9 tỷ, gần chợ là mình không mua", H,
            price=[None, 9], at=place("Tân Phú"), no_near=["market"]),
        ask("nhà riêng Bình Tân, căn nào sát chợ thì bỏ qua", H,
            at=place("Bình Tân"), no_near=["market"]),
        ask("căn hộ quận 7, mình không thích sống gần chợ", A,
            at=place("Quận 7"), no_near=["market"]),
        ask("căn hộ quận 9 dưới 4 tỷ, gần chợ thì xin thôi", A,
            price=[None, 4], at=place("Quận 9"), no_near=["market"]),
        ask("nhà riêng Gò Vấp dưới 9 tỷ, gần chợ ồn ào quá mình không ở được", H,
            price=[None, 9], at=place("Gò Vấp"), no_near=["market"]),
        ask("nhà riêng quận 12, không chấp nhận gần chợ", H,
            at=place("Quận 12"), no_near=["market"]),
        ask("nhà riêng Phú Nhuận, tuyệt đối không gần chợ", H,
            at=place("Phú Nhuận"), no_near=["market"]),
        ask("nhà riêng Tân Bình dưới 10 tỷ, vợ mình không chịu ở gần chợ", H,
            price=[None, 10], at=place("Tân Bình"), no_near=["market"]),
        ask("nhà riêng Bình Thạnh dưới 9 tỷ, đừng có kế bên chợ", H,
            price=[None, 9], at=place("Bình Thạnh"), no_near=["market"]),
        ask("nhà riêng Thủ Đức, chỗ nào gần chợ thì loại", H,
            at=place("Thủ Đức"), no_near=["market"]),
        ask("nhà riêng quận 12, gần bệnh viện là mình ngại", H,
            at=place("Quận 12"), no_near=["hospital"]),
        ask("nhà riêng dưới 7 tỷ, ba mẹ mình kiêng ở gần bệnh viện", H,
            price=[None, 7], no_near=["hospital"]),
        ask("căn hộ dưới 3 tỷ, gần bệnh viện thì mình không ưng", A,
            price=[None, 3], no_near=["hospital"]),
        ask("nhà riêng quận 9, sát bệnh viện thì không được", H,
            at=place("Quận 9"), no_near=["hospital"]),
        ask("nhà riêng Tân Phú, trạm xe buýt ngay trước cửa thì thôi", H,
            at=place("Tân Phú"), no_near=["bus_stop"]),
        ask("nhà riêng quận 7, không muốn ngay trạm xe buýt", H,
            at=place("Quận 7"), no_near=["bus_stop"]),
        ask("nhà riêng Bình Tân dưới 6 tỷ, gần trạm xe buýt quá mình không thích", H,
            price=[None, 6], at=place("Bình Tân"), no_near=["bus_stop"]),
        ask("nhà riêng quận 12, gần trường học ồn lắm, thôi khỏi", H,
            at=place("Quận 12"), no_near=["school"]),
        ask("căn hộ dưới 5 tỷ, gần metro ồn nên mình không lấy", A,
            price=[None, 5], no_near=["metro"]),
        ask("nhà riêng quận 12 dưới 8 tỷ, không gần chợ, không gần bệnh viện", H,
            price=[None, 8], at=place("Quận 12"), no_near=["market", "hospital"]),
        ask("nhà riêng quận 9, chợ hay trạm xe buýt đều đừng gần", H,
            at=place("Quận 9"), no_near=["market", "bus_stop"]),
        ask("nhà riêng quận 9 dưới 9 tỷ, gần chợ hoặc bệnh viện thì mình không mua", H,
            price=[None, 9], at=place("Quận 9"), no_near=["market", "hospital"]),
        ask("nha rieng quan 8, gan cho thi minh khong lay", H,
            at=place("Quận 8"), no_near=["market"]),
        ask("can ho quan 7 duoi 5 ty, dung gan benh vien", A,
            price=[None, 5], at=place("Quận 7"), no_near=["hospital"]),
        ask("căn hộ quận 8, càng xa chợ càng tốt", A, at=place("Quận 8"), no_near=["market"]),
        ask("căn hộ dưới 3 tỷ, Dĩ An thì mình không về", A,
            price=[None, 3], no_at=place("Dĩ An")),
        ask("căn hộ dưới 3 tỷ, mình không muốn ở Dĩ An", A,
            price=[None, 3], no_at=place("Dĩ An")),
        ask("căn hộ dưới 4 tỷ, quận 9 xa trung tâm quá nên thôi", A,
            price=[None, 4], no_at=place("Quận 9")),
        ask("nhà riêng dưới 6 tỷ, quận 12 thì không xem", H,
            price=[None, 6], no_at=place("Quận 12")),
        ask("nhà riêng dưới 7 tỷ, chỗ nào cũng được miễn đừng ở Bình Tân", H,
            price=[None, 7], no_at=place("Bình Tân")),
        ask("nhà riêng dưới 5 tỷ, Bình Chánh với Hóc Môn thì mình không ở", H,
            price=[None, 5], no_at=place("Bình Chánh", "Hóc Môn")),
        ask("căn hộ dưới 4 tỷ, loại quận 9 giùm mình", A,
            price=[None, 4], no_at=place("Quận 9")),
        ask("căn hộ 2PN dưới 4 tỷ, quận 8 mình không thích lắm", A,
            price=[None, 4], bed=2, no_at=place("Quận 8")),
        ask("nhà riêng dưới 8 tỷ, đừng giới thiệu quận 12 nữa", H,
            price=[None, 8], no_at=place("Quận 12")),
        ask("nhà riêng dưới 6 tỷ, không phải quận 12 cũng không phải Bình Tân", H,
            price=[None, 6], no_at=place("Quận 12", "Bình Tân")),
        ask("nhà riêng dưới 6 tỷ, chỉ trừ mỗi Hóc Môn", H,
            price=[None, 6], no_at=place("Hóc Môn")),
        ask("can ho duoi 3 ty, di an thi thoi", A, price=[None, 3], no_at=place("Dĩ An")),
        ask("căn hộ quận 9 dưới 4 tỷ, Vinhomes Grand Park thì mình không mua", A,
            price=[None, 4], at=place("Quận 9"), no_projects=GRAND),
        ask("căn hộ quận 9, Vinhomes Grand Park ở xa quá nên bỏ", A,
            at=place("Quận 9"), no_projects=GRAND),
        ask("căn hộ quận 9 dưới 5 tỷ, trừ Vinhomes Grand Park ra", A,
            price=[None, 5], at=place("Quận 9"), no_projects=GRAND),
        ask("căn hộ 2PN quận 9, mình không thích Vinhomes Grand Park", A,
            bed=2, at=place("Quận 9"), no_projects=GRAND),
        ask("căn hộ quận 9, dự án nào cũng được ngoài Vinhomes Grand Park", A,
            at=place("Quận 9"), no_projects=GRAND),
    ],
    # Có chữ phủ định hay lời chê, nhưng không từ chối thứ đứng cạnh nó.
    "no_refusal": [
        ask("nhà riêng quận 12, gần trường học thì mình không cần đâu", H, at=place("Quận 12")),
        ask("nhà riêng quận 8 gần chợ, xa hơn chút cũng không sao", H,
            at=place("Quận 8"), near=["market"]),
        ask("căn hộ quận 7 gần trường học, mắc quá thì thôi", A,
            at=place("Quận 7"), near=["school"]),
        ask("nhà riêng Gò Vấp gần chợ, không có gara cũng được", H,
            at=place("Gò Vấp"), near=["market"]),
        ask("không biết quận 7 có căn hộ nào dưới 4 tỷ không", A,
            price=[None, 4], at=place("Quận 7")),
        ask("căn hộ Bình Thạnh gần metro có được không", A,
            at=place("Bình Thạnh"), near=["metro"]),
        ask("nhà riêng Tân Phú gần trường học, không cần mới", H,
            at=place("Tân Phú"), near=["school"]),
        ask("mình không rành quận 2, tìm giúp căn hộ dưới 6 tỷ ở đó", A,
            price=[None, 6], at=place("Quận 2")),
        ask("căn hộ quận 9 không quá xa metro", A, at=place("Quận 9"), near=["metro"]),
        ask("nhà riêng quận 12 gần bệnh viện vì ba mình yếu, không đi xa được", H,
            at=place("Quận 12"), near=["hospital"]),
        ask("sao tìm hoài không thấy căn hộ quận 4 dưới 5 tỷ vậy", A,
            price=[None, 5], at=place("Quận 4")),
        ask("chung cư quận 8 dưới 3 tỷ, cũ cũng không thành vấn đề", A,
            price=[None, 3], at=place("Quận 8")),
        ask("nhà riêng Bình Tân, không gần chợ thì cũng chẳng sao", H, at=place("Bình Tân")),
        ask("căn hộ quận 7, hồ bơi có hay không mình không để ý", A, at=place("Quận 7")),
        ask("căn hộ Tân Phú, phòng gym thì mình không cần", A, at=place("Tân Phú")),
        ask("nhà riêng Tân Bình gần công viên, không thì gần trường học", H,
            at=place("Tân Bình"), near=["park", "school"]),
        ask("mình ngại đi xa nên muốn căn hộ gần metro, dưới 5 tỷ", A,
            price=[None, 5], near=["metro"]),
        ask("không gì bằng nhà gần chợ, tìm nhà riêng quận 8", H,
            at=place("Quận 8"), near=["market"]),
        ask("mình sợ kẹt xe, tìm căn hộ quận 7 dưới 5 tỷ", A,
            price=[None, 5], at=place("Quận 7")),
        ask("nhà riêng quận 12 dưới 6 tỷ, không vội", H, price=[None, 6], at=place("Quận 12")),
        ask("bỏ tiền mua căn hộ quận 9 giờ dưới 3 tỷ có không", A,
            price=[None, 3], at=place("Quận 9")),
        ask("nhà riêng Gò Vấp dưới 7 tỷ, không qua môi giới", H,
            price=[None, 7], at=place("Gò Vấp")),
        ask("chán thuê nhà rồi, muốn mua căn hộ Tân Phú dưới 4 tỷ", A,
            price=[None, 4], at=place("Tân Phú")),
        ask("căn hộ Bình Thạnh dưới 6 tỷ, không ngại gần chợ", A,
            price=[None, 6], at=place("Bình Thạnh")),
        ask("căn hộ quận 2 gần trường học, đừng cao hơn 8 tỷ", A,
            price=[None, 8], at=place("Quận 2"), near=["school"]),
        ask("quận 7 thì tốt nhất, không thì quận 8, căn hộ dưới 4 tỷ", A,
            price=[None, 4], at=place("Quận 7", "Quận 8")),
        ask("nhà riêng quận 9 gần chợ, chứ đi chợ xa mình không chịu được", H,
            at=place("Quận 9"), near=["market"]),
        ask("không cần đẹp, chỉ cần căn hộ gần trường đại học dưới 3 tỷ", A,
            price=[None, 3], near=["university"]),
        ask("nha rieng quan 12 khong biet co can nao gan cho khong", H,
            at=place("Quận 12"), near=["market"]),
        ask("nhà riêng Phú Nhuận dưới 10 tỷ, trong hẻm cũng không sao", H,
            price=[None, 10], at=place("Phú Nhuận")),
        ask("căn hộ gần công viên quận 7, không thích chỗ chật", A,
            at=place("Quận 7"), near=["park"]),
    ],
}  # fmt: skip


class Drafter(round2.Drafter):
    def __init__(self, corpus: Corpus):
        super().__init__(corpus)
        self.random = random.Random(SEED)
        for question in json.loads(Path("evaluation/round2.json").read_text(encoding="utf-8")):
            for target in question.get("targets", ()):
                for value in target.values():
                    names = value if isinstance(value, list) else [value]
                    self.known |= {
                        n for n in names if isinstance(n, str) and not n.startswith("metro:")
                    }

    def draft(self) -> None:
        self.fill("two_places", 100, self.two)


def main() -> None:
    with psycopg.connect(get_settings().postgres_dsn) as connection:
        corpus = Corpus.load(connection)
    round2.MAX_ATTEMPTS = 100_000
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
        item = {"id": f"G{number:03}", "group": item.pop("group"), "split": "round3", **item}
        found = grade(Question(**item), corpus)
        counts.append(len(found))
        if len(found) < base.MIN_ANSWERS:
            print("Ít tin đúng:", item["id"], len(found), item["query"])
        lines.append("  " + json.dumps(item, ensure_ascii=False))
    Path("evaluation/round3.json").write_text(
        "[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8", newline="\n"
    )
    print(len(lines), "câu; số tin đúng ít nhất", min(counts), "; bị loại", dict(drafter.rejected))


if __name__ == "__main__":
    main()

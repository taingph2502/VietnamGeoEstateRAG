# Đánh giá tìm kiếm

```sh
uv run geoestate evaluate               # tập phát triển, ghi evaluation/reports/dev.md
uv run geoestate evaluate --split test  # tập kiểm tra, chỉ chạy khi chốt mốc
uv run geoestate evaluate --split extended  # bộ mở rộng, đã đo một lần trước khi sửa lỗi
uv run geoestate evaluate --split round2    # bộ vòng 2, đã đo một lần sau khi sửa lỗi
uv run geoestate evaluate --split round3    # bộ vòng 3, câu gần hai nơi và câu phủ định
uv run python evaluation/refusals.py evaluation/round4.json <file>  # bộ vòng 4, lời từ chối
```

Chạy lại `extended`, `round2` hay `round3` sẽ ghi đè báo cáo của lần đo đã công bố; thêm `--directory` để ghi ra nơi khác.

Cần cơ sở dữ liệu dựng từ dữ liệu thật và Ollama đang chạy. Lệnh dừng với lỗi nếu một thành phần của chế độ đang đo bị tắt, để báo cáo không ghi nhầm kết quả của bản suy giảm.

## Bộ câu hỏi

[`evaluation/queries.json`](../evaluation/queries.json) có 195 câu: 150 câu của bản cũ và 45 câu mới (25 quan hệ và địa điểm có tên, 10 phủ định, 10 địa danh không tiền tố). Trong mỗi nhóm, cứ ba câu thì câu thứ ba vào tập kiểm tra: 134 câu phát triển, 61 câu kiểm tra.

Khi chuyển 150 câu cũ, các điều kiện sau được khai báo lại cho đúng ý câu hỏi:

- "2 phòng ngủ" là đúng 2; "ít nhất 2 phòng ngủ" là từ 2. Bản cũ coi cả hai là từ 2. Số phòng tắm luôn là "từ".
- `Nhà đất` tách theo chữ trong câu: nhà riêng, nhà phố, nhà mặt tiền, biệt thự.
- "Gần siêu thị" là siêu thị, không gộp với trung tâm thương mại.
- "Gần cao tốc" không có trong danh mục tiện ích, nên nhãn dựa vào chữ trong tin.

## Nhãn

Code tạo nhãn ([`labels.py`](../src/geoestate/evaluation/labels.py)) đọc thẳng bảng tin, không gọi code tìm kiếm và không đọc Neo4j. Nhãn được tính xong trước khi chạy chế độ đầu tiên.

| Loại câu | Điểm |
|---|---|
| Không đạt điều kiện bắt buộc, hoặc phạm điều kiện loại trừ | 0 |
| Có điều kiện mong muốn | 3 nếu đạt tất cả, 2 nếu đạt ít nhất một nửa, còn lại 1 |
| Không có điều kiện mong muốn | 3 |
| Gần địa điểm có tên (đường chim bay) | 3 trong 1 km, 2 trong 2 km, 1 trong 4 km |
| Trong dự án, trên đường, cùng phường | 3 |

Câu hỏi nhiều địa điểm lấy điểm thấp nhất. Tin không có tọa độ không đạt cả "gần" lẫn "không gần".

## Độ đo

- **Thỏa điều kiện @10:** tỷ lệ tin trả về đạt mọi điều kiện bắt buộc và loại trừ.
- **nDCG@10:** so với thứ tự tốt nhất trên toàn bộ dữ liệu.
- **MRR@10:** nghịch đảo thứ hạng của tin đầu tiên đạt từ 2 điểm.
- **Phân tích đúng:** mọi điều kiện hệ thống đọc được khớp với khai báo. Khu vực được so bằng tập tin nằm trong đó.
- **Độ trễ:** một lần gọi tìm kiếm, gồm cả tạo embedding cho câu hỏi, sau một lượt khởi động.
- Chênh lệch giữa hai chế độ có khoảng tin cậy 95% bằng bootstrap theo cặp câu hỏi.

## Kết quả

Số liệu đầy đủ: [tập phát triển](../evaluation/reports/dev.md), [tập kiểm tra](../evaluation/reports/test.md), [Claude chấm bổ sung](../evaluation/reports/judgments.md).

| nDCG@10 | `text` | `vector` | `hybrid` | `hybrid_graph` |
|---|---:|---:|---:|---:|
| Phát triển (134 câu) | 0,913 | 0,911 | 0,923 | 0,981 |
| Kiểm tra (61 câu) | 0,922 | 0,922 | 0,932 | 0,975 |

- **Bộ gốc chưa chứng minh được `hybrid` tốt hơn `text` hay `vector`** bằng nhãn tự động: mọi khoảng tin cậy của mức chênh đều chứa 0. Bộ lọc quyết định phần lớn điểm số, vì các chế độ dùng chung bộ lọc.
- **Tập kiểm tra được phân tích đúng 61/61 câu**, trước đó là 60/61. Q153, "gần ga metro Phước Long", từng bị cộng thêm điểm cho tin gần bất kỳ ga nào; lỗi này hết khi sửa theo bộ mở rộng. nDCG giảm 0,001 (0,976 xuống 0,975).
- Ba chế độ cũ giảm khoảng 0,003 ở tập phát triển so với giai đoạn 3 do một câu, Q173 "cùng phường với dự án Vista Verde": kết quả nay được trộn nhiều dự án thay vì chỉ gồm tin của chính Vista Verde. Tập kiểm tra không đổi.

## Bộ mở rộng (lần đo đầu)

Bộ gốc có hai điểm yếu: chỉ 8 câu quan hệ để kiểm tra, và luật hiểu câu hỏi được viết khi đã đọc phần lớn câu. Vì vậy có thêm 300 câu mới, theo [quy tắc](../evaluation/extended.md) commit trước khi đo (`85779dc`). Phép đo chạy đúng một lần, không sửa gì sau đó. Số liệu đầy đủ: [báo cáo](../evaluation/reports/extended.md).

| Số chính đã chọn trước | Kết quả | Khoảng tin cậy 95% |
|---|---:|---:|
| Đồ thị thêm bao nhiêu nDCG@10 trên 200 câu quan hệ | +0,310 (0,436 → 0,746) | 0,226 đến 0,394 |
| Câu khó được hiểu đúng mọi điều kiện | 74/100 | 65% đến 82% |

- **Mức tăng nhờ đồ thị giữ nguyên, điểm tuyệt đối thấp hơn nhiều** (0,746 so với 0,955 của bộ gốc). Trong 200 câu, 115 câu đạt từ 0,9 và 47 câu dưới 0,5.
- `hybrid` hơn `text` 0,028 (0,016 đến 0,041) và hơn `vector` 0,036 (0,014 đến 0,060) trên cả 300 câu. Đây là so sánh phụ, không phải số chính đã chọn trước.

### Vì sao sai

Xem lại các câu điểm thấp sau khi đo:

| Nguyên nhân | Số câu | Ví dụ |
|---|---:|---|
| Không nhận ra ít nhất một tên, thường vì từ dẫn chưa có trong luật: "ngay", "khu vực", "lân cận", "làm việc ở", "từ … đổ lại" | 42/200 câu quan hệ | "nhà khu vực chợ An Nhơn" |
| Hiểu "gần" hoặc "cùng phường với" dự án thành "trong dự án": "quanh khu", "lân cận dự án", "đang ở", "chung phường với" | 19/40 câu gần dự án và cùng phường | "nhà mặt phố quanh khu Mega Village" |
| Phủ định nói theo cách khác | 9/20 câu phủ định | "né chợ ra giùm", "biệt thự thì thôi" |
| Cách nói số chưa có trong luật | 11/30 câu về số | "4 tỏi", "70-80m", "4 tỷ tới 4 tỷ 8" |

Lỗi phủ định đáng lo nhất: ở "chê gần chợ" và "cách xa chợ", hệ thống hiểu ngược thành muốn gần chợ. Ba câu trong nhóm số có thể hiểu hai cách: "mình có 6 tỷ" được khai báo là tối đa 6 tỷ, còn hệ thống hiểu là khoảng 6 tỷ. Chúng vẫn được tính là sai, đúng theo nhãn đã chốt.

Bốn nhóm lỗi này đã được sửa ở commit `6221040`. Từ đó, bộ mở rộng là dữ liệu phát triển: chạy lại với code mới cho 0,930 ở câu quan hệ và 99/100 câu khó, nhưng đó không phải kết quả kiểm tra. Báo cáo của lần đo đầu được giữ nguyên.

## Bộ vòng 2 (đo sau khi sửa)

300 câu mới cùng cơ cấu, theo [quy tắc](../evaluation/round2.md) commit trước khi đo (`cca832c`). Khuôn câu, câu khó và tên đều khác bộ mở rộng, trừ các ga metro. Phép đo chạy đúng một lần, không sửa tìm kiếm sau đó. Số liệu đầy đủ: [báo cáo](../evaluation/reports/round2.md).

| Số chính đã chọn trước | Kết quả | Khoảng tin cậy 95% |
|---|---:|---:|
| Đồ thị thêm bao nhiêu nDCG@10 trên 200 câu quan hệ | +0,543 (0,380 → 0,923) | 0,460 đến 0,620 |
| Câu khó được hiểu đúng mọi điều kiện | 93/100 | 86% đến 97% |

- Trong 200 câu quan hệ, 150 câu đạt từ 0,9 và 4 câu dưới 0,5.
- Kết quả gần với bộ mở rộng chạy bằng code mới (0,930 và 99/100). Phần sửa dùng được cho câu chưa gặp, nhưng câu khó thấp hơn 6 điểm phần trăm; con số 99/100 cao một phần vì luật được sửa theo chính các câu đó.
- Mức tăng nhờ đồ thị lớn hơn lần đầu chủ yếu vì hệ thống nhận ra tên địa điểm thường xuyên hơn, còn điểm của `hybrid` thì thấp hơn.
- `hybrid` hơn `text` 0,022 (0,009 đến 0,037) và hơn `vector` 0,018 (0,006 đến 0,030) trên cả 300 câu. Đây là so sánh phụ.

### Lỗi còn lại sau vòng 2

| Lỗi | Câu | Hệ thống hiểu thành |
|---|---|---|
| Phủ định bị hiểu ngược | "chung cư thì mình không xem" (F259), "gần chợ quá thì thôi" (F272) | Muốn chung cư; muốn gần chợ |
| Cách nói giá | "kịch trần 9 tỷ" (F202), "3 tỷ mấy" (F221), "mới cưới có 2 tỷ 8" (F296) | Khoảng 9 tỷ; khoảng 3 tỷ; khoảng 2,8 tỷ |
| "đừng quá 500m" sau tên địa điểm | F093 | Diện tích khoảng 500 m² |
| "2 tắm" | F219 | Bỏ qua |
| "ưu tiên" áp cho cả loại nhà và số phòng | F013, F021, F058 | Mong muốn thay vì bắt buộc |
| "gần chỗ" dự án; "thuộc phường nào thì tìm ở phường đó" | F139, F165 | Trong dự án |
| "Thuận An, Bình Dương" | F239 | Cả tỉnh Bình Dương |
| "nhà thuộc đường …" | F181 | Mất điều kiện loại nhà |

Câu gần hai nơi có điểm thấp nhất (0,772) dù điều kiện lọc đúng 25/25: ở các câu điểm thấp, hệ thống nhận ra cả hai nơi, nhưng xếp hạng chưa ưu tiên đủ tin gần cả hai.

Hai lỗi, phủ định hiểu ngược và xếp hạng câu gần hai nơi, đã được sửa ở commit `16c7556` và đo bằng bộ vòng 3. Các lỗi còn lại trong bảng chưa được sửa. Báo cáo vòng 2 được giữ nguyên.

## Bộ vòng 3 (câu gần hai nơi và câu phủ định)

### Phần đã sửa

- **Gần hai nơi:** trước đây điểm của một tin là trung bình điểm của từng nơi, và mỗi loại địa điểm có ngưỡng "gần" riêng. Tin sát một nơi mà xa nơi kia vì vậy thắng tin gần vừa phải cả hai. Nay cả hai nơi dùng chung một điểm, tính theo nơi xa hơn, với ngưỡng chặt nhất trong các nơi được hỏi. Nếu hai nơi cách nhau quá xa thì ngưỡng nới theo tin tốt nhất. Công thức được chọn trong 7 cách, thử trên 50 câu gần hai nơi của bộ mở rộng và bộ vòng 2.
- **Phủ định:** nhận thêm lời từ chối đứng sau có chủ ngữ hoặc lý do ("chung cư thì mình không xem", "gần chợ quá thì thôi"), và một lời từ chối cho nhiều thứ nối bằng "hay", "và", "với".

### Kết quả

200 câu mới, theo [quy tắc](../evaluation/round3.md) commit trước khi đo (`5b23a55`). Code trước (`990b6f0`) và sau khi sửa chạy trên cùng câu hỏi, mỗi bản một lần, không sửa tìm kiếm sau đó. Số liệu đầy đủ: [sau khi sửa](../evaluation/reports/round3.md), [trước khi sửa](../evaluation/reports/round3_before.md). Tính lại phần so sánh:

```sh
uv run python evaluation/compare_round3.py evaluation/reports/round3_before.md evaluation/reports/round3.md
```

| | Số câu | Trước | Sau |
|---|---:|---:|---:|
| Gần hai nơi, nDCG@10 (số chính 1) | 100 | 0,770 | 0,915; tăng 0,145 (0,111 đến 0,181) |
| Có lời từ chối, đúng mọi điều kiện (số chính 2) | 69 | 29, tức 42% (31% đến 54%) | 46, tức 67% (55% đến 77%) |
| – trong đó sót lời từ chối | 69 | 38 | 21 |
| Câu gài, đúng mọi điều kiện (tác dụng phụ) | 31 | 24 | 26 |
| – trong đó loại nhầm | 31 | 2 | 2 |

- **Gần hai nơi:** 74 câu tăng, 7 câu giảm. Sau khi sửa, 72 câu đạt từ 0,9 và 2 câu dưới 0,5. Trong 8 câu dưới 0,75 có 5 câu thuộc khuôn "nhà nội ở gần …, nhà ngoại ở gần …, kiếm nhà ở giữa".
- Một phần điểm mất ở nhóm này đến từ giới hạn 3 tin mỗi vị trí. Trên 50 câu cũ, giới hạn đó khiến điểm cao nhất có thể chỉ là 0,956 và 0,968.
- **Phủ định mới sửa được một phần.** Trên các bộ cũ, code mới hiểu đúng 40/40 câu phủ định, còn trên câu mới chỉ 46/69. Mỗi cách nói mới lại cần thêm luật, nên thêm luật khó theo kịp cách nói thật.
- Trong 21 câu sót, 19 câu bị hiểu ngược thành muốn và 2 câu bị bỏ qua. Hai câu sai còn lại (G110, G137) là do "Thủ Đức": nhãn chỉ tính phường Thủ Đức, hệ thống tính cả thành phố Thủ Đức cũ. Chúng vẫn được tính là sai theo nhãn đã chốt.

### Lỗi còn lại sau vòng 3

| Lỗi | Ví dụ |
|---|---|
| Lý do chen giữa, không có "quá", "lắm" | "gần metro ồn nên mình không lấy", "nhà mặt tiền ồn nên mình không thích" |
| "quá" hoặc "lắm" đi với phần sau chưa có trong luật | "quận 9 xa trung tâm quá nên thôi", "quận 8 mình không thích lắm" |
| Động từ chưa có trong luật | "không thích sống gần chợ", "không chấp nhận", "mình không về", "thì mình chịu" |
| Từ chối gián tiếp | "ở chán rồi", "không nằm trong lựa chọn", "xin đừng giới thiệu" |
| Từ chen giữa | "loại quận 9 giùm mình", "tránh giùm mình nhà mặt tiền", "chỉ trừ mỗi Hóc Môn" |
| Loại nhầm trong câu gài | "không có gara cũng được", "không gần chợ thì cũng chẳng sao" |
| Đọc nhầm giới hạn giá | "đừng cao hơn 8 tỷ" thành từ 8 tỷ trở lên |

## Bộ vòng 4 (khi không chắc là muốn hay từ chối)

### Cách làm

Luật chỉ nhận được những lời từ chối đã biết. Từ commit `ab2b527`, sau khi đọc xong câu hỏi, hệ thống tìm các lời phủ định mà chưa luật nào giải thích được ([`doubt.py`](../src/geoestate/search/doubt.py)). Thứ nào đứng gần lời phủ định như vậy thì không được coi là muốn, cũng không bị loại. Người dùng thấy lời báo "Không chắc bạn muốn hay không muốn “gần chợ”…" kèm cách viết lại cho rõ.

Các chữ phủ định vô hại được bỏ qua: câu hỏi có "không" ở cuối, "không quá 4 tỷ", "không ngập nước", "không ngại". Giá, diện tích và số phòng không bị nghi ngờ.

### Kết quả

140 câu viết tay mới, theo [quy tắc](../evaluation/round4.md) commit trước khi đo (`d24dc0e`). Code trước (`6137181`) và sau (`ab2b527`) chạy trên cùng câu hỏi, mỗi bản một lần. Trong ngoặc là khoảng tin cậy 95%.

| | Số câu | Trước | Sau |
|---|---:|---:|---:|
| Từ chối bị hiểu ngược (số chính 1, lợi ích) | 70 | 37, tức 53% (41% đến 64%) | 14, tức 20% (12% đến 31%) |
| Từ chối được loại đúng | 70 | 30 | 30 |
| Bỏ qua, có báo | 70 | 0 | 23 |
| Bỏ qua, không báo | 70 | 3 | 3 |
| Câu gài mất một mong muốn thật (số chính 2, cái giá) | 70 | 3, tức 4% (1% đến 12%) | 5, tức 7% (3% đến 16%) |

- Cả 23 câu bớt hiểu ngược đều chuyển thành "bỏ qua, có báo". Hệ thống không hiểu thêm lời từ chối nào, chỉ bớt làm ngược ý.
- Cái giá là 2 câu gài: "giá nào cũng được miễn gần metro" và "loại 1 phòng ngủ gần metro" đều mất điều kiện gần metro. Cả hai có lời báo.
- Hai câu gài khác có lời báo thừa nhưng không mất mong muốn nào.
- Trên các bộ trước, vốn đã dùng để chỉnh bước này, không câu nào còn bị hiểu ngược. Con số 20% trên câu mới mới là số nên tin.
- Hai tập của bộ gốc giữ nguyên mọi điểm chất lượng.

Sau khi đo, lời báo được sửa để luôn ghi "gần bệnh viện" thay vì có lúc chỉ ghi "bệnh viện". Chạy lại cho thấy phân loại của cả 140 câu không đổi.

Tính lại phần so sánh:

```sh
uv run python evaluation/compare_refusals.py evaluation/reports/round4_before.json evaluation/reports/round4.json
```

### Lỗi còn lại sau vòng 4

| Vì sao vẫn hiểu ngược | Ví dụ |
|---|---|
| Không có chữ phủ định nào | "Hóc Môn thì xa quá", "gần chợ là điểm trừ lớn", "chung cư thì cho mình rút lui", "dẹp chung cư qua một bên" |
| Có chữ phủ định nhưng câu đi vòng | "không muốn mở cửa ra là thấy chợ", "đã từng sống sát chợ nên không muốn lặp lại" |
| Chỗ đặt hoặc từ sau chữ phủ định chưa được nhận | "không quen ở chung cư", "đừng ai gửi chung cư nữa", "Dĩ An xa chỗ làm nên mình không về đó" |
| Chỉ nghi một trong hai thứ | "mình chê cả gần chợ lẫn gần bệnh viện" |

Nhóm đầu không thể bắt bằng cách tìm chữ phủ định; muốn hiểu thì cần một model đọc nghĩa của câu.

## Kết luận về Neo4j

**Giữ nhánh đồ thị trong tìm kiếm.** Theo luật ở mục 8.5 của SPEC, trên tập kiểm tra:

| | Chênh `hybrid_graph` − `hybrid` | Khoảng tin cậy 95% |
|---|---:|---:|
| Nhóm quan hệ (8 câu) | +0,326 | 0,123 đến 0,536 |
| Mỗi nhóm còn lại | 0 | 0 đến 0 |

Khoảng tin cậy nằm hẳn trên 0 nhưng rộng, vì chỉ có 8 câu. Khi ra quyết định, mức chênh là +0,310 (0,114 đến 0,520). Hai bộ 300 câu đầu xác nhận lại, mỗi bộ có 200 câu quan hệ: +0,310 (0,226 đến 0,394) trước khi sửa lỗi và +0,543 (0,460 đến 0,620) sau khi sửa. Claude chấm bổ sung cùng hướng: +0,486 (0,295 đến 0,683) trên 14 câu quan hệ. `hybrid_graph` là chế độ mặc định.

**Phép đo này chứng minh giá trị của truy vấn quan hệ, chưa chứng minh giá trị của riêng Neo4j.** Thử thay toàn bộ truy vấn Cypher bằng SQL trên các bảng có sẵn trong PostgreSQL, 17 câu quan hệ của tập phát triển trả về đúng cùng danh sách tin, cùng thứ tự; phần truy vấn quan hệ mất 24 ms so với 34 ms (trung vị). Lý do là các đường đi hiện chỉ dài hai, ba bước. Neo4j được giữ vì luật đã đạt và giai đoạn sau cần đồ thị để vẽ và gợi ý tin liên quan, không phải vì PostgreSQL không làm được.

### Cách nhánh đồ thị hoạt động

| Câu hỏi | Đường đi | Xếp theo |
|---|---|---|
| Thuộc dự án, trên đường | dự án → tin | thứ hạng chung |
| Cùng phường với dự án | dự án → tin → phường → tin | thứ hạng chung |
| Gần dự án | dự án → tin → tiện ích → tin | tỷ lệ tiện ích chung |
| Gần địa điểm có tên | địa điểm → tin | khoảng cách chim bay |

- Khoảng cách tới địa điểm có tên luôn so bằng đường chim bay, tính từ tọa độ trong PostgreSQL, vì đồ thị chỉ có 5 tiện ích gần nhất mỗi nhóm của từng tin. Cạnh `NEAR` chỉ bổ sung quãng đường đi vào lời giải thích.
- Bộ lọc được áp trên toàn bộ tin mà nhánh tìm thấy, rồi mới cắt còn 100.
- Nhãn "gần dự án" và "gần địa điểm" cũng tính từ tọa độ, nên phép đo có lợi cho nhánh này.

## Claude chấm bổ sung

```sh
uv run geoestate judge sheet   # xuất bảng chấm vào data/build/, không vào Git
uv run geoestate judge report  # tính điểm từ evaluation/judgments.csv
```

30 câu (16 ngữ nghĩa, 14 quan hệ), 707 cặp, theo [tiêu chí viết trước](../evaluation/judging.md). Ở câu ngữ nghĩa, `hybrid` hơn `text` 0,101 (0,018 đến 0,206), khác với nhãn tự động vốn không đo được các ý như "yên tĩnh"; so với `vector` thì chưa kết luận được. Lệnh báo lỗi nếu tìm kiếm trả về tin chưa được chấm. Các số này đo trước khi sửa luật hiểu câu hỏi: với code hiện tại, Q153 trả về vài tin chưa chấm, nên muốn chạy lại phải chấm thêm.

### Trọng số đã chọn

Chỉ thử trên tập phát triển, chế độ `hybrid`, ở giai đoạn 3:

| RRF | Mong muốn | nDCG@10 |
|---:|---:|---:|
| 60 | 1 | 0,917 |
| **60** | **2** | **0,926** |
| 60 | 3 | 0,927 |
| 20 | 2 | 0,928 |

Trọng số mong muốn nâng từ 1 lên 2. Hằng số RRF giữ ở 60 vì mức chênh 0,002 quá nhỏ để kết luận.

Thêm câu chỉ dẫn của Qwen3 trước câu hỏi nâng nDCG của `hybrid` khoảng 0,002 (đo trước khi có điểm cho dự án và đường), cũng quá nhỏ nên không dùng.

## Kịch bản hội thoại

`geoestate chat --check` chạy `evaluation/conversations.json` với LLM thật và ghi `evaluation/reports/chat.md`. Mỗi lượt kiểm tra hành vi: có tìm tin hay không, có giữ điều kiện của lượt trước, có dẫn mã tin, có nêu ý bắt buộc, và model có bịa mã tin (mã bịa đã bị loại trước khi tới người dùng nhưng vẫn tính là không đạt). Kịch bản không chấm văn phong hay độ đúng của lời tư vấn.

Test tự động dùng LLM giả với luồng soạn sẵn, nên chỉ chứng minh vòng gọi công cụ và bộ lọc mã tin, không chứng minh model thật cư xử đúng.

# Đánh giá tìm kiếm

## Chạy lại

```sh
uv run geoestate evaluate               # tập phát triển, ghi evaluation/reports/dev.md
uv run geoestate evaluate --split test  # hoặc extended, round2, round3
```

Cần cơ sở dữ liệu dựng từ dữ liệu thật và Ollama đang chạy. Lệnh dừng với lỗi nếu một thành phần của chế độ đang đo bị tắt, để báo cáo không ghi nhầm kết quả của bản suy giảm.

Lệnh ghi đè báo cáo cùng tên. Báo cáo của `extended`, `round2` và `round3` là của các lần đo đã công bố, nên đừng chạy lại chúng trong thư mục này.

Hai phép so sánh code trước và sau tính lại được từ báo cáo có sẵn, không cần dữ liệu thật:

```sh
uv run python evaluation/compare_round3.py evaluation/reports/round3_before.md evaluation/reports/round3.md
uv run python evaluation/compare_refusals.py evaluation/reports/round4_before.json evaluation/reports/round4.json
```

## Bộ câu hỏi

| Bộ | Số câu | Dùng để | Quy tắc |
|---|---:|---|---|
| [Gốc](../evaluation/queries.json) | 195 | Phát triển (134) và kiểm tra (61) | [Luật giữ Neo4j](#kết-luận-về-neo4j) |
| [Mở rộng](../evaluation/extended.json) | 300 | Lần đo đầu trên câu mới; sau đó dùng để sửa lỗi | [extended.md](../evaluation/extended.md) |
| [Vòng 2](../evaluation/round2.json) | 300 | Điểm chung sau khi sửa | [round2.md](../evaluation/round2.md) |
| [Vòng 3](../evaluation/round3.json) | 200 | Câu gần hai nơi và câu phủ định, trước và sau khi sửa | [round3.md](../evaluation/round3.md) |
| [Vòng 4](../evaluation/round4.json) | 140 | Lời từ chối không chắc nghĩa, trước và sau khi sửa | [round4.md](../evaluation/round4.md) |

Trong mỗi nhóm của bộ gốc, cứ ba câu thì câu thứ ba vào tập kiểm tra. Bốn bộ sau có quy tắc chung:

- Câu hỏi, nhãn và cách đo được commit trước khi chạy tìm kiếm trên bất kỳ câu nào của bộ.
- Mỗi bản code đo đúng một lần, không sửa tìm kiếm theo kết quả rồi đo lại trên cùng bộ.
- Mỗi câu có ít nhất 3 tin đúng theo nhãn.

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
- **Khoảng tin cậy 95%:** bootstrap theo cặp câu hỏi cho mức chênh giữa hai chế độ, ở bộ mở rộng, vòng 2 và vòng 3 thì lấy mẫu theo khuôn câu; Wilson cho tỷ lệ.

## Kết quả

Trong ngoặc là khoảng tin cậy 95%.

### Bộ gốc

| nDCG@10 | `text` | `vector` | `hybrid` | `hybrid_graph` |
|---|---:|---:|---:|---:|
| [Phát triển](../evaluation/reports/dev.md) (134 câu) | 0,913 | 0,911 | 0,923 | 0,981 |
| [Kiểm tra](../evaluation/reports/test.md) (61 câu) | 0,922 | 0,922 | 0,932 | 0,975 |

Bộ này chưa chứng minh được `hybrid` tốt hơn `text` hay `vector`: mọi khoảng tin cậy của mức chênh đều chứa 0. Bộ lọc quyết định phần lớn điểm số, vì các chế độ dùng chung bộ lọc.

### Bộ mở rộng và bộ vòng 2

Tập kiểm tra gốc chỉ có 8 câu quan hệ, và luật hiểu câu hỏi được viết khi đã đọc phần lớn câu. Hai bộ này đo trên câu mới, mỗi bộ gồm 200 câu quan hệ và 100 câu khó.

| | [Mở rộng](../evaluation/reports/extended.md), trước khi sửa lỗi | [Vòng 2](../evaluation/reports/round2.md), sau khi sửa |
|---|---:|---:|
| Đồ thị thêm bao nhiêu nDCG@10 trên câu quan hệ | +0,310 (0,226 đến 0,394), từ 0,436 lên 0,746 | +0,543 (0,460 đến 0,620), từ 0,380 lên 0,923 |
| Câu khó được hiểu đúng mọi điều kiện | 74/100 (65% đến 82%) | 93/100 (86% đến 97%) |

- Lần đo đầu tìm ra bốn nhóm lỗi: sót tên địa điểm (42/200 câu), hiểu "gần dự án" thành "trong dự án" (19/40), phủ định nói cách khác (9/20) và cách nói số (11/30).
- Mức tăng nhờ đồ thị ở vòng 2 lớn hơn chủ yếu vì hệ thống nhận ra tên địa điểm thường xuyên hơn.
- So sánh phụ trên cả 300 câu của vòng 2: `hybrid` hơn `text` 0,022 (0,009 đến 0,037) và hơn `vector` 0,018 (0,006 đến 0,030).

### Bộ vòng 3: gần hai nơi và phủ định

Đo hai phần sửa:

- **Gần hai nơi:** điểm của tin tính theo nơi xa hơn, thay cho trung bình điểm của từng nơi, vốn để tin sát một nơi mà xa nơi kia thắng tin gần vừa phải cả hai.
- **Phủ định:** nhận thêm lời từ chối đứng sau ("chung cư thì mình không xem") và một lời từ chối cho nhiều thứ nối bằng "hay", "và", "với".

| | Số câu | [Trước](../evaluation/reports/round3_before.md) | [Sau](../evaluation/reports/round3.md) |
|---|---:|---:|---:|
| Gần hai nơi, nDCG@10 | 100 | 0,770 | 0,915; tăng 0,145 (0,111 đến 0,181) |
| Có lời từ chối, đúng mọi điều kiện | 69 | 29, tức 42% (31% đến 54%) | 46, tức 67% (55% đến 77%) |
| Câu gài, đúng mọi điều kiện (tác dụng phụ) | 31 | 24 | 26 |

Trong 23 câu từ chối còn sai, 19 câu bị hiểu ngược thành muốn, 2 câu bị bỏ sót lời từ chối. Hai câu kia sai vì "Thủ Đức": nhãn chỉ tính phường, hệ thống tính cả thành phố cũ.

### Bộ vòng 4: khi không chắc là muốn hay từ chối

Hệ thống tìm các lời phủ định mà chưa luật nào giải thích được ([`doubt.py`](../src/geoestate/search/doubt.py)). Thứ nào đứng gần lời phủ định như vậy thì không được coi là muốn, cũng không bị loại, và người dùng thấy lời báo kèm cách viết lại cho rõ. Các chữ phủ định vô hại được bỏ qua, như "không quá 4 tỷ" hay "không ngập nước". Giá, diện tích và số phòng không bị nghi ngờ.

| | Số câu | [Trước](../evaluation/reports/round4_before.json) | [Sau](../evaluation/reports/round4.json) |
|---|---:|---:|---:|
| Từ chối bị hiểu ngược (lợi ích) | 70 | 37, tức 53% (41% đến 64%) | 14, tức 20% (12% đến 31%) |
| Từ chối được loại đúng | 70 | 30 | 30 |
| Bỏ qua, có báo | 70 | 0 | 23 |
| Bỏ qua, không báo | 70 | 3 | 3 |
| Câu gài mất một mong muốn thật (cái giá) | 70 | 3, tức 4% (1% đến 12%) | 5, tức 7% (3% đến 16%) |

- Cả 23 câu bớt hiểu ngược đều chuyển thành "bỏ qua, có báo". Hệ thống không hiểu thêm lời từ chối nào, chỉ bớt làm ngược ý.
- Hai câu gài mất thêm là "giá nào cũng được miễn gần metro" và "loại 1 phòng ngủ gần metro". Cả hai có lời báo.

## Lỗi đã biết

| Lỗi | Ví dụ | Hệ thống hiểu thành |
|---|---|---|
| Từ chối không có chữ phủ định | "Hóc Môn thì xa quá", "gần chợ là điểm trừ lớn" | Muốn |
| Từ chối nói vòng | "không muốn mở cửa ra là thấy chợ" | Muốn gần chợ |
| Chữ quanh lời phủ định chưa có trong luật | "không quen ở chung cư", "đừng ai gửi chung cư nữa" | Muốn chung cư |
| Cách nói giá | "kịch trần 9 tỷ", "3 tỷ mấy", "mới cưới có 2 tỷ 8" | Khoảng 9; 3; 2,8 tỷ |
| "đừng quá 500m" sau tên địa điểm | "gần trường Đại học Nguyễn Tất Thành, đừng quá 500m" | Diện tích khoảng 500 m² |
| Số phòng tắm nói tắt | "3 ngủ 2 tắm" | Bỏ qua "2 tắm" |
| "ưu tiên" áp cho cả loại nhà và số phòng | "ưu tiên căn chung cư gần chợ Phú Lợi" | Chung cư là mong muốn, không bắt buộc |
| Gần hoặc cùng phường với dự án | "gần chỗ Diamond Centery", "HQC Plaza thuộc phường nào thì tìm ở phường đó" | Trong dự án |
| Tên trùng nhiều cấp | "Thuận An, Bình Dương" | Cả tỉnh Bình Dương |
| "nhà thuộc đường …" | "nhà thuộc đường Huỳnh Thị Hai" | Mất điều kiện loại nhà |

Hai nhóm đầu không bắt được bằng cách tìm chữ phủ định; muốn hiểu thì cần một model đọc nghĩa của câu.

## Kết luận về Neo4j

**Giữ nhánh đồ thị trong tìm kiếm.** Luật đặt trước khi đo: trên tập kiểm tra gốc, `hybrid_graph` phải hơn `hybrid` ở nhóm câu quan hệ với khoảng tin cậy nằm trên 0, và không nhóm nào khác giảm quá 0,02.

| | Chênh `hybrid_graph` − `hybrid` | Khoảng tin cậy 95% |
|---|---:|---:|
| Nhóm quan hệ (8 câu) | +0,326 | 0,123 đến 0,536 |
| Mỗi nhóm còn lại | 0 | 0 đến 0 |

Khoảng tin cậy rộng vì chỉ có 8 câu, nhưng hai bộ 300 câu và phần Claude chấm bổ sung đều cho kết quả cùng hướng.

**Phép đo này chứng minh giá trị của truy vấn quan hệ, chưa chứng minh giá trị của riêng Neo4j.** Thử thay toàn bộ truy vấn Cypher bằng SQL trên các bảng có sẵn trong PostgreSQL, 17 câu quan hệ của tập phát triển trả về đúng cùng danh sách tin, cùng thứ tự; phần truy vấn quan hệ mất 24 ms so với 34 ms (trung vị). Lý do là các đường đi hiện chỉ dài hai, ba bước. Neo4j được giữ vì luật đã đạt và đồ thị còn dùng để vẽ quan hệ, gợi ý tin liên quan, không phải vì PostgreSQL không làm được.

### Cách nhánh đồ thị hoạt động

| Câu hỏi | Đường đi | Xếp theo |
|---|---|---|
| Thuộc dự án, trên đường | dự án hoặc đường → tin | thứ hạng chung |
| Cùng phường với dự án | dự án → tin → phường → tin | thứ hạng chung |
| Gần dự án | dự án → tin → tiện ích → tin | tỷ lệ tiện ích chung |
| Gần địa điểm có tên | địa điểm → tin | khoảng cách chim bay |

- Khoảng cách tới địa điểm có tên luôn so bằng đường chim bay, tính từ tọa độ trong PostgreSQL, vì đồ thị chỉ có 5 tiện ích gần nhất mỗi nhóm của từng tin. Cạnh `NEAR` chỉ bổ sung quãng đường đi vào lời giải thích.
- Bộ lọc được áp trên toàn bộ tin mà nhánh tìm thấy, rồi mới cắt còn 100.

## Claude chấm bổ sung

```sh
uv run geoestate judge sheet   # xuất bảng chấm vào data/build/, không vào Git
uv run geoestate judge report  # tính điểm từ evaluation/judgments.csv
```

30 câu (16 ngữ nghĩa, 14 quan hệ), 707 cặp, theo [tiêu chí viết trước](../evaluation/judging.md). [Kết quả](../evaluation/reports/judgments.md):

- **Câu ngữ nghĩa:** `hybrid` hơn `text` 0,101 (0,018 đến 0,206); so với `vector` thì chưa kết luận được. Nhãn tự động không đo được các ý như "yên tĩnh".
- **Câu quan hệ:** `hybrid_graph` hơn `hybrid` 0,486 (0,295 đến 0,683).

Các số này đo trước khi sửa luật hiểu câu hỏi. Với code hiện tại, `judge report` dừng với lỗi vì Q153 trả về vài tin chưa được chấm; muốn chạy lại phải chấm thêm.

## Trọng số

Hằng số RRF là 60, trọng số mong muốn là 2, chọn trên tập phát triển ở chế độ `hybrid`. Nâng trọng số mong muốn từ 1 lên 2 tăng nDCG@10 từ 0,917 lên 0,926. Các giá trị khác đã thử chỉ hơn tối đa 0,002, quá nhỏ để kết luận.

## Kịch bản hội thoại

`uv run geoestate chat --check` chạy [`conversations.json`](../evaluation/conversations.json) với LLM thật và ghi báo cáo vào `evaluation/reports/chat.md`. Mỗi lượt kiểm tra hành vi: có tìm tin hay không, có giữ điều kiện của lượt trước, có dẫn mã tin, có nêu ý bắt buộc, và model có bịa mã tin (mã bịa đã bị loại trước khi tới người dùng nhưng vẫn tính là không đạt). Kịch bản không chấm văn phong hay độ đúng của lời tư vấn.

Test tự động dùng LLM giả với luồng soạn sẵn, nên chỉ chứng minh vòng gọi công cụ và bộ lọc mã tin, không chứng minh model thật cư xử đúng.

## Giới hạn

- Claude viết cả luật hiểu câu hỏi lẫn câu hỏi, và soạn các bộ sau khi biết luật nào đang có. Câu của người mua thật có thể khó hơn.
- Nhãn khoảng cách tính từ tọa độ, là nguồn mà đồ thị cũng dùng, nên phép đo có lợi cho nhánh đồ thị. Nó cho thấy hệ thống nhận đúng địa điểm và dùng được khoảng cách, không cho thấy người dùng hài lòng.
- Không có người thật chấm kết quả.

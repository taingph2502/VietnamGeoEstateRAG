# Bộ câu hỏi mở rộng: quy tắc đo

Viết và commit **trước** khi chạy tìm kiếm trên bất kỳ câu nào của bộ này.

## Vì sao cần

Tập kiểm tra cũ chỉ có 8 câu quan hệ, và luật hiểu câu hỏi được viết khi đã đọc phần lớn câu cũ.
Bộ này trả lời hai câu hỏi:

1. Đồ thị có thật sự giúp câu hỏi về địa điểm, dự án và đường không, giúp nhiều hay ít?
2. Hệ thống hiểu đúng bao nhiêu phần khi gặp cách nói mới?

## Bộ câu hỏi

`extended.json` có 300 câu, do `draft_extended.py` tạo ra.

| Phần | Số câu | Cách tạo |
|---|---:|---|
| Quan hệ | 200 | Tên địa điểm, dự án, đường lấy ngẫu nhiên (hạt giống 20261226) từ dữ liệu, ghép với 59 khuôn câu. Khoảng 15% câu không dấu |
| Câu khó | 100 | Viết tay: cách nói số và giá, cách gọi khu vực, phủ định, nhiều điều kiện |

- Câu quan hệ có 7 loại: gần một nơi (60), gần hai nơi (25), khoảng cách cụ thể (25), trong dự án
  (25), gần dự án (25), cùng phường với dự án (15), trên đường (25).
- Trừ các ga metro (cả dữ liệu chỉ có 15 tên), không dùng lại địa điểm, dự án hay đường của bộ cũ.
- Mỗi câu quan hệ có ít nhất 3 tin đúng. Chỉ nhãn được dùng để kiểm tra điều này, không dùng tìm kiếm.
- Đã bỏ các tên không chỉ rõ một nơi, như "Lotte Mart" hay "Co.opmart".
- Nhãn dùng đúng luật cũ trong `labels.py`. Mã băm nhãn khi chốt: `9b4ae4f1572c923e`.

## Cách đo

- Chạy cả bốn chế độ **một lần**: `geoestate evaluate --split extended`. Không sửa tìm kiếm, trọng số,
  câu hỏi hay nhãn sau khi thấy kết quả. Chỉ chạy lại nếu lần chạy dừng giữa chừng vì lỗi kỹ thuật, và
  phải ghi lại việc đó.
- **Số chính 1:** chênh nDCG@10 giữa `hybrid_graph` và `hybrid` trên 200 câu quan hệ. Đồ thị được coi
  là có ích khi khoảng tin cậy 95% nằm trên 0.
- **Số chính 2:** tỷ lệ câu khó được hiểu đúng mọi điều kiện, trên 100 câu, khoảng tin cậy Wilson.
- Kết quả từng loại câu chỉ để tham khảo.
- Các câu cùng khuôn giống nhau, nên khoảng tin cậy của mức chênh được lấy mẫu theo khuôn câu.
- Nếu kết quả thấp hơn số cũ, số mới vẫn được đưa lên README. Lỗi tìm thấy được ghi lại; sửa lỗi là
  việc sau, và khi đã sửa theo bộ này thì nó không còn là bộ kiểm tra độc lập.

## Điều bộ này không chứng minh

- Claude viết cả hệ thống lẫn khuôn câu và câu khó, nên biết trước luật nào đang có. Câu của người mua
  thật có thể khó hơn.
- Nhãn khoảng cách tính từ tọa độ, là nguồn mà đồ thị cũng dùng. Phần tăng cho thấy hệ thống nhận đúng
  địa điểm và dùng được khoảng cách, không cho thấy người dùng hài lòng.
- Không có người thật chấm kết quả.

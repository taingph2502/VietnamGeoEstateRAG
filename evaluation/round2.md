# Bộ câu hỏi vòng 2: quy tắc đo

Viết và commit **trước** khi chạy tìm kiếm hay phần hiểu câu hỏi trên bất kỳ câu nào của bộ này.

## Vì sao cần

Bộ mở rộng (`extended.json`) chỉ ra bốn nhóm lỗi: sót tên địa điểm và dự án, hiểu "gần dự án" thành
"trong dự án", phủ định nói cách khác, và cách nói số. Cả bốn đã được sửa ở commit `6221040`, dựa trên
chính 300 câu đó, nên bộ mở rộng không còn là bộ kiểm tra độc lập. Bộ này đo xem phần sửa có dùng được
cho câu chưa gặp không.

## Bộ câu hỏi

`round2.json` có 300 câu, do `draft_round2.py` tạo ra, cùng cơ cấu với bộ mở rộng: 200 câu quan hệ và
100 câu khó viết tay.

- 78 khuôn câu quan hệ và 100 câu khó đều mới, không trùng khuôn hay câu nào của bộ mở rộng.
- Tên lấy ngẫu nhiên với hạt giống 20261227. Trừ các ga metro (cả dữ liệu chỉ có 15 tên), không dùng lại
  địa điểm, dự án hay đường của hai bộ trước.
- Một phần tên bệnh viện và đại học được viết tắt (BV, ĐH) hoặc bỏ "Thành phố Hồ Chí Minh".
- Mỗi câu có ít nhất 3 tin đúng. Chỉ nhãn được dùng để kiểm tra điều này.
- Luật nhãn trong `labels.py` không đổi. Mã băm nhãn khi chốt: `bfefd67eac847b6b`.

## Cách đo

- Chạy cả bốn chế độ **một lần**: `geoestate evaluate --split round2`, với code tìm kiếm ở commit
  `6221040`. Không sửa tìm kiếm, trọng số, câu hỏi hay nhãn sau khi thấy kết quả. Chỉ chạy lại nếu lần
  chạy dừng giữa chừng vì lỗi kỹ thuật, và phải ghi lại việc đó.
- **Số chính 1:** chênh nDCG@10 giữa `hybrid_graph` và `hybrid` trên 200 câu quan hệ, khoảng tin cậy
  95% lấy mẫu theo khuôn câu.
- **Số chính 2:** tỷ lệ câu khó được hiểu đúng mọi điều kiện, trên 100 câu, khoảng tin cậy Wilson.
- So với lần đo của bộ mở rộng chỉ để tham khảo, vì hai bộ khác câu và độ khó có thể khác.
- Kết quả được đưa lên README dù cao hay thấp hơn.

## Điều bộ này không chứng minh

- Claude viết cả luật hiểu câu hỏi lẫn các câu này, và viết câu sau khi sửa luật. Vì vậy kết quả có thể
  cao hơn so với câu của người mua thật.
- Khi sửa lỗi, Claude có tự thử vài chục câu; một số từ trong đó, như "loanh quanh" và "kế bên", cũng
  có trong khuôn câu ở đây.
- Nhãn khoảng cách tính từ tọa độ, là nguồn mà đồ thị cũng dùng.
- Không có người thật chấm kết quả.

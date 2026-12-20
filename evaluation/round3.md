# Bộ câu hỏi vòng 3: quy tắc đo

Viết và commit **trước** khi chạy tìm kiếm hay phần hiểu câu hỏi trên bất kỳ câu nào của bộ này.

## Vì sao cần

Bộ vòng 2 còn hai lỗi rõ: lời từ chối đứng sau bị hiểu ngược ("gần chợ quá thì thôi"), và câu gần hai
nơi xếp hạng kém. Cả hai được sửa ở commit `16c7556`, dựa trên hai bộ trước và một danh sách câu thử tự
viết, nên cần câu mới để đo. Bộ này chỉ đo hai phần vừa sửa, không thay điểm chung của bộ vòng 2.

## Bộ câu hỏi

`round3.json` có 200 câu, do `draft_round3.py` tạo ra:

- **100 câu gần hai nơi** (`two_places`): 20 khuôn mới, mỗi khuôn 5 câu, tên lấy ngẫu nhiên với hạt giống
  20261228. Trừ các ga metro, không dùng lại tên của các bộ trước. Hai nơi cách nhau không quá 4 km.
- **69 câu có từ chối** (`refusal`): loại nhà, tiện ích, khu vực hoặc dự án mà người hỏi không muốn.
- **31 câu gài** (`no_refusal`): có chữ phủ định hay lời chê nhưng không từ chối thứ đứng cạnh, để bắt
  lỗi loại nhầm.
- Mỗi câu có ít nhất 3 tin đúng; chỉ nhãn được dùng để kiểm tra điều này. Luật nhãn trong `labels.py`
  không đổi. Mã băm nhãn khi chốt: `1e43e96c0962fdd0`.

## Cách đo

- Chạy mỗi bản code **một lần** trên cùng bộ câu: bản trước khi sửa (`990b6f0`) và bản sau
  (`16c7556`). So từng câu với chính nó bằng `compare_round3.py`.
- **Số chính 1:** chênh nDCG@10 của `hybrid_graph` giữa hai bản trên 100 câu gần hai nơi, khoảng tin cậy
  95% lấy mẫu theo khuôn câu.
- **Số chính 2:** tỷ lệ câu `refusal` được hiểu đúng mọi điều kiện, trước và sau, khoảng tin cậy Wilson.
- **Kiểm tra tác dụng phụ:** tỷ lệ tương tự trên câu `no_refusal`. Nếu bản sau thấp hơn thì phải nói rõ.
- Không sửa tìm kiếm, câu hỏi hay nhãn sau khi thấy kết quả. Chỉ chạy lại nếu lần chạy dừng giữa chừng
  vì lỗi kỹ thuật, và phải ghi lại việc đó. Kết quả được công bố dù tốt hay xấu.

## Điều bộ này không chứng minh

- Claude viết cả luật lẫn câu hỏi, và viết câu sau khi sửa luật. Câu của người mua thật có thể khó hơn.
- Nhãn của câu gần hai nơi lấy điểm của nơi xa hơn, giống ý tưởng của cách xếp hạng mới. Đó là cách hiểu
  "gần cả hai" của dự án, không phải đánh giá của người dùng.
- Câu gần hai nơi không có cặp nào cách nhau trên 4 km, nên không đo được trường hợp đó.

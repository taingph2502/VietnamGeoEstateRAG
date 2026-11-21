# Tiêu chí chấm bổ sung

Viết trước khi xem bất kỳ kết quả nào. Người chấm là Claude, không phải người thật.

Mỗi cặp câu hỏi và tin nhận một điểm, chỉ dựa trên nội dung tin (tiêu đề, trích mô tả, thông số, địa chỉ). Người chấm không thấy tên chế độ, thứ hạng, điểm nhãn tự động hay khoảng cách đã tính.

| Điểm | Câu ngữ nghĩa | Câu quan hệ |
|---|---|---|
| 2 | Đúng loại nhà và điều kiện nêu rõ; nội dung tin có bằng chứng trực tiếp cho phần lớn ý chính của câu hỏi | Đúng điều kiện; thuộc đúng dự án hoặc đường, hoặc địa chỉ cho thấy ở ngay gần địa điểm (khoảng 1,5 km trở lại) |
| 1 | Đúng loại nhà; chỉ có bằng chứng cho một phần ý chính | Đúng điều kiện; cùng khu vực với địa điểm nhưng không sát (khoảng 1,5 đến 4 km), hoặc không đủ thông tin để chắc là gần |
| 0 | Sai loại nhà hoặc điều kiện, trái với ý câu hỏi, hoặc không có bằng chứng nào cho ý chính | Sai điều kiện, hoặc ở khu vực khác |

Quy ước:

- Lời quảng cáo chung ("vị trí đẹp", "giá tốt") không phải là bằng chứng cho một ý cụ thể.
- Câu hỏi nêu nhiều ý thì "phần lớn" là từ một nửa trở lên.
- Câu hỏi nhiều địa điểm: chấm theo địa điểm xa hơn.
- Câu hỏi về một dự án hoặc đường: tin ở dự án hoặc đường khác được 0 điểm.

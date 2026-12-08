# Bảo mật

Dự án chạy trên máy cá nhân cho một người dùng: không có đăng nhập, giới hạn tần suất hay HTTPS. Mọi cổng Docker chỉ mở ở `127.0.0.1`. Không đưa nguyên trạng lên mạng công khai.

## Khóa AI

- Trình duyệt giữ khóa trong `localStorage` và gửi trong header của từng yêu cầu chat. Web và API chỉ chuyển tiếp, không lưu và không ghi log.
- Khóa sai dạng bị từ chối trước khi gọi ra ngoài. Nội dung lỗi của nhà cung cấp không được ghi hay hiện lại, vì có thể chứa một phần khóa.
- Nhà cung cấp là danh sách cố định, nên không thể bắt server gửi khóa tới địa chỉ khác.
- Khóa trong `.env` chỉ dùng cho `geoestate chat`; Docker Compose không truyền nó vào container.

## Nội dung không đáng tin

Tin đăng và câu trả lời của LLM đều coi là dữ liệu do người ngoài viết.

- **Chèn chỉ dẫn:** LLM chỉ có hai công cụ đọc dữ liệu. Server bỏ mọi mã tin bịa và mọi đường dẫn trong câu trả lời.
- **Chèn mã vào trang:** React không vẽ HTML từ tin hay từ LLM. Content-Security-Policy chỉ cho trang gửi yêu cầu về chính nó và tải ảnh từ trang nguồn của tin.
- **Truy vấn:** giá trị người dùng luôn là tham số của SQL và Cypher; tên cột, tên nhãn lấy từ danh sách cố định.
- **Cầu nối của web** chỉ mở ba đường dẫn: chi tiết tin, chat, kiểm tra khóa.

## Dữ liệu

Dữ liệu thật nằm trong `data/raw`, `data/build` và `references/`, đều bị Git bỏ qua và không vào image Docker. Pipeline chỉ chép các trường được phép, bỏ liên hệ người đăng và xóa số điện thoại trong tiêu đề, mô tả.

## Giới hạn đã biết

- Policy vẫn cho script nội tuyến, vì Next.js cần chúng ở trang dựng sẵn. Nếu có lỗ hổng chèn script, mã đó đọc được khóa trong `localStorage`, dù không gửi thẳng ra ngoài bằng `fetch` được.
- Tên người đăng có thể còn trong mô tả tin.
- Mở ảnh là trình duyệt kết nối tới trang nguồn, nên trang đó thấy địa chỉ IP; đường dẫn trang đang xem không được gửi kèm.
- Mật khẩu trong `.env.example` chỉ phù hợp với máy cá nhân.

Rà soát ngày 26/12/2026: `npm audit` và `pip-audit` không báo lỗ hổng; lịch sử Git không chứa khóa hay nội dung tin thật.

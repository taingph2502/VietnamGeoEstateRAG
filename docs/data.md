# Dữ liệu

Dữ liệu tính đến ngày 04/10/2026. Cơ sở dữ liệu luôn dựng lại từ đầu bằng một lệnh, nên không có migration.

```sh
uv run geoestate data prepare          # chép dữ liệu thô từ references/CS2307 sang data/raw
uv run geoestate data build            # dựng từ data/raw
uv run geoestate data build --sample   # dựng từ data/sample, 24 tin tự viết
```

`prepare` chỉ chép các trường trong danh sách cho phép. Khóa Google Maps và liên hệ người đăng của trang nguồn không vào dự án này.

## Các bước

| Bước | Mã nguồn | Việc làm |
|---|---|---|
| `clean` | `pipeline/clean.py` | Đọc số, giá và danh mục; xóa số điện thoại; đánh dấu tin đăng lại |
| `locate` | `pipeline/locate.py` | Kiểm tra tọa độ; xác định phường, quận cũ; gom cụm |
| `amenities` | `pipeline/amenities.py` | Nối mỗi tin với tối đa 5 tiện ích gần nhất mỗi nhóm |
| `embed` | `pipeline/embed.py` | Tạo văn bản tìm kiếm và vector, cache trong `data/build` |
| `load` | `pipeline/load.py`, `pipeline/graph.py` | Nạp PostgreSQL trong một transaction, rồi nạp Neo4j từ PostgreSQL |

Ba bước đầu không cần dịch vụ nào. Lỗi trước khi nạp xong PostgreSQL giữ nguyên cơ sở dữ liệu cũ.

Neo4j không có tin trùng và chỉ giữ mã, tên và quan hệ; nội dung tin luôn đọc từ PostgreSQL. Mỗi nút mang mã băm của lần dựng (`build`). Sau khi số nút và quan hệ khớp với PostgreSQL, nút `Build` mới được tạo rồi dữ liệu của lần dựng cũ bị xóa. Tìm kiếm chỉ dùng đồ thị có nút `Build` trùng với PostgreSQL, nên nếu nạp Neo4j hỏng giữa chừng thì nhánh đồ thị tắt và báo rõ thay vì trả kết quả lẫn hai bản. Chạy lại `geoestate data build` để sửa.

## Quyết định xử lý

**Giá** lấy từ bảng đặc điểm của tin ("Khoảng giá"). Trường `price` bị trình thu thập cũ đọc nhầm từ tiêu đề ở vài trăm tin, ví dụ "Giảm 1 tỷ!" thành giá 1 tỷ. Đây là nguyên nhân của phần lớn tin "không có giá" và "giá quá thấp" ở bản cũ. Đơn giá dưới 10 triệu/m² chỉ được giữ khi khớp với đơn giá trang nguồn ghi.

**Tọa độ** ngoài TP.HCM là ghim sai: 128 tin nằm đúng một điểm ở Hà Nội. Tin có vị trí ước lượng trong `routes.csv` (từ các tin cùng địa chỉ) thì dùng vị trí đó và gắn cờ. Còn lại để trống tọa độ, phường lấy theo địa chỉ.

**Phường** theo ranh giới, với ba trường hợp khi địa chỉ và tọa độ khác nhau:

| Tọa độ cách phường ghi trong địa chỉ | Phường được chọn |
|---|---|
| Đến 100 m | Theo địa chỉ, vì nằm trong sai số ranh giới |
| 100 m đến 2 km | Theo ranh giới, gắn cờ `ward_from_location` |
| Từ 2 km | Theo địa chỉ, gắn cờ `location_conflict` |

**Quận cũ** dùng tên chi tiết nhất: tin ở Cát Lái ghi "Thành phố Thủ Đức" được xếp vào Quận 2.

**Tin đăng lại** là tin cùng địa chỉ, diện tích, giá, số phòng ngủ và có ít nhất 30% từ trong tiêu đề và mô tả trùng nhau. Tin mới nhất làm đại diện.

**Cụm vị trí** gồm các tin cách tin làm mốc không quá 150 m. Không nối chuỗi, vì cách đó gộp cả khu dân cư dày đặc thành một cụm.

**Tuyến đường** ngắn hơn đường chim bay là không thể (điểm đầu cuối bị kéo về mặt đường), nên `driving_km` để trống và dùng đường chim bay.

**Embedding** dùng tiêu đề, loại nhà, dự án, địa chỉ, tiện nghi và khoảng 1.000 ký tự đầu của mô tả. Tìm toàn văn dùng cả mô tả.

Thời gian tạo vector cho 3.736 tin, ước tính từ mẫu 50 tin trên Ryzen 7 5800H và RTX 3050 Ti Laptop:

| Cách chạy | Thời gian |
|---|---|
| CPU, 4 nhân | Khoảng 95 phút |
| GPU | Khoảng 4 phút |

Vector từ CPU và GPU gần như trùng nhau (cosine thấp nhất 0,9996 trên 48 tin), nên cache dùng chung được. Khi đã có cache, dựng lại toàn bộ mất khoảng 16 giây.

## Kết quả trên dữ liệu thật

| Chỉ số | Số lượng |
|---|---|
| Tin duy nhất | 3.857 (từ 3.869 dòng) |
| Tin đăng lại | 121 |
| Tin không có giá | 0 |
| Tin không xác định được phường | 0 |
| Dự án | 338, gồm 1.486 tin |
| Tiện ích | 10.775 |
| Liên kết tin – tiện ích | 150.495, trong đó 2.140 dùng đường chim bay |
| Tọa độ ước lượng (`location_imputed`) | 113 |
| Không có tọa độ (`location_missing`) | 20 |
| Phường theo ranh giới (`ward_from_location`) | 158 |
| Địa chỉ và tọa độ mâu thuẫn (`location_conflict`) | 31 |

24 tin không có tiện ích nào: 20 tin không có tọa độ và 4 tin ở Xã Trừ Văn Thố, nơi không có tiện ích trong bán kính 7 km.

## Giới hạn

- Tên người đăng có thể còn trong mô tả; chỉ số điện thoại được xóa.
- Số tầng, mặt tiền, đường vào trống ở nhiều tin vì trang nguồn không ghi.
- `features` là những gì tin nhắc tới. Không có trong danh sách không có nghĩa là nhà không có.

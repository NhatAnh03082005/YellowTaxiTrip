# NYC Yellow Taxi Power BI

## Mở bản Full24 đã có dữ liệu

1. Tải [NYCYellowTaxi.zip](reports/NYCYellowTaxi.zip) từ GitHub và giải nén toàn bộ vào một thư mục trên máy.
2. Mở **NYCYellowTaxi.pbip** trong thư mục vừa giải nén bằng Power BI Desktop. Giữ hai thư mục Report và SemanticModel cạnh file PBIP.
3. Xem số liệu ngay tại **Overview** hoặc kiểm tra scope `full24` trong **Coverage & Audit**. Gói chứa dữ liệu tổng hợp đã nạp cho 24 tháng từ `2024-01` đến `2025-12`. Bạn có thể xem và lọc dữ liệu ngay sau khi mở.

File `cache.abf` nằm trong thư mục `.pbi` của SemanticModel trong gói ZIP. Giữ file này khi giải nén để Power BI Desktop đọc dữ liệu đã lưu.

Nguồn chỉnh sửa của cùng báo cáo nằm tại [NYCYellowTaxi.pbip](project/NYCYellowTaxi/NYCYellowTaxi.pbip). Gói ZIP dùng để chia sẻ bản đã nạp dữ liệu. [Mapping yêu cầu đồ án](docs/ASSIGNMENT_ACCEPTANCE.md) và [biên bản nghiệm thu](docs/FINAL_HANDOVER.md) ghi phạm vi kiểm chứng. [SQL phân tích](../olap/queries/analysis.sql) là nguồn đối chiếu nghiệp vụ.

## Cấu trúc báo cáo

Năm trang chính gồm **Overview**, **Revenue & Time**, **Zones & Routes**, **Riders & Operations** và **Coverage & Audit**. Ba trang chi tiết ẩn dùng cho drill-through theo khu vực, tuyến và kỳ doanh thu. Bookmark chuyển chế độ hiển thị trong cùng trang.

Chọn một điểm bản đồ, một dòng tuyến hoặc một dòng tháng rồi dùng nút chi tiết. Dùng **Back** để quay lại. Với trang chi tiết kỳ, chọn A độc lập và để B trống nếu muốn dùng tháng nhận từ drill-through. Dùng **Clear Filters** để bắt đầu lượt phân tích khác. Trong **Zones & Routes → Map & Activity**, cuộn để phóng to hoặc thu nhỏ bản đồ.

## Làm mới từ PostgreSQL

Chỉ cần bước này khi muốn cập nhật dữ liệu đã lưu. Trong Power Query, đặt các tham số theo môi trường có publication `full24`.

| Tham số | Giá trị trên máy kiểm chứng |
|---|---|
| Server | `127.0.0.1:5433` |
| Database | `nyc_taxi` |
| ReportingSchema | `olap_run_20261212t133401_e9ecf64338` |

Truy vấn `SELECT snapshot_schema, published_at, manifest FROM olap.reporting_publication WHERE scope = 'full24';` để lấy schema. Nhập thông tin đăng nhập PostgreSQL trong Power BI Desktop rồi chạy **Refresh**. Kiểm tra phạm vi và số liệu tại **Coverage & Audit**. [Quy trình OLAP](../docs/olap_dashboard_design/RUN_OLAP_REPORTING.md)

MR1 sử dụng tỷ lệ boa theo tổng fare hợp lệ và vận tốc theo tổng cự ly và thời gian. Trung bình số học theo từng chuyến cần thống kê ở cấp Fact.

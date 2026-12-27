# NYC Yellow Taxi Power BI

## Mở bản Full24 đã có dữ liệu

1. Tải [NYCYellowTaxi.pbix](reports/NYCYellowTaxi.pbix) từ GitHub và mở bằng Power BI Desktop.
2. Xem số liệu tại **Overview** hoặc kiểm tra scope `full24` trong **Coverage & Audit**. Tệp lưu dữ liệu tổng hợp cho 24 tháng từ `2024-01` đến `2025-12` để xem và lọc ngay sau khi mở.

Nguồn chỉnh sửa của cùng báo cáo nằm tại [NYCYellowTaxi.pbip](project/NYCYellowTaxi/NYCYellowTaxi.pbip). [Mapping yêu cầu đồ án](docs/ASSIGNMENT_ACCEPTANCE.md) và [biên bản nghiệm thu](docs/FINAL_HANDOVER.md) ghi phạm vi kiểm chứng. [SQL phân tích](../olap/queries/analysis.sql) là nguồn đối chiếu nghiệp vụ.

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

MR1 tính trung bình số học theo chuyến đủ điều kiện. Khi làm mới từ một publication mới, chạy [SQL chuẩn bị thành phần MR1](../olap/queries/install_mr1_trip_components.sql) trên database có publication trước khi refresh Power BI. Nếu báo cáo dùng tài khoản đọc riêng, truyền `-v reader_role=<role>` cho `psql`, dùng role được cấp khi công bố snapshot qua `--reader-role`. Đăng nhập bằng tài khoản refresh và xác nhận `SELECT count(*) FROM olap.v_mr1_trip_components WHERE snapshot_schema = '<ReportingSchema>';` trả số lớn hơn 0 trước khi refresh.

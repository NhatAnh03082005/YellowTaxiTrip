# NYC Yellow Taxi Power BI

## Mở báo cáo

- Bản xem/demo: [NYCYellowTaxi_SidebarCompact_Final_20261207.pbix](reports/NYCYellowTaxi_SidebarCompact_Final_20261207.pbix).
- Nguồn chỉnh sửa: [NYCYellowTaxi.pbip](project/NYCYellowTaxi/NYCYellowTaxi.pbip). Giữ nguyên hai thư mục Report và SemanticModel nằm cạnh file này.
- Mapping câu hỏi đồ án, grain và định nghĩa KPI: [ASSIGNMENT_ACCEPTANCE.md](docs/ASSIGNMENT_ACCEPTANCE.md).
- SQL phân tích tham chiếu: [analysis.sql](docs/analysis.sql).

Background, theme và bản đồ Taxi Zone nằm trong `NYCYellowTaxi.Report/StaticResources/`; không di chuyển hoặc xóa các tài nguyên này.

## Chỉnh sửa và refresh

Mở PBIP bằng Power BI Desktop. Kết nối PostgreSQL `localhost:5433`, database `nyc_taxi`; nhập credentials cục bộ khi được yêu cầu. Power Query dùng ba tham số Server, Database, ReportingSchema. Không lưu mật khẩu trong source.

Schema phát triển hiện tại: `olap_run_20261207t055711_1328c03e80`, dùng file nguồn tháng 05–06/2024. Sau khi chạy đủ 2024–2025 và nghiệm thu publication full24, đổi ReportingSchema sang snapshot tương ứng rồi refresh. Khi hoàn tất chỉnh sửa và kiểm tra PBIP, mới lưu bản PBIX cuối.

## Trạng thái bàn giao

Bản mới nhất có 12 trang; giữ background, sidebar thu gọn phía trên hình trang trí, tiêu đề và phong cách bộ lọc. KPI nền vàng nhạt, bảng được căn cột và giá trị đặc biệt có quy tắc tô màu.

Lượt nghiệm thu trước khi dọn file đã đạt 13/13 ca SQL–DAX trên PBIP và PBIX mở lại. Tổng theo ngày đón trong kỳ: 7.135.768 chuyến, 8.437.735 hành khách hợp lệ, 206.939.348,72 USD. Tổng Fact theo hai file nguồn là 7.135.797; chênh lệch do ngày sự kiện ngoài kỳ. Không đổi các số này trong quá trình dọn thư mục.

YoY thực tế và hiệu năng full24 chờ bộ dữ liệu đủ hai năm. Metadata thời lượng từng bước ETL chưa nằm trong hợp đồng reporting hiện tại. Các cảnh báo về dữ liệu thiếu và ngoại lệ được giữ trong báo cáo.

File mẫu ban đầu trong Downloads từng bị lưu lại ngoài ý muốn ở bước khám phá; bản bàn giao này là sản phẩm riêng và không khẳng định file mẫu còn nguyên byte.

Các ảnh kiểm tra, log, script thử/chỉnh giao diện, bản sao trung gian và dữ liệu kiểm thử sinh ra đã được dọn khỏi thư mục bàn giao theo yêu cầu. Tài nguyên được PBIP sử dụng trực tiếp vẫn được giữ.

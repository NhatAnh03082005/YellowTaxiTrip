# NYC Yellow Taxi Power BI

## Mở báo cáo

- Nguồn dashboard hiện tại: [NYCYellowTaxi.pbip](project/NYCYellowTaxi/NYCYellowTaxi.pbip). Giữ hai thư mục Report và SemanticModel nằm cạnh file này.
- Bản xem ngày 07/12/2026: [NYCYellowTaxi_SidebarCompact_Final_20261207.pbix](reports/NYCYellowTaxi_SidebarCompact_Final_20261207.pbix), lưu số liệu 05–06/2024.
- Mapping câu hỏi đồ án, grain và định nghĩa KPI: [ASSIGNMENT_ACCEPTANCE.md](docs/ASSIGNMENT_ACCEPTANCE.md).
- SQL phân tích tham chiếu: [analysis.sql](docs/analysis.sql).

Background, theme và bản đồ Taxi Zone nằm trong `NYCYellowTaxi.Report/StaticResources/`; không di chuyển hoặc xóa các tài nguyên này.

## Chỉnh sửa và refresh

Mở PBIP bằng Power BI Desktop. Kết nối PostgreSQL `localhost:5433`, database `nyc_taxi`; nhập credentials cục bộ khi được yêu cầu. Power Query dùng ba tham số Server, Database, ReportingSchema. Không lưu mật khẩu trong source.

Đặt `ReportingSchema` theo publication đã nghiệm thu trên máy chứa DDS. Dùng scope `demo4` để kiểm thử và scope `full24` để trình bày kết quả hai năm. Có thể lấy tên schema từ `olap.reporting_publication` hoặc manifest xuất OLAP. Sau khi refresh, kiểm tra scope, kỳ đã nạp và trạng thái DDS trên **Coverage & Audit**, rồi lưu PBIP thành PBIX. [Quy trình công bố OLAP](../docs/olap_dashboard_design/RUN_OLAP_REPORTING.md)

## Trạng thái bàn giao

Bản mới nhất có 12 trang; giữ background, sidebar thu gọn phía trên hình trang trí, tiêu đề và phong cách bộ lọc. KPI nền vàng nhạt, bảng được căn cột và giá trị đặc biệt có quy tắc tô màu.

Lượt nghiệm thu trước khi dọn file đã đạt 13/13 ca SQL–DAX trên PBIP và PBIX mở lại. Tổng theo ngày đón trong kỳ: 7.135.768 chuyến, 8.437.735 hành khách hợp lệ, 206.939.348,72 USD. Tổng Fact theo hai file nguồn là 7.135.797; chênh lệch do ngày sự kiện ngoài kỳ. Không đổi các số này trong quá trình dọn thư mục.

Trang Period Comparison chỉ tính MoM và YoY khi mọi tháng đang chọn và tháng đối chiếu tương ứng có đủ ngày. Trang Directed Routes xếp hạng theo khóa tuyến và hiển thị mã zone để phân biệt các vùng trùng tên. Metadata thời lượng từng bước ETL nằm ngoài dữ liệu snapshot Power BI hiện tại.

File mẫu ban đầu trong Downloads từng bị lưu lại ngoài ý muốn ở bước khám phá; bản bàn giao này là sản phẩm riêng và không khẳng định file mẫu còn nguyên byte.

Các ảnh kiểm tra, log, script thử/chỉnh giao diện, bản sao trung gian và dữ liệu kiểm thử sinh ra đã được dọn khỏi thư mục bàn giao theo yêu cầu. Tài nguyên được PBIP sử dụng trực tiếp vẫn được giữ.

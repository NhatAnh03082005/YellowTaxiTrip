# NYC Yellow Taxi Power BI

## Mở báo cáo

- Nguồn chỉnh sửa là [NYCYellowTaxi.pbip](project/NYCYellowTaxi/NYCYellowTaxi.pbip). Giữ cả hai thư mục Report và SemanticModel bên cạnh PBIP.
- [PBIX demo4](reports/NYCYellowTaxi_5Pages_Demo4_CSVSnapshot.pbix) đã kiểm chứng bằng dữ liệu DDS xuất ra CSV. Khi mở bản này, xem dữ liệu đã nhập sẵn. Để cập nhật số liệu từ PostgreSQL hoặc chuyển sang full24, dùng PBIP nguồn và đặt lại các tham số ở dưới.
- [PBIX ngày 07/12](reports/NYCYellowTaxi_SidebarCompact_Final_20261207.pbix) là bản bàn giao lịch sử sử dụng 05–06/2024.
- [Mapping yêu cầu đề bài](docs/ASSIGNMENT_ACCEPTANCE.md) và [biên bản nghiệm thu](docs/FINAL_HANDOVER.md) ghi phạm vi, KPI và tình trạng kiểm chứng của bản 5 trang.
- [SQL phân tích](../olap/queries/analysis.sql) là nguồn đối chiếu nghiệp vụ. [Bộ truy vấn nghiệm thu](evidence/five_pages_demo4) lưu kết quả SQL và DAX dùng cho demo4.

## Cấu trúc báo cáo

Năm trang chính là Tổng quan, Doanh thu & thời gian, Khu vực & tuyến, Hành khách & vận hành, Phạm vi & đối soát. Ba trang chi tiết ẩn dành cho drill-through khu vực, tuyến và kỳ doanh thu. Các chế độ nội dung dùng bookmark chỉ lưu trạng thái hiển thị. Bộ lọc của từng chế độ được cấu hình riêng theo grain.

Chọn một điểm bản đồ, một dòng tuyến có khóa, hoặc một dòng tháng rồi dùng nút chi tiết. Trên trang chi tiết dùng nút Quay lại. Nếu cần lọc thêm kỳ hoặc vai trò ở trang chi tiết khu vực/tuyến, sử dụng slicer của chính trang đó. Với trang chi tiết kỳ, chọn A độc lập và để B trống khi muốn dùng tháng nhận từ drill-through. Xóa bộ lọc để bắt đầu lượt phân tích khác.

## Kết nối và dữ liệu

PBIP hiện được cấu hình cho publication demo4 cục bộ đã xác nhận.

| Tham số Power Query | Giá trị trên máy kiểm chứng |
|---|---|
| Server | `127.0.0.1:15445` |
| Database | `nyc_taxi_demo4` |
| ReportingSchema | `olap_run_20261206t024844_f7846aabc5` |

Trên máy khác, đặt lại ba tham số theo database và schema đã công bố tại môi trường đó. Truy vấn `SELECT snapshot_schema, published_at, manifest FROM olap.reporting_publication WHERE scope = 'demo4';` giúp xác nhận schema, phạm vi 05–06/2024 và 05–06/2025, cùng `data_kind=dds`. Xem [quy trình OLAP](../docs/olap_dashboard_design/RUN_OLAP_REPORTING.md) khi cần công bố.

Nhập thông tin đăng nhập PostgreSQL ở Power BI Desktop. Chạy Refresh và kiểm trang Phạm vi & đối soát. Với bản nộp đủ 24 tháng, chọn publication `full24` được nhóm trưởng xác nhận và kiểm coverage trước khi trình bày tăng trưởng cả năm.

Trong lần nghiệm thu này, Desktop chưa xác thực kết nối PostgreSQL. Bản demo dùng 16 CSV đã kiểm checksum, trùng manifest của publication thật, và giữ cùng bố cục, model, relationships, DAX. Chỉ các partition Power Query nhập CSV thay cho PostgreSQL. PBIX demo có dữ liệu cache; đường dẫn CSV của bản kiểm thử thuộc máy này. Chi tiết số liệu và các bước còn cần xác minh nằm trong biên bản nghiệm thu.

## Lưu ý

MR1 sử dụng tỷ lệ boa theo tổng fare hợp lệ và vận tốc theo tổng cự ly/thời gian, giữ nguyên định nghĩa hiện có. Trung bình số học trên từng chuyến cần thống kê từ grain Fact và cần chốt riêng.

File mẫu ban đầu trong Downloads từng bị lưu lại ngoài ý muốn ở bước khám phá trước đây. Bản PBIP này là bản triển khai riêng từ source repo.

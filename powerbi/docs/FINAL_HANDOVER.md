# Bàn giao Power BI 5 trang

Bản hiện hành là [Full24 có dữ liệu sẵn](../reports/NYCYellowTaxi.zip). Giải nén toàn bộ và mở `NYCYellowTaxi.pbip` bằng Power BI Desktop. Bản Full24 dùng cùng phạm vi thiết kế gồm 5 trang chính và 3 trang drill-through, giao diện tiếng Anh và dữ liệu 24 tháng. [Hướng dẫn mở và cập nhật dữ liệu](../README.md)

## Nghiệm thu lịch sử trên demo4

Bản chỉnh sửa lấy từ `main` tại `332ab80`, nhánh `feature/powerbi-five-page-dashboard`. Báo cáo gồm 5 trang chính, 3 trang drill-through ẩn và 9 bookmark chuyển chế độ. Background, theme, TopoJSON Taxi Zones và phong cách vàng/xanh của nhóm được giữ. Tiêu đề biểu đồ/table dùng thuộc tính Title của visual, Segoe UI 12 pt, đậm, căn trái.

## Sản phẩm bàn giao

- [PBIP nguồn](../project/NYCYellowTaxi/NYCYellowTaxi.pbip), gồm Report và SemanticModel cùng thư mục, sử dụng PostgreSQL.
- Bản PBIX demo4 đã được xuất bằng Power BI Desktop từ bản kiểm thử có dữ liệu DDS thật. Bản này dùng dữ liệu nhập từ CSV và đã được thay thế bằng gói Full24.
- [Mapping yêu cầu đề bài và dictionary measure](ASSIGNMENT_ACCEPTANCE.md), [hướng dẫn kết nối](../README.md).

## Publication và số liệu

Database `nyc_taxi_demo4`, server cục bộ `127.0.0.1:15445`, schema `olap_run_20261206t024844_f7846aabc5`, scope `demo4`, `data_kind=dds`. Manifest MD5 `bca1294e2fcb80a70e4b6caeece63a10`. Bốn tháng nguồn là 05–06/2024 và 05–06/2025.

| Chỉ tiêu | Giá trị |
|---|---:|
| Fact theo file | 15.311.711 |
| Chuyến theo calendar ngày đón | 15.311.662 |
| Hành khách đủ điều kiện | 16.494.038 |
| Gross accepted revenue (USD) | 448.016.539,07 |
| Pickup ngoài calendar | 49 |
| Dropoff ngoài calendar | 1.486 |
| Pickup events ngoài polygon | 43.849 |
| Dropoff events ngoài polygon | 117.098 |

SQL truy vấn trực tiếp PostgreSQL ở chế độ chỉ đọc. Power BI Desktop từng mở PBIP nguồn nhưng dừng ở xác thực PostgreSQL. Để nghiệm thu phần độc lập, đã nhập 16 CSV của đúng publication trên một clone PBIP. File và manifest được xác minh SHA-256/MD5, kích thước, số dòng. Bố cục, DAX, calculated tables và relationships khớp PBIP nguồn trước khi lưu. 20 M partition truy xuất CSV thay cho PostgreSQL trong bản clone. Điều này kiểm chứng dữ liệu, phép tính và thao tác người xem trên snapshot thật. QA refresh connector PostgreSQL vẫn chờ người có quyền đăng nhập tại Desktop.

### Đối chiếu hai kỳ

| Kỳ | Doanh thu A (USD) | Doanh thu B (USD) | B−A (USD) | Biến động trips |
|---|---:|---:|---:|---:|
| 05 → 06/2024 | 106.862.790,85 | 100.076.557,87 | −6.786.232,98 | −5,09% |
| 05 → 06/2025 | 123.254.372,87 | 117.822.817,48 | −5.431.555,39 | −5,33% |

Cả hai cặp thực đều không đạt MR3. Kiểm thử fixture nhỏ có cặp đạt, rate vào/ra kỳ và năm đầy đủ. Demo4 thiếu tháng của năm nên so năm đầy đủ trả BLANK và trạng thái giải thích. Tỷ lệ boa và vận tốc theo biểu phí dùng ratio-of-sums, theo định nghĩa nguồn của nhóm.

## Kết quả nghiệm thu

- Kiểm cấu trúc theo schema PBIR công bố, 236 JSON, 504 binding, 11 tài liệu schema, 0 lỗi. Kiểm chồng lấn và giới hạn canvas từng chế độ.
- Microsoft.AnalysisServices TOM deserialize thành công 28 bảng, 125 measure, 20 relationship. Đối chiếu source và clone sau khi Power BI Desktop lưu theo định dạng chuẩn cho kết quả giống nhau về biểu thức và format của 125 measure, 7 calculated column, 7 calculated partition và 20 relationship.
- ADOMD truy vấn DAX thực trên engine của Power BI Desktop, đối chiếu SQL trên cùng publication. **28/28 ca PASS**, 1.197 phép đối chiếu giá trị, 815 dòng kết quả, 0 lỗi và 0 chênh lệch vượt tolerance. Count/key chính xác, sai số tiền 0,01 USD, tỷ lệ 1e-10, vận tốc 1e-8 mph, doanh thu/ngày 1e-6 USD. Kết quả final gồm sáu ca missing polygon bổ sung sau sửa.
- Fixture tổng hợp complete24, **10/10 ca PASS** cho MR3, rate entry/exit, B drill độc lập A, coverage 365/366 ngày, tháng rời, ngày không đủ, CBD BLANK/0 và zero trips. Fixture này dùng để kiểm logic DAX, tách biệt demo4.

| Ca | Kết quả |
|---|---|
| QA01 | PBIP mở; clone CSV nhập dữ liệu thật đạt. Direct PostgreSQL refresh chờ xác thực. |
| QA02–04 | PASS SQL–DAX tổng KPI, ngày/tháng, borough/vendor/giờ, payment. Hierarchy và cơ cấu đã hiển thị trên Desktop. |
| QA05 | PASS role và event band. Bản đồ render; drill zone 132 JFK Airport; Manhattan hai counter 0, role không có sự kiện BLANK, 264/265 giữ đúng tổng. |
| QA06–08 | PASS profile theo group/rate/distance, Top N=1/5/50, tip/speed và eligible counts. MR1 còn quyết định định nghĩa trung bình. |
| QA09–10 | PASS hai cặp thật, delta, revenue/day, volume/RPT. MR3 không đạt với hai cặp demo; fixture có cặp đạt và residual trong sai số. |
| QA11–13 | PASS so tháng/cùng kỳ, tháng thiếu, ngày lẻ, tháng rời nhau, năm thiếu, time band. Fixture năm đầy đủ bao gồm năm nhuận; ca fixture xóa riêng 29/02 chưa chạy. |
| QA14 | Kiểm trực tiếp 5 trang chính và các mode; Manhattan Event filter không đổi tổng tuyến; Top 1 chọn đúng 237→236; Xóa bộ lọc phục hồi mặc định. DT01 zone, DT02 route và DT03 month đều điều hướng và Back được. A/B chọn độc lập. Chưa kiểm mọi tổ hợp slicer chéo hoặc mọi đường vào drill. |
| QA15 | PASS SQL–DAX file/calendar, status publication và money. Desktop hiện đủ bốn tháng, Fact/calendar totals, schema và thời điểm refresh. Bảng dài dùng cuộn. Bản publication thiếu thời lượng từng bước ETL. |
| QA16 | PASS xuất và mở lại PBIX cuối bằng Desktop. P01 đã render với 15.311.662 chuyến, 16.494.038 hành khách, 448.016.539,07 USD và 5 nút sidebar. DT03 kiểm sau lần xuất đầu; DT01/DT02 kiểm lại cả trên PBIP và PBIX cuối. Package cuối giữ 8 trang, 215 visual, 9 bookmark và 3 khóa drill. |

Power BI Desktop lưu lại hai khóa drill gần nhất tại DT01 (132) và DT02 (12471246). Kiểm lại trên PBIX cuối cho thấy lần drill mới thay thế khóa đúng: zone 118 Heartland Village/Todt Hill có 70 pickup và 316 dropoff, tuyến 12461247 (236→237) có 86.933 chuyến và 1.413.468,59 USD. Không có thêm filter đã chọn ở năm trang chính. Khi lưu PBIX, Desktop chuẩn hóa 14 thuộc tính tự điều chỉnh chiều rộng cột, vẫn giữ width đã định nghĩa; phép tính, khóa, tiêu đề và nội dung visual được đối chiếu. SHA-256 của PBIX cuối là `b9ddd4ffdf708a2ee98ea4b01b497175d8c26bd861c149e95a4d5d082195ad5b`.

## Bằng chứng

- [SQL kỳ vọng](../evidence/five_pages_demo4/sql_expected.json) và [truy vấn SQL](../evidence/five_pages_demo4/sql_expected.sql).
- [DAX thực thi](../evidence/five_pages_demo4/dax_csv_runtime_queries.dax), [kết quả đối chiếu](../evidence/five_pages_demo4/dax_csv_comparison.json), [số liệu nghiệm thu](../evidence/five_pages_demo4/dax_csv_receipt.json), [nguồn và phương thức kiểm](../evidence/five_pages_demo4/dax_csv_context.json).
- [SQL ca no-polygon](../evidence/five_pages_demo4/dax_csv_counter_expected.sql), [kỳ vọng](../evidence/five_pages_demo4/dax_csv_counter_expected.json).
- [Kiểm tĩnh](../evidence/five_pages_demo4/static_validation.json), [xác minh snapshot](../evidence/five_pages_demo4/csv_snapshot_validation.json), [fixture năm đầy đủ](../evidence/five_pages_demo4/synthetic_complete24_result.json).
- [Kiểm định PBIX package](../evidence/five_pages_demo4/pbix_package_validation.json), [đồng bộ report/source](../evidence/five_pages_demo4/csv_final_report_sync.json).

## Hạn chế ghi nhận ở lần nghiệm thu demo4

1. Đăng nhập PostgreSQL trong PBIP nguồn, refresh và đối soát publication trực tiếp. PBIX snapshot chạy với dữ liệu cache, nguồn CSV là đường dẫn máy kiểm thử. Khi nhóm trưởng chuẩn bị full24, cập nhật ba tham số trong PBIP, kiểm coverage đủ 24 tháng và đối chiếu lại số trước lúc xuất bản final.
2. Chốt MR1 với người phụ trách học thuật nếu đề cần trung bình số học từng chuyến. Để tính đúng cần thêm tổng các tỷ lệ/vận tốc từng chuyến và số chuyến hợp lệ từ Fact. Task backend phải được giao riêng.
3. Các chi tiết khu vực/tuyến nhận khóa zone/route. Tháng và vai trò bổ sung lọc tại trang đích để tránh filter sai grain. DT03 nhận month key làm B khi chưa chọn B; A độc lập. Đây là báo cáo aggregate, không có danh sách từng chuyến.
4. Chưa chạy fixture phủ định riêng thiếu ngày 29/02, chưa thử mọi tổ hợp tương tác tại giao diện và chưa kiểm trên dữ liệu 24 tháng của leader.

Phạm vi bản chỉnh sửa này chỉ gồm `powerbi/`. Lịch sử triển khai, kiểm chứng và xuất bản được lưu trong các commit tương ứng; các thay đổi ETL/DDS/OLAP của nhóm được tích hợp riêng.

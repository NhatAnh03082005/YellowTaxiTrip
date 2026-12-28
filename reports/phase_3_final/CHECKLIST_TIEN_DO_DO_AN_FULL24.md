# Checklist tiến độ đồ án NYC Yellow Taxi Full24

Nhóm 2 · CSC12107 · Bản `main` tại `da9bf64` · Phạm vi 01/2024–12/2025

**Cập nhật 28/12/2026. Ước lượng 99/100 theo tiêu chí rà soát trước đó.** Ca lỗi, retry, chạy lặp trên QA và cả ba đường drill-through trên PBIX cuối đều đạt. Điểm còn lại dành cho bước mở PBIX trên máy của thành viên khác. Đây là ước lượng tiến độ theo trọng số mục 5 của đề. Quy cách Moodle và video được kiểm riêng ở cuối file.

## 1. Theo thang điểm trong đề

| Hạng mục | Trọng số | Tiến độ quy đổi | Căn cứ và phần còn cần kiểm |
|---|---:|---:|---|
| Khảo sát và phân tích dữ liệu | 5 | **5** | Word mục 2 và hồ sơ profiling mô tả ba nguồn, thay đổi schema, null, dòng trùng, ngoại lệ và quy tắc xử lý. Catalog xác nhận 24 tháng liên tục, đều `VALIDATED`. |
| Phân tích yêu cầu và thiết kế DDS | 15 | **15** | Word mục 3, Hình 2 và Bảng 7–17 có grain một chuyến được chấp nhận, sáu bảng chiều, chín quan hệ, phân cấp, khóa và định nghĩa KPI. Bảng 43 truy vết từ Parquet đến Fact và kiểm tác động bộ lọc bằng SQL. |
| Cài đặt ETL và nạp dữ liệu | 30 | **30** | Có metadata, DQ, nạp 24/24 tháng, full audit và lịch incremental. Đã tái lập ca lỗi, retry và chạy lặp trên QA cô lập, ghi trạng thái, số dòng và watermark tại từng mốc. |
| Report, OLAP và dashboard | 35 | **34** | Full24 đã công bố. Bản sao PBIX khớp mã kiểm SHA-256 với bản giao. Đã thử đủ ba đường drill-through, Back và Clear Filters. Còn xác nhận mở tệp trên máy của thành viên khác. |
| Phân tích nâng cao | 15 | **15** | MR1–MR5 có công thức, kết quả và minh chứng, gồm phân rã MR2/MR3, bảng MR4 và hai vai trò bản đồ. |
| **Tổng** | **100** | **99** | Tính `5 + 15 + 30 + 34 + 15`. Mức 80% ở nhóm yêu cầu cơ bản trong mô tả đề nằm ngoài phép cộng này. |

## 2. Checklist khảo sát, thiết kế và ETL

- [x] Khảo sát Parquet Yellow Taxi, CSV Taxi Zones và Shapefile. Có báo cáo nguồn, phân tích dị thường, quy tắc DQ và [source-to-target mapping](../../profiling/outputs/mappings/12_source_to_target_mapping.csv).
- [x] Nạp đủ hai năm 2024–2025 theo phạm vi tối thiểu trong seminar. [Catalog 24 tháng](../../data/catalog/yellow_taxi_2024_2025.csv).
- [x] Thiết kế DDS dạng sao. Date, Time và Zone có hai vai trò đón/trả. Có grain, khóa, Unknown/Not Applicable, quy tắc SCD và công thức độ đo. [Báo cáo Word, mục 3](2_23120189_23120209_23120237_23120336.docx).
- [x] Có kiến trúc Source → Staging → DDS, rồi công bố OLAP cho Power BI. Mage, PostgreSQL và dbt có mã triển khai, metadata theo batch/tệp/phiên bản, DQ và kiểm thử. Xem Hình 3–7 và mục 4–8 trong Word.
- [x] Kết quả backfill `24/24`, DDS audit PASS, 24 tệp cleanup và watermark 24. Đối soát **89.892.322** dòng nguồn thành **85.704.353** Fact, **4.187.964** cách ly nghiệp vụ, **5** dòng trùng và **0** cách ly kỹ thuật. Xem Bảng 38–42, Hình 10–11 và 16–19. [Biên bản Full24](MINH_CHUNG_NGHIEM_THU_FULL24.md).
- [x] Lịch incremental quét catalog đã xác minh, nhận tệp mới, bỏ qua tệp đồng nhất đã thành công và đưa thay đổi checksum vào luồng replacement. Hồ sơ có lượt lịch thật bỏ qua 24 tệp và ca QA nạp mới rồi chạy lại giữ nguyên 6 dòng Fact, watermark 2. [Quy trình lịch](../../docs/etl_design/INCREMENTAL_DISCOVERY.md).
- [x] Ca phục hồi thật có batch 24 → 25 → 26. Ca gài lỗi QA có Bảng 35a, đối chiếu đúng Parquet gốc, khôi phục 3 dòng, giữ khóa hai dòng còn lại. Báo cáo mô tả LSET/CET, commit watermark sau tests và đối soát, cleanup sau commit. [Hồ sơ QA](../../docs/etl_design/PIPELINE_REPAIR_ACCEPTANCE.md).
- [x] Các sửa đổi sau phản biện đã vào bản `da9bf64`. 65 kiểm thử hồi quy và fixture PostgreSQL đã đạt ở các lượt rà trước. Lượt ngày 28/12 tái lập toàn bộ kịch bản phục hồi và chạy lặp bằng Mage, dbt và PostgreSQL QA.
- [x] Chạy [harness QA](../../tests/run_pipeline_repair_e2e.py) trên hai tệp Parquet tổng hợp, mỗi tệp ba chuyến. PostgreSQL QA dùng lưu trữ tạm, không dùng volume Full24. Ca này gài ngoại lệ sau khi dựng Fact và trước khi test, sau đó giả lập mất Staging. Kết quả chi tiết ở mục 5.

## 3. Checklist từng yêu cầu phân tích

| Trạng thái | Đề yêu cầu | Bằng chứng trên bản hiện tại |
|---|---|---|
| [x] CB1 | Số chuyến và khách theo ngày → tháng → năm | Overview, Hình 24 và phân cấp Calendar. Bảng 43 có ví dụ lọc khu vực đón 186 còn 1 chuyến, 22,70 USD trong mẫu ba dòng. |
| [x] CB2 | Doanh thu theo khu vực, vendor và thời điểm | Day & Hour, Hình 25b. Manhattan + CMT + 05/2025 khớp SQL/DAX với 758.025 chuyến và 18.456.535,18 USD. Word ghi rõ vendor theo dữ liệu 2024–2025, VTS thuộc mẫu lịch sử. |
| [x] CB3 | Phương thức thanh toán theo khu vực và tháng | Revenue Mix, Hình 25a, biểu đồ và ma trận theo tháng/borough/phương thức. |
| [x] CB4 | Lượt đón và trả theo giờ, thứ và tháng | Map & Activity, Hình 26a và 26c, có role PICKUP/DROPOFF, khung giờ, ma trận giờ × thứ và chuỗi tháng. |
| [x] CB5 | Nhóm khách theo biểu phí và cự ly | Passengers, Hình 27a. Phân nhóm 1, 2–4, 5+ và giải thích dải theo dặm, điều kiện tính tổng khách. |
| [x] CB6 | Dashboard hoạt động theo khu vực | Zones & Routes có lọc borough, bản đồ theo zone và Zone Activity Details. |
| [x] CB7 | Top N tuyến phổ biến | Top Routes, Hình 26b, tuyến có hướng. Top 5 đã đối chiếu bằng SQL và mô hình PBIX với 2.093.137 chuyến. |
| [x] CB8 | Tổng doanh thu | Overview và Coverage & Audit. Tổng theo lịch đón là 2.474.240.601,19 USD. Word giải thích khác biệt giữa lịch phân tích và 24 tệp nguồn. |
| [x] MR1 | Boa và tốc độ trung bình theo biểu phí | Tips & Speed, Hình 27b. Trung bình theo chuyến đủ điều kiện, toàn kỳ 26,34% và 10,90 mph. Tooltip và mẫu số đã sửa. |
| [x] MR2 | So doanh thu tháng 5 và 6, giải thích nguyên nhân | Hình 25c. Tháng 06/2025 giảm 5.431.575,32 USD so với 05/2025. Phân rã lượng chuyến và doanh thu/chuyến bằng waterfall. |
| [x] MR3 | Doanh thu tăng, số chuyến gần như ổn định | Hình 25d. Cặp 11→12/2024 có chuyến tăng 0,42%, doanh thu tăng 3.374.992,36 USD. Có phân rã cơ cấu và mức tăng trong từng biểu phí. |
| [x] MR4 | So tháng trước, tháng cùng kỳ và cả năm | Bảng 44 báo cáo doanh thu và số chuyến của hai kỳ, chênh lệch tuyệt đối/% và điều kiện đủ dữ liệu để so năm. |
| [x] MR5a | Bản đồ lượt đón/trả theo khu vực | Hình 26a và 26c có cả hai vai trò với nhãn phạm vi rõ ràng. |
| [x] MR5b | Doanh thu theo quận/tháng và xu hướng theo giờ | Hình 25a–b có ma trận borough × tháng và đồ thị giờ/khung giờ. |

Nguồn đối chiếu chức năng gồm [PBIX Full24](../../powerbi/reports/NYCYellowTaxi.pbix), [mapping đề bài và Power BI](../../powerbi/docs/ASSIGNMENT_ACCEPTANCE.md), [SQL phân tích](../../olap/queries/analysis.sql) và [bộ hình](../report_assets). SQL có `ROLLUP`, `CUBE` và `GROUPING SETS`. PBIX hiện có mô hình dữ liệu nhúng và mở đầu ở Overview. Số liệu nghiệm thu của bản đã xuất là **731 ngày, 85.704.301 chuyến, 94.833.399 khách đủ điều kiện và 2.474.240.601,19 USD**.

## 4. Checklist seminar cuối, demo và hồ sơ nộp

- [x] Có ví dụ grain → dữ liệu nguồn → Fact → công thức → thay đổi khi lọc. Có minh chứng riêng cho backfill thật, incremental QA, chạy lặp và retry. Hình và bảng nằm cạnh nội dung tương ứng trong Word.
- [x] Word có mã nhóm, MSSV, họ tên, phân công, đánh giá thành viên và cả nhóm. Tên Word theo mẫu, kèm PBIX và ảnh minh chứng trong repo.
- [x] Mở bản sao **đúng PBIX sẽ nộp** bằng dữ liệu đã lưu. Đối chiếu Overview, Tips & Speed và Coverage & Audit. Cả ba đường drill-through khu vực, tuyến và kỳ nhận đúng bộ lọc. Back về đúng trang nguồn, Clear Filters trả về số tổng Full24. Xem kết quả bên dưới.
- [ ] Mở tệp PBIX trên máy của một thành viên khác để xác nhận khả năng bàn giao. Lượt thử ngày 28/12 chạy trên máy hiện tại với bản sao khớp SHA-256.
- [ ] Nếu trình bày **refresh từ PostgreSQL bằng tài khoản riêng**, kiểm `USAGE` schema, `SELECT` view MR1 và xác nhận KPI sau refresh. Code cấp quyền đã có và đã qua QA cô lập. Đây là bước xác nhận môi trường nếu demo cần truy cập nguồn.
- [ ] Kiểm mục nộp của lớp, hạn cụ thể, tên gói và yêu cầu video. Nếu gửi video qua Drive, đặt link ở đầu Word và thử quyền xem. Mốc 20/12 trong seminar cuối được nêu cho Final Mini-project và minh chứng điểm cộng. Sau khi nộp, lưu xác nhận Moodle.

## 5. Kết quả chạy QA và PBIX ngày 28/12/2026

| Mốc PostgreSQL QA | Batch và trạng thái | Fact | Staging | Watermark và batch thành công gần nhất |
|---|---|---:|---:|---|
| Đã nạp tệp thử 05/2024 vào Staging | 2 `STAGED` | 0 | 3 | 0, chưa có batch thành công |
| Fact đã dựng, ngay trước ngoại lệ | 2 `DBT_RUNNING` | 3 | 3 | 0, chưa có batch thành công |
| Sau ngoại lệ | 2 `FAILED` | 3 | 3 | 0, chưa có batch thành công |
| Sau mô phỏng Fact dang dở và mất Staging. Phiên bản tệp thay đổi bị từ chối | 2 `FAILED` | 2 | 0 | 0, chưa có batch thành công |
| Retry từ đúng Parquet gốc, giữ khóa của hai dòng có sẵn, 15 tests đạt, đối soát và cleanup đạt | 3 `SUCCESS` | 3 | 0 | 1, batch 3 |
| Nạp thêm tệp thử 06/2024, 15 tests đạt | 5 `SUCCESS` | 6 | 0 | 2, batch 5 |
| Chạy lặp qua controller và hai lượt Mage | Mage batch 7 và 8 `CANCELLED`; đầu ra `SKIPPED` | 6 | 0 | 2, batch 5 |

Log kết thúc bằng `REPAIR_E2E_PASS`. Hai lượt Mage ghi nhận **0** lần gọi ghi Staging, **0** lần gọi dbt và **0** lần gọi cleanup. Các container và mạng tạm của lần chạy đã được dừng và thu dọn.

| Tương tác trên bản sao PBIX khớp bản cuối | Kết quả |
|---|---|
| Bản đồ → **Zone Details** | JFK Airport, `LocationID=132`, hiển thị 3.823.903 lượt đón và 878.729 lượt trả. Back về Map & Activity. |
| Top Routes → **Route Details** | Tuyến Upper East Side South `[237]` → Upper East Side North `[236]`, khóa `12471246`, có 568.466 chuyến và 8.976.430,14 USD. Back về Top Routes. |
| Monthly Summary → **Period & Revenue Details** | Menu drill-through truyền 01/2024 vào kỳ B. Nút Period Details truyền 02/2024 vào kỳ B, với 2.964.701 chuyến và 80.918.380,03 USD. Chọn A = 01/2024 cho chênh lệch 672.174,46 USD. Back về Overview. |
| **Clear Filters** trên Overview | Năm 2025 có 45.300.319 chuyến. Sau khi xóa bộ lọc, năm về All và số chuyến trở lại 85.704.301. |
| KPI bản sao | Tips & Speed hiện 26,3% và 10,90 mph. Coverage & Audit hiện 85.704.353 Fact theo tệp, 52 lượt đón và 800 lượt trả ngoài lịch tương ứng. |

SHA-256 của PBIX gốc và bản sao là `7396fcb4ad87ff6eb10675f2ba6e1d115231315442479921c269597c0aa28670`. PBIX được mở bằng dữ liệu đã nhập. Đối chiếu Full24 bằng truy vấn chỉ đọc sau QA xác nhận lượt tổng và kiểm định DDS vẫn `SUCCESS`, 24 tệp, watermark 24, batch cuối 26, 731 ngày và tổng doanh thu 2.474.240.601,19 USD. Không chạy lại backfill hoặc refresh dữ liệu.

**Căn cứ chấm.** Đề `cq_BI_PROJECT_LAB_2627.pdf` và bản Markdown tương ứng, mục 3–5. `Yeu_cau_do_an_va_noi_dung_3_buoi_seminar.md`, mục 3.2, 4–9, 11–13, 17–20. `Tom_tat_seminar_buoi_cuoi.md`, mục 1–3 và 6. NDS, SSIS hay chatbot là nội dung tham khảo, minh họa hoặc bonus trong ghi chú seminar.

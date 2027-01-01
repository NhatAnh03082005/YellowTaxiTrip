# Checklist đối chiếu đồ án NYC Yellow Taxi Full24

Đối chiếu [báo cáo Word 67 trang](2_23120189_23120209_23120237_23120336.docx) với **Đề đồ án CSC12107**, **Yêu cầu đồ án và nội dung 3 buổi seminar** và **Tóm tắt từ video seminar buổi cuối**. Số trang là số in trong bản Word đã đối chiếu. **Đạt** nghĩa là có nội dung và minh chứng phù hợp trong hồ sơ dự án. **Cần bổ sung** hoặc **Chưa xác nhận** cho biết phần còn thiếu trong Word hoặc công việc cần xác nhận khi bàn giao.

## Khảo sát nguồn và thiết kế DDS

| Yêu cầu | Đánh giá | Trang trong báo cáo |
|---|---|---|
| Mô tả ba nguồn dữ liệu gốc và cách liên kết | **Đạt.** Có Yellow Taxi Parquet, Taxi Zone CSV và Shapefile. Bảng 3 và Hình 1 giải thích cách dùng `LocationID` cho khu vực đón và trả. | **10** |
| Khảo sát cấu trúc, kiểu dữ liệu, miền giá trị và thay đổi schema | **Đạt.** Khảo sát 18 tệp tháng 01 từ 2009–2026, tổng 157.323.109 dòng. Bảng 4–5 ghi mẫu 01/2011 là mẫu sớm nhất quan sát có cả hai mã khu vực và giải thích cột CBD. Chi tiết từng cột có trong [hồ sơ profiling](../../profiling/outputs/profiles). | **9–12** |
| Thống kê NULL, giá trị sai, ngoại lệ và trùng trong dữ liệu thô | **Đạt.** Bảng 6 nêu ví dụ thiếu số khách, chênh lệch tiền, tốc độ cực trị, dòng trùng và ngày ngoài kỳ. [Kết quả theo từng tệp và quy tắc](../../profiling/outputs/anomalies/10_anomaly_summary.csv) bổ sung số liệu chi tiết. | **12–13** |
| Dùng kết quả khảo sát để xây quy tắc DQ và ánh xạ nguồn–đích | **Đạt.** Bảng 29–31 mô tả kiểu chuẩn, ánh xạ nguồn sang Canonical và DDS, điều kiện cảnh báo, cách ly và giữ dữ liệu. | **13, 34–37** |
| Chọn và triển khai tối thiểu hai năm dữ liệu | **Đạt.** Full24 bao phủ 01/2024–12/2025. Bảng 39–41 và Hình 17–19b cho thấy 24/24 tháng thành công, cleanup hoàn tất và lượt tổng đã đóng. | **9, 48–52** |
| Chốt quy trình nghiệp vụ, độ mịn và khóa của Fact | **Đạt.** Một dòng Fact là một bản ghi chuyến nguồn được chấp nhận. Có khóa đại diện `trip_key` và ràng buộc duy nhất trên `source_record_key`. | **13–14** |
| Thiết kế lược đồ sao và các chiều đóng nhiều vai trò | **Đạt.** Hình 2 thể hiện sáu bảng chiều và chín quan hệ logic. Date, Time và Zone có hai vai trò đón và trả. | **15–16, 23** |
| Có phân cấp chiều, thành viên kỹ thuật và chiến lược SCD | **Đạt.** Có từ điển sáu chiều, phân cấp ngày và quy tắc Unknown/Not Applicable. Zone, Vendor, Payment Type và Rate Code cập nhật theo SCD Type 1. | **16–20** |
| Định nghĩa độ đo, khả năng cộng gộp và phạm vi doanh thu | **Đạt.** Bảng 15 nêu công thức và điều kiện tính. Doanh thu mặc định theo khu vực đón. Các tỷ lệ và giá trị trung bình được tính lại theo ngữ cảnh lọc. | **20–21, 62, 64** |
| Truy vết một ví dụ từ dữ liệu gốc đến Fact, KPI và bộ lọc | **Đạt.** Bảng 43 đối chiếu ba dòng Parquet với Fact, tính 72,75 USD cho ba chuyến và 24,25 USD/chuyến. Lọc khu vực đón 186 còn một chuyến và 22,70 USD, khớp SQL. | **54** |

## ETL, metadata và kiểm thử

| Yêu cầu | Đánh giá | Trang trong báo cáo |
|---|---|---|
| Kiến trúc Source → Staging → DDS | **Đạt.** Hình 3 và Bảng 18 ghi trách nhiệm từng tầng, vị trí xử lý DQ và lớp OLAP hậu xử lý. | **24–25** |
| Dựng môi trường và triển khai quy trình Mage kết hợp dbt | **Đạt.** Có PostgreSQL/PostGIS và Mage trên Docker, bốn pipeline Mage, sơ đồ 11 block của luồng chính và cấu hình chạy. | **25–33** |
| Lưu metadata vận hành và truy vết theo batch, file và phiên bản | **Đạt.** Có checksum, schema version, số dòng nguồn, metadata bước chạy, trạng thái, mã lỗi và watermark. Bảng 28, 30 và 35 mô tả cơ chế lưu và sử dụng. | **32–35, 44** |
| Nạp Raw/Canonical vào Staging và ánh xạ sang DDS | **Đạt.** Có đọc Parquet theo lô, chuẩn hóa kiểu, kiểm tra receipt và phạm vi batch trước khi chuyển STAGED. | **33–35** |
| Nạp bảng chiều, tra khóa đại diện, nạp Fact và cách ly | **Đạt.** Có nạp chiều, tra khóa qua mapping, upsert Fact theo định danh nguồn và lưu các nhóm cách ly theo phiên bản tệp. | **35–39** |
| Xử lý dị thường và bản trùng có quy tắc | **Đạt.** Phân biệt lỗi kỹ thuật, cách ly nghiệp vụ, bản trùng, cảnh báo và dòng được chấp nhận. Giữ dòng có số thứ tự nguồn thấp nhất trong nhóm trùng chính xác của cùng tệp. | **35–37, 46–47** |
| Đối soát số dòng và tiền trước khi chốt | **Đạt.** Có đối soát Source–Canonical–Fact–Quarantine và kiểm tra fare, tip, total. Bảng 38–41 ghi kết quả Full24 với 89.892.322 dòng nguồn và 85.704.353 dòng Fact. | **39–40, 48–51** |
| Chạy kiểm thử nguồn, Staging và DDS | **Đạt.** Có kiểm tra khóa, tính duy nhất, phạm vi, điều kiện KPI và cân bằng số liệu. Hình 16 ghi 15 kiểm thử batch đạt. Hình 18 ghi full audit đạt. | **40, 46–48, 51** |
| Cài nạp tăng dần và cập nhật LSET/CET đúng điều kiện | **Đạt.** Lịch quét catalog đã xác minh, nhận tệp còn thiếu hoặc đến muộn, bỏ qua phiên bản đã nạp và chờ duyệt khi checksum thay đổi. Chốt SUCCESS và watermark sau khi tests và đối soát đạt. | **32–33, 38–42** |
| Có minh chứng lịch tự động và ca nạp tệp mới | **Đạt.** Hình 12 ghi lịch tháng trên Windows Task Scheduler. Hình 20 ghi ca QA nhận tệp mới. Hình 21 ghi lượt lặp bỏ qua tệp đã xử lý. | **41–42, 52–53** |
| Kiểm thử end-to-end, chạy lặp và bảo toàn dữ liệu | **Đạt trên QA.** Có lượt nạp tệp mới và lượt lặp qua controller và Mage, giữ 6 Fact và watermark 2. Hình 17–19b xác nhận riêng kết quả lượt Full24. | **46–48, 51–53** |
| Thử lỗi và retry, ghi trạng thái, số dòng và watermark | **Đạt.** Bảng 35a ghi ca mô phỏng mất Staging và retry đúng Parquet trên QA. Bảng 42 và Hình 19a, 22 ghi chuỗi phục hồi thật 24 → 25 → 26 của tệp 12/2025. | **46, 50, 52–53** |
| Giải thích tối ưu và có số đo vận hành | **Đạt.** Có quyết định về streaming, phân loại dùng chung, thời gian chạy và dung lượng, cùng log và số liệu theo tháng. | **42–45, 48–51** |

## OLAP, Power BI và các yêu cầu phân tích

| Yêu cầu | Đánh giá | Trang trong báo cáo |
|---|---|---|
| Dựng OLAP từ DDS, kiểm định trước công bố và kết nối Power BI | **Đạt.** Có quy trình kiểm tra phạm vi, đối chiếu số liệu và công bố snapshot. Hình 23 xác nhận Full24 có 24 tệp và 731 ngày. | **42, 53** |
| Minh họa phép OLAP và tương tác drill-through | **Đạt.** Overview có roll-up và drill-down, các bộ lọc minh họa slice/dice. Hình 29 ghi ba đường drill-through. Ví dụ `ROLLUP`, `CUBE` và `GROUPING SETS` nằm trong [SQL phân tích](../../olap/queries/analysis.sql). | **54, 56, 65** |
| **CB1** – Thống kê chuyến và hành khách theo ngày, tháng, năm | **Đạt.** Overview có phân cấp thời gian và số liệu Full24. | **54, Hình 24** |
| **CB2** – Doanh thu theo khu vực, nhà cung cấp và thời điểm | **Đạt.** Có bộ lọc thời gian, borough và vendor. SQL cho ví dụ Manhattan, CMT, 05/2025 với 758.025 chuyến và 18.456.535,18 USD. Hình 25b thể hiện phạm vi Full24. | **56, Hình 25b** |
| **CB3** – Số chuyến theo thanh toán, khu vực và tháng | **Đạt.** Có biểu đồ và ma trận số chuyến theo phương thức thanh toán, borough và tháng. | **55, Hình 25a** |
| **CB4** – Số lượt đón và trả theo khung giờ, thứ và tháng | **Đạt.** Có hai vai trò đón/trả, biểu đồ theo khung giờ và tháng, ma trận giờ × thứ. | **59–60, Hình 26a và 26c** |
| **CB5** – Nhóm khách 1, 2–4 và 5+ theo biểu phí và cự ly | **Đạt.** Có phân nhóm hành khách và các dải khoảng cách theo dặm, kèm điều kiện tính tổng số khách. | **61, Hình 27a** |
| **CB6** – Dashboard hoạt động theo quận hoặc khu vực | **Đạt.** Zones & Routes có bộ lọc khu vực, bản đồ theo Taxi Zone và trang chi tiết theo khu vực. | **59–60, 65** |
| **CB7** – Top N tuyến phổ biến | **Đạt.** Top Routes xếp hạng cặp khu vực đón → trả có hướng. Có ảnh Top 10 và số liệu đối chiếu Top 5. | **60, Hình 26b** |
| **CB8** – Tổng doanh thu | **Đạt.** Overview ghi 2.474.240.601,19 USD theo lịch đón. Coverage & Audit giải thích phạm vi tệp so với phạm vi lịch. | **54, 63–64** |
| **MR1** – Boa và tốc độ trung bình theo biểu phí | **Đạt.** Có công thức cấp chuyến, số chuyến đủ điều kiện và kết quả trung bình 26,34% và 10,90 mph trên toàn kỳ. | **20–21, 62, Hình 27b** |
| **MR2** – So doanh thu tháng 5 và tháng 6, giải thích biến động | **Đạt.** Có so sánh 05/2025–06/2025 và phân rã ảnh hưởng của số chuyến, doanh thu mỗi chuyến. | **57, Hình 25c** |
| **MR3** – Giải thích doanh thu tăng khi số chuyến gần như ổn định | **Đạt.** Cặp 11–12/2024 có số chuyến tăng 0,42%. Báo cáo phân rã biến động theo cơ cấu biểu phí và doanh thu mỗi chuyến trong từng biểu phí. | **58, Hình 25d** |
| **MR4** – So doanh thu và số chuyến với tháng trước và năm trước | **Đạt.** Bảng 44 có tháng liền trước, cùng tháng năm trước và hai năm đủ 12 tháng, kèm chênh lệch tuyệt đối và tỷ lệ. | **58, Bảng 44** |
| **MR5a** – Bản đồ lượt đón và trả theo khu vực | **Đạt.** Có ảnh minh chứng cho cả hai vai trò và ghi riêng lượt thiếu polygon. | **59–60, Hình 26a và 26c** |
| **MR5b** – Doanh thu theo quận qua các tháng và xu hướng theo khung giờ | **Đạt.** Có ma trận borough theo tháng và biểu đồ doanh thu theo giờ, khung giờ. | **55–56, Hình 25a–b** |

## Hình thức báo cáo và bàn giao

| Yêu cầu | Đánh giá | Trang trong báo cáo |
|---|---|---|
| Ghi mã nhóm, MSSV, họ tên, phân công và đánh giá từng thành viên | **Đạt.** Bìa ghi Nhóm 2. Trang thông tin có đủ bốn thành viên, phần việc và đánh giá từng người. Tên tệp dùng mã nhóm và bốn MSSV hiện có. | **Bìa, 2** |
| Đánh giá chung của cả nhóm | **Cần bổ sung trong Word.** Trang 2 có đánh giá từng người. Kết luận ở trang 65 tổng hợp kết quả kỹ thuật. Chưa thấy đoạn đánh giá riêng về công việc và kết quả chung của nhóm. | **2** là vị trí bổ sung, đối chiếu **65** |
| Bàn giao Word, PBIX và mở thử trên máy khác | **Có Word và PBIX.** [PBIX Full24](../../powerbi/reports/NYCYellowTaxi.pbix) đã có minh chứng drill-through trên máy dự án. Theo [checklist tiến độ](CHECKLIST_TIEN_DO_DO_AN_FULL24.md), bước mở thử trên máy thành viên khác còn chờ xác nhận. | **42, 65** cho minh chứng trên máy dự án |
| Đóng gói theo mã nhóm, video nếu lớp yêu cầu và nộp Moodle | **Chưa xác nhận.** Cần đối chiếu quy cách và hạn của lớp thực hành. Nếu gửi video qua Drive, đặt liên kết và kiểm tra quyền xem. Bản Word hiện chưa có liên kết video ở đầu. | **Bìa–tr. 2** là vị trí chèn liên kết nếu áp dụng. Xác nhận nộp nằm trong Moodle. |

**Căn cứ đối chiếu.** Đề CSC12107, mục 3–5. Yêu cầu đồ án và nội dung 3 buổi seminar, mục 3.2, 4–8, 11–13 và 17–20. Tóm tắt từ video seminar cuối, mục 1–3 và 6. Các ví dụ về SSIS, NDS, khai phá dữ liệu và chatbot trong bài giảng hoặc seminar là tài liệu tham khảo cho checklist này.

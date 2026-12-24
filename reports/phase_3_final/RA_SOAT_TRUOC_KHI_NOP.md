# Rà soát báo cáo NYC Yellow Taxi trước khi nộp

Nhóm 2 · CSC12107 · Phạm vi Full24 từ 01/2024 đến 12/2025

## Tệp nộp

- [Báo cáo Word theo mã nhóm và MSSV](2_23120189_23120209_23120237_23120336.docx).
- [NYCYellowTaxi.pbix](../../powerbi/reports/NYCYellowTaxi.pbix) đã xuất từ Power BI Desktop. Kiểm tra cấu trúc tệp xác nhận có mô hình dữ liệu lưu trong tệp, 5 trang chính, 3 trang chi tiết và các nhãn MR1 theo chuyến. Để nghiệm thu bản nộp, mở trực tiếp PBIX, giữ bộ lọc ở **All** và đối chiếu số liệu bên dưới.
- [Ảnh minh chứng](../report_assets) đã được chèn vào Word tại các mục tương ứng.

| Trang | Giá trị đối chiếu toàn kỳ |
|---|---|
| **Overview** | 24 tháng, 85.704.301 chuyến, 94.833.399 hành khách đủ điều kiện, doanh thu 2.474.240.601,19 USD |
| **Riders & Operations → Tips & Speed** | Boa thẻ trung bình 26,3%, tốc độ trung bình 10,90 mph. Đối chiếu thêm 61.025.126 chuyến đủ điều kiện tính boa và 83.726.682 chuyến đủ điều kiện tính tốc độ |
| **Coverage & Audit → Scope** | Publication `full24`, 24 tệp nguồn, 85.704.353 dòng Fact theo tệp. Có 52 chuyến có ngày đón ngoài lịch phân tích |

## Đối chiếu yêu cầu trong đề

| Yêu cầu | Minh chứng trong Word | Điểm nên bổ sung |
|---|---|---|
| Khảo sát nguồn và dị thường | Mục 2, ba nguồn dữ liệu, thay đổi schema, null, trùng, ngoại lệ ngày giờ và tiền | Đủ |
| Thiết kế DDS | Mục 3, một Fact, sáu bảng chiều, chín quan hệ và công thức KPI | Đủ |
| Kiến trúc, metadata, nạp và kiểm thử | Mục 4–10, luồng Source → Staging → DDS, bốn pipeline Mage, DQ, đối soát, 15 batch tests và đủ 24 tháng | Tóm tắt ca phục hồi bằng bảng ba trạng thái |
| CB1 và CB8 — Chuyến, khách và doanh thu | Hình 24 và Bảng 43, phân cấp năm–tháng–ngày, KPI toàn kỳ và truy vết Fact | Thêm kết quả SQL đối chiếu khi đổi bộ lọc trên mẫu ba dòng |
| CB2 — Doanh thu theo borough, vendor và thời gian | Hình 25b, lọc borough đón và vendor, có báo cáo theo ngày/giờ | Thêm ví dụ chọn một borough và vendor kèm số liệu |
| CB3 — Thanh toán theo khu vực và tháng | Hình 25a, biểu đồ cơ cấu và ma trận theo tháng | Đủ |
| CB4, CB6 và MR5a — Đón/trả theo thời gian và khu vực | Hình 26a, bản đồ, khung giờ, ma trận giờ × thứ và xu hướng tháng | Thêm trạng thái **DROPOFF** bên cạnh minh chứng **PICKUP** |
| CB5 — Nhóm hành khách theo biểu phí và cự ly | Hình 27a, nhóm 1, 2–4, 5+ và các nhóm ngoại lệ | Đủ |
| CB7 — Top N tuyến có hướng | Hình 26b, Top 10 theo số chuyến | Đổi **Top N = 5** trong demo để thể hiện tương tác |
| MR1 — Boa và tốc độ trung bình | Hình 27b, trung bình số học theo chuyến đủ điều kiện và các mẫu số | Đối chiếu các KPI trực tiếp trên PBIX đã xuất |
| MR2 và MR3 — Giải thích biến động doanh thu | Hình 25c–d, so tháng 05/2025–06/2025, ca 11/2024–12/2024 và phân rã biến động | Đủ |
| MR4 — So tháng trước, cùng kỳ và cả năm | Mục 10.6.2 có ba phép so sánh và điều kiện đủ độ phủ | Trình bày thêm bảng 3 dòng để dễ thấy giá trị hai kỳ và chênh lệch |
| MR5b — Doanh thu theo borough, tháng và khung giờ | Hình 25a–b có ma trận tháng, biểu đồ ngày/giờ và khung giờ | Đủ |

## Checklist theo seminar

- [x] Trang đầu có nhóm, MSSV, họ tên, phân công và đánh giá thành viên. Tên Word theo quy cách mã nhóm–MSSV.
- [x] Có ví dụ từ Parquet → Fact → KPI. Bảng 43 tính tay 3 chuyến, 72,75 USD và 24,25 USD/chuyến.
- [ ] Tăng khả năng kiểm chứng ví dụ bằng cách giữ đúng ba dòng của Bảng 43, lọc thêm `PULocationID = 186` rồi ghi SQL và kết quả **1 chuyến, 22,70 USD**.
- [x] Tách backfill thật và incremental QA. Hình 12 ghi lịch Windows 07:00 ngày 1 mỗi tháng. Hình 20–21 ghi lượt nạp mới và lượt chạy lặp giữ 6 dòng Fact cùng watermark 2.
- [ ] Ghi rõ bước làm mới catalog đã xác minh là công việc riêng trước khi lịch quét và nạp. Xem [quy trình incremental](../../docs/etl_design/INCREMENTAL_DISCOVERY.md).
- [x] Báo cáo mô tả ca gài lỗi trong môi trường cô lập ở mục 10.2 và chuỗi phục hồi backfill thật 24 → 25 → 26 ở mục 10.5, Bảng 42 và Hình 22.
- [ ] Bổ sung bảng trước lỗi, sau lỗi và sau retry cho ca cô lập. Dùng [hồ sơ kiểm thử phục hồi](../../docs/etl_design/PIPELINE_REPAIR_ACCEPTANCE.md) để ghi trạng thái batch, số dòng và watermark có bằng chứng. Ca thử phục hồi đủ 3 dòng gốc từ 2 dòng còn lại và giữ khóa của hai dòng đó.
- [ ] Mở PBIX trong Power BI Desktop để kiểm tra dữ liệu đã lưu, điều hướng và số liệu ở bảng đối chiếu.
- [ ] Kiểm tra quy cách Moodle của lớp thực hành. Nếu yêu cầu một gói nộp, nén Word và PBIX theo mã nhóm. Nếu video gửi qua Drive, đặt link thật ở đầu Word và cấp quyền xem cho giảng viên.

Nguồn đối chiếu gồm đề CSC12107, ghi chú ba buổi seminar, ghi chú seminar cuối, [mapping yêu cầu Power BI](../../powerbi/docs/ASSIGNMENT_ACCEPTANCE.md) và [SQL phân tích](../../olap/queries/analysis.sql).

# Checklist đối chiếu góp ý của Phương, Việt và Đức

**Nhóm 2 · CSC12107 · Full24, 01/2024–12/2025 · Bản được rà `3648660`**

**Sau khi sửa.** Word đã có kết quả mẫu, bảng phục hồi QA, bảng MR4, số đối chiếu CB2 và ảnh DROPOFF. PBIX được xuất lại với ba tooltip MR1 đã sửa và thẻ doanh thu Overview/Day & Hour tách nhóm hàng nghìn bằng khoảng trắng. Fixture đối soát đạt và quyền đọc MR1 đã được kiểm với role cô lập. Phần bên dưới lưu các phát hiện tại commit được rà. Cần xác nhận riêng nếu demo có refresh bằng reader thực tế hoặc khi chốt nộp trên Moodle.

**Kết luận.** Báo cáo và dự án hiện có đủ phạm vi hai năm, các thành phần kho dữ liệu, tám yêu cầu cơ bản và năm yêu cầu mở rộng, kể cả hai ý của MR5. Ba lỗi đã xác nhận là **tooltip MR1 còn công thức cũ**, **tham chiếu Bảng 25 sai ở mục 10.3** và **fixture đối soát thiếu `var`**. Dấu phân cách tiền ở Hình 24 và 25b cũng sai cách trình bày. Quyền đọc MR1 là vấn đề có điều kiện khi refresh bằng tài khoản riêng. Các góp ý còn lại chủ yếu tăng khả năng kiểm chứng, chuẩn bị demo và chốt hồ sơ nộp.

## 1. Góp ý nào đúng, góp ý nào cần điều chỉnh

| Góp ý | Thành viên | Kết luận và căn cứ |
|---|---|---|
| Tooltip MR1 mô tả tỷ lệ của hai tổng | Đức, Việt. Phương đề cập nhãn và mẫu số | **Đúng, lỗi còn tồn tại.** Kiểm tra trực tiếp ba visual `2615664cfe9498d3f479`, `50bcdd2b3d0c8910a662`, `0b6efd2a1cb1de6cc81a`. Tooltip giống nhau trong PBIP và PBIX, cùng ghi công thức cũ. DAX nguồn và Word đã dùng trung bình theo chuyến. Chỉ sửa diễn giải và làm rõ mẫu số, giữ công thức đã kiểm chứng. Cước và thời lượng cộng dồn có thể giữ làm số hỗ trợ đối chiếu. |
| Chuẩn hóa tiền ở thẻ Revenue | Việt, Đức | **Đúng về hiển thị.** Hình 24 và 25b ghi `$2.474.240.601.19`, trong khi bảng cùng trang ghi `$2,474,240,601.19`. SQL cũng xác nhận `2474240601.19`. Kiểm lại trên Desktop, thống nhất định dạng tiếng Anh và chụp lại ảnh bị ảnh hưởng. |
| Fixture đối soát lỗi `var` | Đức, Việt | **Đúng, đã tái hiện.** Chạy bằng môi trường dbt và nhận `'var' is undefined` ngay khi dựng Jinja, trước khi gửi SQL đến PostgreSQL. Đây là lỗi harness kiểm thử. Fixture hiện có phù hợp nhánh mặc định `dbt_minimal_mode=false`. Ca này cần chạy lại sau sửa trên QA. Kết quả này chưa chứng minh số liệu Full24 sai. |
| Mục 10.3 chỉ sai Bảng 25, Bảng 37 lặp tiêu đề | Việt | **Đúng với Bảng 25.** Câu giải thích sau Bảng 36 phải dẫn **Bảng 36**. Bảng 25 nói về tổ hợp cấu hình Staging. Phần đầu Bảng 37 lặp hàng tiêu đề trên trang sau để tiếp tục bảng. Chỉ sửa nếu phát hiện định dạng lệch khi xem bản in cuối. |
| Thiếu quyền `SELECT` trên view MR1 khi refresh | Phương, Đức, Việt | **Đúng có điều kiện.** `--reader-role` cấp quyền trên schema snapshot và `olap.reporting_publication`. Script MR1 tạo view riêng trong `olap` và chưa cấp quyền view cho reader. Power Query có nhánh điền `null` cho các cột MR1 khi không thấy view. Tài khoản `nyc_taxi` kiểm tra lần này đọc được view và SQL có số, còn quyền của tài khoản Power BI riêng phải kiểm bằng chính tài khoản đó. PBIX Import đã lưu dữ liệu, nên ca mở và xem file có thể dùng dữ liệu nhúng. |
| Hướng dẫn refresh và SQL dùng để nghiệm thu | Đức, Việt, Phương | **Đúng, thiếu hướng dẫn ở Word.** Mục 8.4 mới giải thích publication. README đã nêu tham số và script MR1. Bổ sung cách tra `snapshot_schema`, đặt `Server`, `Database`, `ReportingSchema`, chuẩn bị MR1 và kiểm quyền. `powerbi/docs/analysis.sql` vẫn ghim schema cũ và công thức tỷ lệ của hai tổng. Đánh dấu là SQL lịch sử và trỏ nghiệm thu Full24 tới `olap/queries/analysis.sql`, chọn nhánh MR1 theo chuyến cho chính snapshot đó. Định nghĩa và hash demo4 trong bàn giao đã nằm dưới mục lịch sử, chỉ cần giữ ngữ cảnh rõ khi trích dẫn. |
| Ai tải, xác minh và cập nhật catalog | Cả ba | **Đúng, cần làm rõ vận hành.** Mục 5.1, 8.3 và 11 đã có catalog, lịch 07:00 ngày 1 và quy tắc bỏ qua tệp cũ. Ghi thêm người vận hành tải, xác minh schema/checksum và cập nhật catalog trước lịch. Scheduler đọc catalog đã xác minh. Tệp đổi checksum đi vào luồng xét replacement. Seminar yêu cầu giải thích cách phát hiện thay đổi phù hợp nguồn theo tệp, không đòi phải tự tải từ website bằng cùng tác vụ. |
| Tách thời điểm chốt batch và đóng parent | Đức, Việt | **Đúng, cần giới hạn phạm vi câu ở mục 7.4 và 10.1.** Mage một tệp có đường tự chốt parent sau kiểm tra và cleanup. Incremental có đường chốt sau các lô con đạt gate. Backfill lịch sử cần kiểm định DDS và `--finalize-run`. Mục 10.4 đã có hai ngày đúng, **30/11** xong batch cuối và cleanup, **24/12** audit lại và chốt parent #1. SQL hiện xác nhận parent `SUCCESS`, kiểm định DDS `SUCCESS`, `24/24`, batch cuối `26`, watermark `24`. Trường `olap_bi_validation_status` của parent vẫn `PENDING`. Publication Full24 và kết quả Power BI có bằng chứng riêng. |
| Log [S11]–[S14] khó truy cập từ bản Git | Cả ba | **Đúng về khả năng truy cập.** Log kiểm định, JSON đóng parent, log lịch QA, log lịch thật và MR1 hiện có trên máy này. Git không theo dõi các tệp đó. Chia sẻ bản trích lọc hoặc link chung, hoặc chỉnh nguồn dẫn để người đọc tìm thấy đúng ảnh và biên bản. Giữ `60ce504` là commit nền được Word nhắc, `3648660` là bản có Word/PBIP/PBIX đang rà. Hai tài liệu rà sâu được Đức dẫn ở cuối chưa thấy trong repo hiện tại, nên kiểm đường dẫn nếu gửi cho nhóm. |
| SQL mẫu Bảng 43 | Cả ba | **Đúng, và đã kiểm trên DDS thật.** Với `file_version_id=1`, dòng nguồn 1–3 cho **3 chuyến, 72,75 USD, 24,25 USD/chuyến**. Lọc trong cùng mẫu theo `pu_location_id=186` cho **1 chuyến, 22,70 USD**. Còn đưa kết quả vào Word. PBIX tổng hợp theo grain báo cáo, vì vậy đối chiếu đúng ba dòng bằng SQL tại DDS. |
| Bảng trước lỗi, sau lỗi, sau retry | Cả ba | **Đúng, bổ sung minh chứng.** Mục 10.2 đã mô tả ca cô lập. Hồ sơ QA ghi đã dựng 3 dòng, gài ngoại lệ trước dbt tests, rồi chủ động giữ 2 dòng để mô phỏng Fact dang dở và mất Staging. Retry đúng Parquet gốc phục hồi 3 dòng, giữ khóa của 2 dòng và đạt 15 tests. Chỉ ghi số watermark ở từng mốc nếu có log/metadata. Tách ca này khỏi Bảng 42 của đợt xử lý thật 24 → 25 → 26. |
| CB2 cần ví dụ borough + vendor, VTS và Helix | Cả ba nêu ví dụ, Việt nêu vendor | **Đúng.** Hình 25b đã có chức năng nhưng để All. SQL Full24 xác nhận Manhattan + CMT, tháng 05/2025 có **758.025 chuyến, 18.456.535,18 USD**. Kho theo lịch pickup báo cáo có chuyến thuộc mã 1, 2, 6. Helix mã 7 có trong danh mục và không có chuyến trong tập này. VTS xuất hiện trong khảo sát lịch sử. Giữ đúng tên Curb Mobility và giải thích phạm vi Full24. |
| CB4, CB6, MR5a cần ảnh DROPOFF và CB7 thử Top N | Cả ba | **Đúng về minh chứng.** Hình 26a mới minh họa `PICKUP`; model có cả hai vai trò. SQL xác nhận mỗi vai trò có 731 ngày, 24 giá trị giờ, với **85.704.301 lượt đón** và **85.703.553 lượt trả** trong lịch của từng vai trò. SQL Top 5 khớp **2.093.137 chuyến, 32.664.968,09 USD**. Còn thử đúng thao tác trong PBIX và chụp khi cần. |
| CB5 giải thích các dải và khác biệt với tổng khách | Việt | **Đúng.** Mã dùng dặm. Các mức là `ZERO = 0`, `BAND_1` từ trên 0 đến dưới 1, `BAND_2` từ 1 đến dưới 5, `BAND_3` từ 5 đến dưới 10, `BAND_4` từ 10 trở lên. Nhóm 5+ có 807.146 chuyến, trong đó 383 chuyến bị loại khỏi KPI tổng hành khách. KPI đó dùng số khách từ 1–6 trên 71.535.366 chuyến. Có thể thêm ngay cạnh Hình 27a. |
| MR4 nên có bảng so kỳ | Cả ba | **Đúng, cải thiện cách đọc.** Mục 10.6.2 đã có nội dung MoM, YoY tháng và YoY cả năm. Số gốc và chênh lệch trong checklist của Việt khớp với số truy vấn Full24. Đưa vào bảng ngắn, giữ điều kiện đủ tháng/ngày cho năm và giải thích kỳ 2023 nằm ngoài phạm vi. |
| Kiểm lại Desktop, bản in và gói Moodle | Cả ba | **Đúng, một phần đã có.** Phương ghi đã mở đúng PBIX và đối chiếu KPI. Lượt này xác nhận CRC, DataModel, 5 trang chính, 3 trang chi tiết và 252 tệp JSON giữa PBIP/PBIX, chỉ khác trang mở mặc định. Cần thử lại điều hướng sau lần xuất mới. Word hiện có trang đầu và tên tệp đúng mẫu; cập nhật các danh mục và xem bản in sau khi chỉnh. Quy cách Moodle, yêu cầu video và quyền Drive cần xác nhận theo lớp thực hành. |

## 2. Những kết luận không nên áp dụng

- **Coi MR1 đang tính sai trên bản PBIX đã lưu** là kết luận quá mức. Góp ý xác nhận sai tooltip. SQL của publication trả **26,344229%**, **10,902519 mph**, **61.025.126** chuyến đủ điều kiện tính boa và **83.726.682** chuyến đủ điều kiện tính tốc độ, khớp các mốc Word và kết quả Desktop Phương báo. Nếu xuất lại, kiểm tra cả tooltip và giá trị.
- **Dùng công thức tỷ lệ của hai tổng làm yêu cầu bắt buộc** là cách đọc sai. Mục 21 của bản tổng hợp ba buổi đưa đó là một gợi ý thiết kế; đề yêu cầu chỉ số trung bình và nhóm đã chốt trung bình số học từng chuyến. Dữ liệu demo4 vẫn có thể ghi công thức lịch sử với nhãn phạm vi rõ ràng.
- **Coi thiếu VTS, ảnh DROPOFF hay bảng MR4 là thiếu chức năng** là quá mức. Dữ liệu Full24 có phạm vi 2024–2025. Bản đồ đã có bộ lọc hai vai trò; MR4 đã có phép tính và kết quả. Các bổ sung làm bằng chứng rõ hơn. Chỉ hỏi giảng viên về VTS nếu lớp yêu cầu phải có minh họa riêng cho nhà cung cấp lịch sử này.
- **Gọi ca QA là mất điện thật, lấy `PENDING` của parent để kết luận OLAP chưa công bố, hoặc gộp 120/120 và 103/103 thành kết quả toàn bộ test** đều vượt phạm vi bằng chứng. Đây lần lượt là mô phỏng gián đoạn, metadata khác với publication, và các tập kiểm thử được chọn khác nhau. Lượt kiểm này tái hiện riêng lỗi Jinja và đọc SQL Full24, chưa chạy lại các ca đó hay refresh bằng reader riêng.
- **Coi 20/12 là hạn của đồ án thực hành hoặc coi video/Drive là bắt buộc cho mọi nhóm** chưa có căn cứ. PDF ghi tháng 12/2026. Video seminar nhắc 20/12 cho Final Mini-project và minh chứng điểm cộng. Lấy thông báo lớp thực hành làm căn cứ cho hạn, thành phần gói và video. Nếu dùng Drive, đặt link ở đầu Word và thử quyền xem.
- **Yêu cầu nạp toàn bộ 2009–2026, làm NDS/SSIS, bổ sung chatbot hoặc chạy lại Full24 hai lần** không suy ra từ đề và seminar. Hai năm là phạm vi tối thiểu theo ghi chú; checklist seminar nhấn mạnh kiểm chứng end-to-end và chạy lặp an toàn. Đã có ca nạp mới và no-op trên QA, cùng backfill thật. Tỷ trọng chấm chính thức là **5 / 15 / 30 / 35 / 15%** theo mục 5 của đề; không cộng thêm 80% từ nhóm yêu cầu cơ bản ở mục mô tả.

## 3. Checklist thực hiện theo ưu tiên

### Các yêu cầu đã có sản phẩm và minh chứng

- [x] **Khảo sát 5% và DDS 15%:** Word mục 2–3 có ba nguồn và dị thường, grain một chuyến được chấp nhận, sáu chiều, chín quan hệ và công thức độ đo. Catalog có đủ 24 tháng liên tục, tất cả ở trạng thái `VALIDATED`.
- [x] **ETL 30%:** Mục 4–10.5, Hình 10–12, 16–22 có kiến trúc ba tầng, metadata, nạp và kiểm thử, đối soát, lịch incremental và phục hồi. Bộ kiểm thử fixture còn một lỗi đã nêu ở phần 1.
- [x] **OLAP và dashboard 35%:** Hình 23–28b minh họa publication và dashboard. Hình 24 cho CB1/CB8, Hình 25b cho CB2, Hình 25a cho CB3, Hình 26a cho CB4/CB6, Hình 27a cho CB5 và Hình 26b cho CB7. SQL có `ROLLUP`, `CUBE` và `GROUPING SETS`; Power BI có lọc và phân cấp xuống chi tiết.
- [x] **Mở rộng 15%:** Hình 27b cho MR1, Hình 25c–d và mục 10.6.2 cho MR2–MR4, Hình 26a cho MR5a, Hình 25a–b cho MR5b. Các phần phân tích đã có số, phần 1 ghi rõ điểm cần bổ sung ở từng minh chứng.

### Chốt trước khi xuất bản nộp

- [ ] **Power BI:** Sửa ba tooltip MR1 và cách ghi mẫu số. Kiểm định dạng trên thẻ Revenue/Trips, ưu tiên Overview và Day & Hour. Xuất lại PBIX sau các sửa đổi, mở đúng tệp đã xuất, kiểm 24 tháng, **85.704.301 chuyến**, **94.833.399 khách đủ điều kiện**, **2.474.240.601,19 USD**, **26,3%** và **10,90 mph**. Chụp lại các hình có nhãn hoặc định dạng thay đổi.
- [ ] **Word:** Sửa dẫn **Bảng 36**. Thêm kết quả SQL đã có vào Bảng 43. Làm rõ người cập nhật catalog, ba luồng chốt và hai mốc backfill. Thêm hướng dẫn refresh MR1 ở mục 8.4 và sửa nguồn dẫn thiếu tệp chia sẻ. Cập nhật mục lục, danh mục hình/bảng và soát bản in sau sửa.
- [ ] **ETL:** Sửa harness Jinja rồi chạy lại test fixture hai phiên bản trên QA. Lưu kết quả. Trích minh chứng đóng parent, audit DDS, lịch QA nạp và chạy lặp, lịch thật và kiểm MR1. Ghi tên tệp, ngày, phiên bản mã và lọc thông tin nội bộ trước khi chia sẻ.
- [ ] **Nhóm trưởng:** Xác nhận mục nộp, hạn, tên và loại gói theo thông báo lớp thực hành. Mở thử Word/PBIX từ gói sẽ nộp. Nếu video được yêu cầu hoặc chọn gửi qua Drive, gắn link thật và xác nhận giảng viên xem được.

### Minh chứng nên thêm và kiểm tra trước vấn đáp

- [ ] Thêm bảng phục hồi QA ở mục 10.2. Dùng các mốc đã chứng minh và ghi rõ ô thiếu log. Giữ timeline batch thật riêng.
- [ ] Chụp **Day & Hour** theo Manhattan + CMT + 05/2025; dùng kết quả SQL đã xác nhận. Chụp **DROPOFF** với bộ lọc còn lại giống ảnh PICKUP. Thử **Top N = 5**, ba đường drill-through, Back và Clear Filters trên PBIX cuối.
- [ ] Thêm bảng MR4 ngắn và ghi chú dải khoảng cách/hành khách cạnh Hình 27a. Gắn nhãn lịch sử vào SQL demo4 và dùng `olap/queries/analysis.sql` cho Full24.
- [ ] Nếu demo có **refresh PostgreSQL bằng reader riêng**, chạy script thành phần MR1 cho publication tương ứng, kiểm `USAGE` schema và `SELECT` view bằng chính role đó, rồi kiểm lại KPI và số chuyến đủ điều kiện sau refresh. Demo mở PBIX dùng dữ liệu đã lưu có thể kiểm riêng.

## 4. Số đã kiểm lại để nhóm đưa vào báo cáo

| Đối chiếu | Kỳ gốc — chuyến / USD | Kỳ sau — chuyến / USD | Chênh chuyến / USD |
|---|---:|---:|---:|
| MoM, 11 → 12/2025 | 3.721.913 / 106.183.368,88 | 4.196.162 / 132.853.821,65 | +474.249 (+12,74%) / +26.670.452,77 (+25,12%) |
| YoY tháng, 12/2024 → 12/2025 | 3.586.243 / 105.774.309,11 | 4.196.162 / 132.853.821,65 | +609.919 (+17,01%) / +27.079.512,54 (+25,60%) |
| YoY năm, 2024 → 2025 | 40.403.982 / 1.161.522.432,33 | 45.300.319 / 1.312.718.168,86 | +4.896.337 (+12,12%) / +151.195.736,53 (+13,02%) |

Truy vấn chỉ đọc đã dùng cho Bảng 43. Nếu dựng lại kho, xác nhận `file_version_id` của `yellow_tripdata_2024-01.parquet` trước khi dùng.

```sql
WITH sample AS (
    SELECT pu_location_id, trip_count, revenue_amount
    FROM dds.fact_taxi_trip
    WHERE file_version_id = 1
      AND source_row_number IN (1, 2, 3)
)
SELECT COUNT(*) AS source_rows,
       SUM(trip_count) AS trips,
       SUM(revenue_amount) AS revenue_usd,
       ROUND(SUM(revenue_amount) / NULLIF(SUM(trip_count), 0), 2) AS usd_per_trip,
       SUM(trip_count) FILTER (WHERE pu_location_id = 186) AS trips_186,
       SUM(revenue_amount) FILTER (WHERE pu_location_id = 186) AS revenue_186_usd
FROM sample;
```

Nguồn đối chiếu gồm đề CSC12107 mục 3–5, bản tổng hợp ba buổi seminar mục 3.2, 11–13 và 17–20, tóm tắt seminar cuối mục 1–3 và 6, [Word Full24](2_23120189_23120209_23120237_23120336.docx), [ảnh báo cáo](../report_assets), [PBIX](../../powerbi/reports/NYCYellowTaxi.pbix), [hồ sơ phục hồi QA](../../docs/etl_design/PIPELINE_REPAIR_ACCEPTANCE.md), [hướng dẫn incremental](../../docs/etl_design/INCREMENTAL_DISCOVERY.md) và [mapping Power BI](../../powerbi/docs/ASSIGNMENT_ACCEPTANCE.md).

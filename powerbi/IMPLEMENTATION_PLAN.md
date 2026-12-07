# Kế hoạch triển khai Power BI NYC Yellow Taxi

Cập nhật 07/12/2026. Nhánh `feat/powerBI` quản lý và giao task; thư mục triển khai là `powerbi/` của repository hiện tại. Kế hoạch này thay thế bản trong `docs/olap_dashboard_design/`.

## 1. Nguyên tắc đã chốt

- Mục tiêu cuối: trả lời đầy đủ câu hỏi đồ án, có SQL kiểm chứng từng kết quả.
- Tham chiếu `C:/Users/PC/Downloads/YellowTaxi_Dashboard_Styled.pbix`. Giữ background theo chỉ đạo trước, phong cách sidebar, thanh tiêu đề và vùng trình bày bộ lọc. Có thể thay số nút điều hướng và nhãn bộ lọc theo trang mới.
- KPI/card/chart được bỏ, thay hoặc bố trí lại. Không cố định 5 trang, 4 KPI, 4 biểu đồ hay tọa độ các khung nội dung của mẫu.
- PBIP là nguồn chỉnh sửa chính. Chuyển bản sao mẫu thành PBIP; không sửa file gốc trong Downloads. Hoàn tất chỉnh sửa và kiểm thử PBIP rồi mới lưu bản PBIX cuối bằng Desktop, mở lại kiểm tra.
- Hai tháng 05–06/2024 chỉ dùng phát triển. Toàn bộ DAX, lịch, model và visual phục vụ 2024–2025. Khi có full24 chỉ đổi snapshot và refresh, không thiết kế lại báo cáo.
- Kỳ thiếu trả BLANK kèm giải thích, không giả làm số 0. Không hard-code kỳ demo hoặc số KPI vào visual.

## 2. Cấu trúc làm việc

```text
powerbi/
  IMPLEMENTATION_PLAN.md
  project/NYCYellowTaxi/
    NYCYellowTaxi.pbip
    NYCYellowTaxi.Report/
    NYCYellowTaxi.SemanticModel/
  assets/                  # Background, theme, bản đồ
  semantic_model/          # Dictionary measures, relationships, filter matrix
  docs/                    # Thiết kế trang, mapping yêu cầu, refresh/demo
  validation/              # SQL, expected results và biên bản QA
  evidence/                # Ảnh giao diện, model, kiểm thử, performance
  reports/                 # PBIX cuối sau khi hoàn tất PBIP
```

Đây là cấu trúc đích, chưa phải sản phẩm đã được tạo. Giữ cấu trúc Report/SemanticModel do Desktop sinh; bỏ qua cache/local settings và không đưa credentials vào source control. Các thay đổi dbt/SQL cần thiết được giao task riêng cho module sở hữu hiện tại; không tạo bản ETL/dbt khác trong `powerbi/`.

## 3. Nguồn dữ liệu và semantic model

PostgreSQL `localhost:5433`, database `nyc_taxi`, Import các bảng aggregate. Tham số Server/Database/ReportingSchema; mỗi refresh đọc nhất quán một publication đã nghiệm thu.

Snapshot demo hiện tại: `olap_run_20261207t055711_1328c03e80`, scope `demo2`. Runner trong repository chưa chính thức hỗ trợ demo2; bản container cục bộ đã được mở rộng cho lượt demo. Task tái hiện cần hỗ trợ demo và full24 với cùng hợp đồng cột/bảng.

| Nguồn | Grain/bộ lọc có sẵn |
|---|---|
| Daily KPI | Pickup Date; trips, passengers, revenue |
| Hourly Revenue | Pickup Date × Hour × Zone × Vendor; trips/revenue |
| Monthly Zone KPI | Month × Zone × Vendor × Payment × Rate; money, passengers, tip/speed statistics |
| Event Activity | Event Role × Date × Hour × Zone; lượng đón/trả |
| Monthly Route KPI | Pickup Month × Pickup Zone × Dropoff Zone |
| Passenger Profile | Month × Passenger Group × Rate × Distance Band × Pickup Time Band |
| Coverage/Month Audit | File/version và các sự kiện trong/ngoài kỳ |

Relationship 1:* một chiều từ dimension. Không nối các aggregate trực tiếp hoặc cộng trùng cùng KPI từ nhiều aggregate. Dùng role dimensions Pickup/Dropoff/Event và một đường lọc thời gian cho mỗi fact; không nối Hour với TimeKey grain phút.

Hierarchy Year > Quarter > Month > Date và Borough > Zone. Lịch đủ phạm vi báo cáo hai năm; dùng coverage để phân biệt tháng chưa nạp với tháng có 0 chuyến. Giữ Unknown/Not Applicable, Zone 264/265 và mapping Vendor theo contract.

Bộ lọc chỉ xuất hiện trên trang/grain hỗ trợ. Ưu tiên bố trí trang theo aggregate hiện có. Bổ sung passenger statistics vào Hourly Revenue hoặc duration/speed/tip vào Passenger Profile chỉ khi lựa chọn KPI/slicer thực sự cần; không thay backend chỉ để giữ ô KPI mẫu. Trang ETL cần metadata views cho batch/step/duration nếu triển khai giám sát chi tiết.

## 4. Tám trang đề xuất theo câu hỏi

Số trang có thể gộp/tách sau khi kiểm tra trải nghiệm. Mỗi trang chỉ giữ KPI giúp trả lời câu hỏi, không áp dụng số lượng card cố định.

| Trang | Câu hỏi và nội dung | Nguồn/bộ lọc |
|---|---|---|
| P01 Tổng quan | Trips, Passengers, Revenue, Revenue/Trip; xu hướng ngày → tháng → năm và so sánh kỳ tóm tắt | Daily KPI; Pickup Date/Month/Year. Không thêm slicer Vendor/Borough cho KPI daily |
| P02 Doanh thu và thanh toán | Revenue theo Borough/Vendor/ngày/giờ/tháng/năm; Payment theo vùng/tháng; matrix doanh thu vùng/tháng và line theo giờ | Monthly Zone và Hourly Revenue. Tách chế độ tháng với ngày/giờ và đổi slicer theo nguồn; Payment không lọc được hourly |
| P03 Đón trả theo thời điểm | Pickup/Dropoff riêng; heatmap Hour × Weekday; line theo tháng; bar Time Band | Event Activity; Event Date, Zone/Borough, Hour/Time Band, Role |
| P04 Hành khách và biểu phí | Nhóm 1, 2–4, 5+ × Rate × Distance; matrix, stacked bar và breakdown Time Band | Passenger Profile; Month, Passenger Group, Rate, Distance, Time Band |
| P05 Bản đồ và tuyến phổ biến | Hai map Pickup/Dropoff; vùng không polygon; Top N tuyến có hướng; bảng tuyến và trips/revenue. Dành vùng lớn cho map/tên tuyến | Chế độ map dùng Event Date/Zone/Role; chế độ tuyến dùng Pickup Month/Pickup Zone/Dropoff Zone. Không ép lọc chéo hai grain |
| P06 So sánh kỳ và yếu tố doanh thu | May–June, MoM/YoY; delta trips/revenue/RPT; waterfall volume và RPT; revenue/day; Rate/Vendor mix và thành phần tiền | Monthly Zone, Daily; chọn hai kỳ tổng quát, không hard-code May/June |
| P07 Tiền boa và vận tốc | Recorded Card Tip Rate và speed theo Rate; scatter hoặc hai chart riêng; bảng eligible counts/mẫu số | Monthly Zone; Month, Rate, Borough, Vendor/Payment; không giả lập lọc Passenger Group/Distance |
| P08 Dữ liệu và ETL Monitor | Coverage, ngoài kỳ, source/Fact/quarantine reconciliation; publication/refresh; batch/step/status/duration nếu có metadata views | Coverage/Audit và metadata reporting. Phân biệt grain batch với file version; không cộng trùng retry |

P02 có thể tách thành hai trang nếu người dùng khó phân biệt bộ lọc ngày/giờ và tháng. Sidebar được mở rộng theo số trang thực tế, giữ phong cách mẫu. Bookmarks không được khôi phục lựa chọn hai tháng demo sau refresh full24.

Map dùng 263 polygon Taxi Zone với LocationID và CRS phù hợp. Zone 264/265, Unknown/Not Applicable không có polygon cần chỉ số riêng; không âm thầm bỏ chúng khỏi tổng KPI.

## 5. Mapping yêu cầu đề bài

| Yêu cầu | Trang nghiệm thu |
|---|---|
| Cơ bản 1: trips/passengers theo ngày → tháng → năm | P01: hierarchy, drill và SQL cùng kỳ |
| Cơ bản 2: revenue theo vùng/vendor/ngày/giờ/tháng/năm | P02: kiểm cả monthly và hourly |
| Cơ bản 3: Payment theo vùng/tháng | P02: stacked bar/matrix |
| Cơ bản 4: pickup/dropoff theo giờ/thứ/tháng | P03: hai vai trò riêng |
| Cơ bản 5: nhóm khách × Rate × Distance | P04: đủ nhóm và Unknown |
| Cơ bản 6: hoạt động theo vùng | P02/P03/P05: đúng phạm vi lọc |
| Cơ bản 7: Top N routes | P05: đổi N, chiều tuyến, tie-break |
| Cơ bản 8: tổng revenue | P01/P02: Gross Accepted Revenue |
| Nâng cao 1: tip rate/speed theo Rate | P07: ratio-of-sums và eligible counts |
| Nâng cao 2: May–June và giải thích | P06: preset của cơ chế so sánh hai kỳ |
| Nâng cao 3: revenue tăng, trips gần ổn định | P06: kiểm điều kiện, phân rã volume/RPT và cơ cấu |
| Nâng cao 4: MoM/YoY | P06/P01: đúng kỳ lịch và coverage |
| Nâng cao 5: map, matrix vùng/tháng, xu hướng giờ | P05/P02/P03 |

## 6. KPI và tiêu chí kiểm chứng

- Trips = SUM(trip_count), không COUNTROWS aggregate. Passengers dùng tổng hợp lệ và hiển thị độ phủ.
- Revenue = SUM(total_revenue), kế thừa policy DDS; mặc định theo Pickup Date/Zone. Revenue/Trip dùng cùng tập lọc.
- Tip Rate = SUM(recorded_tip_amount) / SUM(eligible_fare_amount), tên Recorded Credit-card Tip Rate; cash tip không được phản ánh đầy đủ.
- Speed mph = 3600 × SUM(speed_distance_miles) / SUM(speed_duration_seconds). Không lấy trung bình tỷ lệ hoặc tốc độ aggregate. Duration/Distance chỉ dùng statistics và mẫu số được nguồn hỗ trợ.
- MoM/YoY tra đúng kỳ lịch, kiểm coverage trước; không lấy tháng có dữ liệu gần nhất thay tháng trước. DAX YoY hoàn thiện trong giai đoạn demo, kiểm số thực sau full24.
- Revenue decomposition: `(N1−N0)×RPT0` và `N1×(RPT1−RPT0)`; tổng bằng delta revenue. So revenue/day để giải thích May 31 ngày và June 30 ngày.
- Giải thích nguyên nhân bám đóng góp quan sát được; không suy ra thời tiết/chính sách từ dữ liệu không có. Nếu trips không gần ổn định, ghi rõ tình huống của đề chưa xuất hiện trong kỳ chọn.
- Thành phần tiền có thể không cân reported total: giữ observed counts/difference. CBD fee thiếu trong schema 2024 không phải khoản phí thực đo bằng 0.
- Baseline demo: Fact hai file 7.135.797; trong kỳ pickup 7.135.768 chuyến, revenue 206.939.348,72 USD; trong kỳ dropoff 7.135.007 lượt. Dùng đúng population khi đối chiếu và giữ ngoài kỳ trong DDS.
- Mỗi câu hỏi có SQL expected và ảnh visual cùng filter context: tổng kỳ, tháng riêng, bộ lọc chi tiết, reset, thiếu kỳ, mẫu số 0 và member không map.
- Nghiệm thu UI bằng Desktop; kiểm slicer/navigation/drill thực tế. Mục tiêu performance: trang chính dưới 5 giây sau load, visual thường dưới 3 giây; lưu số đo thực và cấu hình máy.
- PBIP mở/refresh thành công trước khi xuất PBIX. PBIX cuối phải mở lại và kiểm KPI, filter, điều hướng. Mốc full24 refresh cùng model, kiểm YoY/24 tháng và performance, không sửa bố cục vì dữ liệu tăng.

## 7. Task và thứ tự thực hiện

| ID | Đầu ra | Phụ thuộc | Trạng thái |
|---|---|---|---|
| BI-00 | Baseline, kiểm kê mẫu và nguyên tắc giao diện | Đã khảo sát | DONE |
| BI-01 | Bản làm việc PBIP trong powerbi/project; giữ khung được chỉ định, bỏ placeholder không phù hợp | BI-00 | TODO |
| BI-02 | Data contract từng trang, xác định gap thật sự cần; demo/full24 tái hiện được | BI-00 | TODO |
| BI-03 | Power Query tham số, model, relationships, role dimensions, lịch/hierarchy, slicer matrix | BI-01, BI-02 | TODO |
| BI-04 | Measures DAX và SQL expected | BI-03 | TODO |
| BI-05 | P01/P02: tổng quan, doanh thu/thanh toán | BI-04 | TODO |
| BI-06 | P03/P04: đón trả, hành khách | BI-04 | TODO |
| BI-07 | Geometry assets và P05 bản đồ/tuyến | BI-04 | TODO |
| BI-08 | P06/P07: so kỳ/phân rã, tip/speed | BI-04 | TODO |
| BI-09 | P08 dữ liệu/ETL, metadata reporting nếu cần | BI-02, BI-04 | TODO |
| BI-10 | QA PBIP: đủ yêu cầu, SQL parity, filters, UI, performance | BI-05..09 | TODO |
| BI-11 | Hoàn tất PBIP; lưu PBIX cuối bằng Desktop, mở lại kiểm tra, demo script | BI-10 | TODO |
| BI-12 | Sau phát triển: chạy lại 24 tháng, publication full24; refresh, kiểm YoY/24 tháng/performance và cập nhật PBIX cuối | BI-11 | PLANNED |

Đây là bảng giao việc, chưa phân cho người/agent cụ thể. Backend task ở module sở hữu hiện tại và nhánh triển khai riêng; nhánh này quản lý. Chưa tự chạy full24 hoặc sửa PBIX gốc ở bước cập nhật kế hoạch.

## 8. Nguồn tham chiếu

- Đề bài: `C:/Users/PC/Desktop/cq_BI_PROJECT_LAB_2627 (1).pdf`.
- Mẫu: `C:/Users/PC/Downloads/YellowTaxi_Dashboard_Styled.pbix`.
- Contract: `docs/decisions/PHASE2_DESIGN_FREEZE_PROPOSAL.md`.
- Grain: `dbt_project/models/marts/olap/olap_properties.yml`; SQL: `olap/queries/analysis.sql`.
- Baseline: `output/powerbi_20240506/verification.json` và publication manifest.

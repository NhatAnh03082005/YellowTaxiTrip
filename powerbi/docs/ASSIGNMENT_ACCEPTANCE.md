# Mapping yêu cầu đồ án và hợp đồng nghiệm thu

Đối chiếu trang 2 của đề CSC12107 (mã 2026_DATH). MR5 có hai ý a và b. Các bảng phân tích dưới đây lấy dữ liệu từ publication OLAP cùng phạm vi, gồm 8 bảng tổng hợp và các dimension liên quan.

| Mã | Yêu cầu và vị trí chính | Measure / bằng chứng cần đối chiếu |
|---|---|---|
| CB1 | P01 Tổng quan, hierarchy năm/tháng/ngày, chi tiết và bảng tháng | Trips, Passengers, Passenger Coverage; SQL daily/monthly |
| CB2 | P02 Ngày/giờ, matrix năm → tháng → ngày × borough × vendor, trend giờ và ngày | Hourly Revenue, Hourly Trips; SQL hourly; tổng năm theo những ngày đã nạp |
| CB3 | P02 Cơ cấu, cột chồng thanh toán và matrix tháng × borough × payment | Monthly Trips |
| CB4 | P03 Bản đồ & hoạt động, theo giờ × weekday, khung giờ, tháng và role | Event Count, Pickup Events, Dropoff Events |
| CB5 | P04 Hành khách, nhóm 1 / 2–4 / 5+, rate × distance, time band | Profile Trips, hành khách đủ điều kiện |
| CB6 | P03 hoạt động theo borough và tuyến, P02 doanh thu theo borough | Event Count, Monthly Revenue, Route Trips |
| CB7 | P03 Top tuyến, khóa hướng tuyến và N động; DT02 chi tiết tháng | Top Route Trips, Top Route Revenue, Route Revenue per Trip |
| CB8 | P01 KPI doanh thu; P02 breakdown | Gross Accepted Revenue |
| MR1 | P04 Boa & tốc độ, hai chart theo rate và bảng mẫu số | Recorded Credit-card Tip Rate, Speed mph, Tip/Speed Eligible Trips |
| MR2 | P02 So kỳ, A/B, doanh thu/ngày, chênh lệch và waterfall volume/RPT; DT03 | Revenue A/B, Trips A/B, Revenue per Day A/B, Volume Contribution, RPT Contribution |
| MR3 | P02 trạng thái điều kiện tháng liền nhau, ngưỡng 2%, chart đóng góp; DT03 rate mix/within, shares, thành phần tiền | MR3 Match, MR3 Status, Rate Mix Effect per Trip, Within Rate Effect per Trip, Rate Decomposition Residual |
| MR4 | P02 So kỳ, current/prior tháng và năm, chênh lệch tuyệt đối/%; bảng cặp năm đầy đủ | Prior MoM/YoY, MoM/YoY Delta, Full Year / Prior Full Year measures |
| MR5a | P03 bản đồ native Shape Map + role, số sự kiện ngoài polygon; DT01 | Event Count, No Polygon Pickup/Dropoff, LocationID |
| MR5b | P02 Cơ cấu borough × month; P02 Ngày/giờ có chart khung giờ và hour | Monthly Revenue, Hourly Revenue, dim_hour time_band sort |

P05 Phạm vi & đối soát trình bày file nguồn, độ phủ lịch, publication, thời điểm refresh, trạng thái thành phần tiền và số quan sát. Các yêu cầu khảo sát, DDS, ETL và metadata do báo cáo/backend của nhóm đảm nhiệm.

## Grain và điều hướng

| Nguồn | Bộ lọc hỗ trợ |
|---|---|
| Daily KPI | Calendar ngày/tháng/năm |
| Hourly Revenue | Ngày/tháng đón, borough đón, vendor, hour/time band |
| Monthly Zone | Tháng đón, borough/zone đón, vendor, payment, rate |
| Event Activity | Tháng/ngày sự kiện, borough/zone sự kiện, hour, role |
| Monthly Route | Tháng đón, pickup/dropoff borough và zone, route key |
| Passenger Profile | Tháng đón, rate, group, distance, pickup time band |
| File coverage | Scope/file version, thông tin publication |

Mode bookmarks lưu display, giữ data state. Interactions chặn ảnh hưởng qua các chế độ. Drill-through truyền khóa tường minh và không bật Keep all filters. DT01 nhận `dim_zone[LocationID]`, DT02 nhận `Route[route_key]`, DT03 nhận `Calendar[Month Key]`. Tháng/role bổ sung chọn tại trang chi tiết khu vực và tuyến. DT03 ưu tiên B được chọn trực tiếp, khi slicer B trống thì lấy tháng drill; A độc lập.

## Định nghĩa KPI

- Trips là SUM(trip_count), doanh thu là Gross Accepted Revenue của DDS. Hành khách là tổng passenger_count đủ điều kiện và có coverage.
- MR1 tính trung bình số học theo chuyến đủ điều kiện. Tỷ lệ boa của một chuyến là tiền boa ghi nhận chia tiền cước. Vận tốc một chuyến là 3600 × quãng đường (mile) chia thời lượng (giây). Power BI cộng các giá trị theo chuyến rồi chia cho số chuyến đủ điều kiện trong bộ lọc. Boa tiền mặt thiếu quan sát và mẫu số 0 trả BLANK. Sau khi công bố snapshot, chạy [`install_mr1_trip_components.sql`](../../olap/queries/install_mr1_trip_components.sql) trên cùng database để tạo hoặc làm mới phần tổng hợp MR1, sau đó refresh mô hình Power BI. Script kiểm tra độ khớp với grain và số chuyến đủ điều kiện của publication trước khi commit.
- So kỳ A→B: volume = (TripsB−TripsA) × RPTA, RPT = TripsB × (RPTB−RPTA). MR3 kiểm revenue tăng, tháng B liền A, hai tháng đủ coverage, trips dương và biến động tuyệt đối ≤2%. Mix phần share thay đổi, within-rate phần RPT trong biểu phí thay đổi, dùng observed RPT khi rate chỉ có một kỳ.
- MoM/YoY tháng dùng dịch lịch, cả năm chỉ tính khi đủ 12 tháng và ngày lịch ở hai năm. Demo4 có 61 ngày/năm nên so năm đầy đủ cần trả BLANK.
- Vendor theo dimension thực tế. LocationID 264/265 và thành viên không polygon vẫn nằm trong tổng; pickup và dropoff là hai population sự kiện. Measure No Polygon trả 0 khi role có sự kiện nhưng không có sự kiện ngoài polygon. Role/phạm vi không có sự kiện trả BLANK.
- Component amount phân biệt observed count, đặc biệt CBD chưa được quan sát ở schema cũ. Bản snapshot hiện không chứa thời lượng bước ETL.

Dữ liệu kỳ vọng, truy vấn và trạng thái runtime được trình bày trong [biên bản nghiệm thu](FINAL_HANDOVER.md) và [thư mục evidence](../evidence/five_pages_demo4).

## Các nhóm measure bổ sung và chỉnh sửa

| Nhóm | Measure chính | Công dụng |
|---|---|---|
| Kỳ A, B | Selected Month A/B, Period A/B Label, Period A/B Complete, Revenue/Trips/RPT A/B, Revenue per Day A/B | Lấy kỳ độc lập, xác minh số ngày, cung cấp số tuyệt đối và bình quân ngày. |
| Phân tích biểu phí | Monthly Revenue/Trips/RPT A/B, Rate Share A/B, Rate Presence, Rate Mix Effect per Trip, Within Rate Effect per Trip, Rate Decomposition Residual | Phân rã biến động RPT và xử lý biểu phí xuất hiện hoặc biến mất giữa hai kỳ. |
| MR3 | MR3 Stable Trip Threshold, MR3 Match, MR3 Status | Ngưỡng 2%, trạng thái 1/0/BLANK tương ứng đạt/không đạt/không đủ điều kiện. |
| So tháng | Calendar Selection Whole Months, Calendar Monthly Revenue/Trips, Gross Accepted Revenue MoM/YoY Delta, Trips MoM/YoY Delta, MoM/YoY Comparison Status | So tháng trước/cùng kỳ, kiểm coverage và tổng kỳ rời nhau. |
| So năm | Complete Year Pair, Full Year Revenue/Trips, Prior Full Year Revenue/Trips, Full Year Revenue/Trips Delta, Full Year Revenue/Trips YoY %, Full Year Comparison Status | Tính năm đầy đủ khi đủ tháng, đủ ngày của hai năm liên tiếp. |
| Tiền | Component Amount/Observed Trips, Component Amount/Observed Trips A/B, Component per Trip A/B, Component per Observed Trip A/B, Reported Total A/B, Observed Components A/B, CBD Fee Observed Trips A/B | Đối chiếu giá trị thực quan sát, mẫu số, và thay đổi cơ cấu tiền. |
| Điều hướng và KPI | Revenue Driver Amount, Route Revenue per Trip, Event Zone Detail Title, Route Detail Title, Period Detail Title, No Polygon Pickup/Dropoff | Waterfall, chi tiết tuyến, tiêu đề động và số sự kiện không có hình học. |

Định nghĩa đầy đủ nằm trong [KPI Measures.tmdl](../project/NYCYellowTaxi/NYCYellowTaxi.SemanticModel/definition/tables/KPI%20Measures.tmdl). Các trường Calendar Month Key, thứ tự khung giờ và các bảng chọn Revenue Driver/Revenue Component phục vụ lọc, drill-through và hiển thị.

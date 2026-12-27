# Minh chứng nghiệm thu Full24

## 1. Backfill và lịch incremental

Tóm lược từ nhật ký nghiệm thu ngày 24/12/2026, kết quả truy vấn chỉ đọc và [hồ sơ phục hồi QA](../../docs/etl_design/PIPELINE_REPAIR_ACCEPTANCE.md).

| Kiểm tra | Kết quả |
|---|---|
| Full audit DDS | `minimal_full_audit` PASS, 0 lỗi |
| Backfill #1 | Parent `SUCCESS`; kiểm định DDS `SUCCESS`; 24/24 tệp hoàn tất và cleanup; 0 bước bắt buộc lỗi; đối soát cân bằng |
| Cân đối nguồn | 89.892.322 dòng nguồn = 85.704.353 Fact + 4.187.964 cách ly nghiệp vụ + 5 trùng + 0 cách ly kỹ thuật |
| Batch cuối của kho thật | Batch 26, watermark 24. Batch 24 lỗi mất Staging, batch 25 retry lỗi, batch 26 phục hồi từ phiên bản Parquet gốc, cleanup thành công |
| Lịch trên kho thật | Không có tệp chờ, bỏ qua 24 tệp đã thành công, không có mục cần xử lý, mã thoát 0 |
| Lịch QA nạp tệp mới | Nạp 06/2024 trên bộ dữ liệu kiểm thử đã có 05/2024. Batch 2 qua 15 tests, đối soát, commit và cleanup. Fact 6 dòng, watermark 2, mã thoát 0 |
| Lịch QA chạy lặp | Bỏ qua cả hai tệp, vẫn 6 dòng Fact và watermark 2, mã thoát 0 |

Xem [Hình 19b](../report_assets/Hinh%2019b%20-%20Trang%20thai%20parent%20validation%2024%20thang.png) và [Hình 20–22](../report_assets). `olap_bi_validation_status` trong hồ sơ parent là `PENDING`. Trạng thái công bố OLAP được xác nhận riêng tại `olap.reporting_publication`.

## 2. Publication và kết quả phân tích đã đối chiếu

| Truy vấn | Kết quả |
|---|---|
| `full24` | `olap_run_20261212t133401_e9ecf64338`, công bố lúc 00:48:26 giờ Việt Nam ngày 13/12/2026 |
| Lịch đón khách | 731 ngày, 85.704.301 chuyến, 94.833.399 hành khách đủ điều kiện, 2.474.240.601,19 USD |
| MR1 theo từng chuyến | 26,344229% trên 61.025.126 chuyến đủ điều kiện tính boa; 10,902519 mph trên 83.726.682 chuyến đủ điều kiện tính tốc độ |
| DDS, Bảng 43 | Tệp tháng 01/2024, phiên bản 1, dòng nguồn 1–3 có 3 chuyến, 72,75 USD, 24,25 USD/chuyến; khu vực đón 186 có 1 chuyến và 22,70 USD trong cùng mẫu |
| CB2 | Manhattan, Creative Mobile Technologies, 05/2025 có 758.025 chuyến và 18.456.535,18 USD |
| CB4 | 85.704.301 lượt đón và 85.703.553 lượt trả trong lịch từng vai trò, mỗi vai trò có 731 ngày và 24 giá trị giờ |
| CB7 Top 5 | 2.093.137 chuyến, 32.664.968,09 USD |

Xem [danh mục 24 tệp](../../data/catalog/yellow_taxi_2024_2025.csv), [SQL đối chiếu OLAP](../../olap/queries/analysis.sql) và [SQL mẫu Bảng 43](CHECKLIST_DOI_CHIEU_GOP_Y_3_THANH_VIEN.md#4-số-đã-kiểm-lại-để-nhóm-đưa-vào-báo-cáo).

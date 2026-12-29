# NYC Yellow Taxi Source Survey and Data Quality Report

**Ngày khảo sát ban đầu:** 2026-10-30 (Asia/Bangkok)

**Nguồn chính:** https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page

**Phạm vi mở rộng:** 18 tệp Parquet tháng 1, mỗi năm một tệp từ 2009 đến 2026, cùng Taxi Zone CSV và Shapefile.

## 1. Executive Summary

Khảo sát đọc metadata của **18 tệp Parquet** và chạy truy vấn tổng hợp trên toàn bộ **157,323,109 dòng**. Danh mục gốc ghi nhận **204** liên kết tháng Yellow Taxi trong khung 2009–2026 và **12** vị trí không được parser nhận diện tại thời điểm lập danh mục.

Các vị trí không có anchor trong HTML crawl: 2023-05, 2023-07 đến 2023-11; 2024-01 đến 2024-03; và 2026-10 đến 2026-12. Đây là kết quả crawl trang tại ngày kiểm tra, không phải khẳng định file vật lý không tồn tại; cần điều tra riêng nếu backfill production.

Hai mẫu tháng 1/2009 và 1/2010 dùng tọa độ. Kiểm tra bổ sung cho thấy **mẫu tháng 1/2011 đã có `PULocationID` và `DOLocationID`**. Đây là thời điểm xuất hiện sớm nhất quan sát được trong các tệp Parquet tải về. Staging cần nhận diện schema theo cột thực tế và lưu thông tin nguồn.

## 2. Phạm vi và phương pháp

- Giữ nguyên danh mục crawl và ngày khảo sát ban đầu. Bổ sung tháng 1 của 2011–2014, 2016–2018 và 2020–2023 từ các URL đã ghi trong danh mục.
- Tháng 1/2024 thay cho tháng 4/2024. [URL Parquet trên CDN của TLC](https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet) trả HTTP 200 tại lần kiểm tra bổ sung ngày 2026-12-29. Bản lưu cục bộ khớp SHA-256 của danh mục ETL, có 49,961,641 byte và đọc được 2,964,624 dòng. Bằng chứng ở `2024_01_recheck.json` và `representative_files.csv`.
- Mỗi tệp được xác nhận đọc được footer và ghi SHA-256. Sáu mẫu tháng 1 giữ lại từ khảo sát gốc khớp SHA-256 đã ghi trong `representative_files_2026-10-30.csv`. Mười một mẫu bổ sung khớp dung lượng trong danh mục gốc và lần này mới ghi SHA-256.
- PyArrow đọc footer, schema, row-group statistics. DuckDB quét toàn file để tính DQ và percentile. Không sửa raw.
- Ngưỡng duration/distance/speed dùng P99 quan sát của từng file như cờ thống kê; không khẳng định mọi dòng trên P99 là sai.
- Quy tắc có điều kiện áp dụng theo các cột có trong tệp. Bộ kiểm tra giới hạn mã vendor/payment dùng các năm có phạm vi mã đã thiết lập trong khảo sát gốc. Chi tiết mẫu và điều kiện được lưu theo từng tệp.

Tài liệu đồ án yêu cầu phân tích chuyến/hành khách theo thời gian, doanh thu theo borough/vendor, payment, pickup/dropoff, nhóm hành khách/rate/distance, tuyến phổ biến, tip và tốc độ. Các yêu cầu này là căn cứ cho grain, fact và dimension dưới đây.

## 3. Danh mục nguồn

| Nguồn | URL tải/chứng cứ | Vai trò |
|---|---|---|
| TLC Trip Record Data | https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page | Trang gốc/crawl manifest |
| Yellow dictionary (18-03-2025) | https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf | Ý nghĩa trường và domain hiện hành |
| Trip Record User Guide | https://www.nyc.gov/assets/tlc/downloads/pdf/trip_record_user_guide.pdf | Grain và lịch sử nguồn |
| Working With Parquet | https://www.nyc.gov/assets/tlc/downloads/pdf/working_parquet_format.pdf | Hướng dẫn định dạng |
| Taxi Zone lookup | https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv | Dimension mô tả |
| Taxi Zone shapefile | https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip | Geometry không gian |

## 4. Khảo sát Yellow Taxi Parquet

| file                            |   size_bytes |   row_groups |   total_rows |   num_columns |   read_metadata_seconds | status   |
|:--------------------------------|-------------:|-------------:|-------------:|--------------:|------------------------:|:---------|
| yellow_tripdata_2009-01.parquet |    469759995 |            1 |     14092413 |            18 |                0.00271  | readable |
| yellow_tripdata_2010-01.parquet |    515402953 |            1 |     14863778 |            18 |                0.001247 | readable |
| yellow_tripdata_2011-01.parquet |    167179830 |            1 |     13464997 |            19 |                0.00171  | readable |
| yellow_tripdata_2012-01.parquet |    166778702 |            1 |     13058348 |            19 |                0.001036 | readable |
| yellow_tripdata_2013-01.parquet |    184736650 |            1 |     14776617 |            19 |                0.001055 | readable |
| yellow_tripdata_2014-01.parquet |    171982098 |            1 |     13782517 |            19 |                0.00162  | readable |
| yellow_tripdata_2015-01.parquet |    175325767 |            1 |     12741035 |            19 |                0.002045 | readable |
| yellow_tripdata_2016-01.parquet |    151251087 |            1 |     10905067 |            19 |                0.001386 | readable |
| yellow_tripdata_2017-01.parquet |    134830009 |            1 |      9710820 |            19 |                0.001623 | readable |
| yellow_tripdata_2018-01.parquet |    123668517 |            1 |      8760687 |            19 |                0.001724 | readable |
| yellow_tripdata_2019-01.parquet |    110439634 |            1 |      7696617 |            19 |                0.001764 | readable |
| yellow_tripdata_2020-01.parquet |     93562858 |            1 |      6405008 |            19 |                0.001418 | readable |
| yellow_tripdata_2021-01.parquet |     21686067 |            1 |      1369769 |            19 |                0.001525 | readable |
| yellow_tripdata_2022-01.parquet |     38139949 |            1 |      2463931 |            19 |                0.001287 | readable |
| yellow_tripdata_2023-01.parquet |     47673370 |            1 |      3066766 |            19 |                0.001685 | readable |
| yellow_tripdata_2024-01.parquet |     49961641 |            3 |      2964624 |            19 |                0.001789 | readable |
| yellow_tripdata_2025-01.parquet |     59158238 |            4 |      3475226 |            20 |                0.001462 | readable |
| yellow_tripdata_2026-01.parquet |     64165080 |            4 |      3724889 |            20 |                0.002043 | readable |

Chi tiết từng cột, physical/logical type, nullable, min/max và null count từ metadata nằm ở `03_schema_by_file.csv`. Nullability mô tả khả năng chứa NULL. Null count để trống khi thiếu thống kê cần thiết từ footer.

## 5. Schema evolution 2009-2026

- 2009: 18 cột, tên như `vendor_name`, `Trip_Pickup_DateTime`, tọa độ `Start_Lon/Lat`; datetime vật lý/logical là string.
- 2010: 18 cột nhưng đổi tên/case (`vendor_id`, `pickup_datetime`, `pickup_longitude`); rate từ double sang string trong mẫu.
- Các mẫu tháng 1/2011 đến tháng 1/2024 có 19 cột, gồm timestamp, LocationID và các trường phí. Chẳng hạn, `congestion_surcharge` có kiểu `double` trong mẫu 2014 và 2018, nhưng metadata chỉ ghi lần lượt 2 và 12 dòng có giá trị. Cần phân biệt sự xuất hiện của cột với mức độ trường được điền.
- Mẫu 2025–2026 có 20 cột, gồm `cbd_congestion_fee`.

Kiểu Arrow quan sát theo mẫu tháng 1. `—` biểu thị cột vắng mặt, `null` là kiểu Arrow của cột.

|   Năm | PULocationID   | RatecodeID   | passenger_count   | congestion_surcharge   | airport_fee   | cbd_congestion_fee   |
|------:|:---------------|:-------------|:------------------|:-----------------------|:--------------|:---------------------|
|  2009 | —              | —            | int64             | —                      | —             | —                    |
|  2010 | —              | —            | int64             | —                      | —             | —                    |
|  2011 | int64          | int64        | int64             | double                 | double        | —                    |
|  2012 | int64          | int64        | int64             | null                   | null          | —                    |
|  2013 | int64          | int64        | int64             | null                   | null          | —                    |
|  2014 | int64          | int64        | int64             | double                 | null          | —                    |
|  2015 | int64          | int64        | int64             | null                   | null          | —                    |
|  2016 | int64          | int64        | int64             | null                   | null          | —                    |
|  2017 | int64          | int64        | int64             | null                   | null          | —                    |
|  2018 | int64          | int64        | int64             | double                 | double        | —                    |
|  2019 | int64          | double       | double            | double                 | null          | —                    |
|  2020 | int64          | double       | double            | double                 | null          | —                    |
|  2021 | int64          | double       | double            | double                 | double        | —                    |
|  2022 | int64          | double       | double            | double                 | double        | —                    |
|  2023 | int64          | double       | double            | double                 | double        | —                    |
|  2024 | int32          | int64        | int64             | double                 | double        | —                    |
|  2025 | int32          | int64        | int64             | double                 | double        | double               |
|  2026 | int32          | int64        | int64             | double                 | double        | double               |

Bảng canonical đầy đủ: `04_schema_evolution.csv`. Quy tắc cốt lõi: cast vào cột canonical nhưng đồng thời giữ `source_file`, `source_year_month`, `source_field`, raw value khi cast lỗi và `schema_version`.

## 6. Taxi Zone CSV

CSV có 265 dòng, 4 cột. `LocationID` phải được kiểm chứng theo membership; không suy ra hợp lệ từ min/max. Có 27 dòng issue/special-case được ghi trong `06_taxi_zone_lookup_issues.csv`; một phần là airport/Unknown/N/A/Outside NYC được chủ động liệt kê, không đồng nghĩa lỗi.

## 7. Taxi Zone Shapefile

- Feature: **263**; geometry: **MultiPolygon|Polygon**; CRS: **EPSG:2263**.
- Geometry null/empty/invalid: **0/0/0**.
- CSV có 265 dòng, shapefile 263 feature; bảng outer comparison có **2** dòng mang cờ khác biệt hoặc chỉ ở một nguồn.
- CRS nguồn phải được bảo toàn; tạo derivative EPSG:4326 cho web map. Spatial join nên thực hiện trong CRS phù hợp và dùng `covers` nếu muốn tính điểm trên biên.

## 8. Liên kết ba nguồn

```mermaid
flowchart LR
  T[Yellow Taxi Trip] -->|PULocationID| P[dim_zone: Pickup role]
  T -->|DOLocationID| D[dim_zone: Dropoff role]
  C[Zone CSV: attributes] -->|LocationID| Z[Conformed dim_zone]
  S[Shapefile: polygon] -->|LocationID| Z
  O[2009/2010 lon-lat] -->|WGS84 point; CRS transform; point-in-polygon| Z
  Z --> M[Map dashboard]
```

Với dữ liệu cũ: kiểm tra/null-zero/range tọa độ, tạo Point EPSG:4326, chuyển polygon về cùng CRS, point-in-polygon, ghi `spatial_match_count`, `derived_location_id`, cờ unmatched/multiple/boundary. Không tự gán điểm ngoài polygon.

Kết quả kiểm tra tọa độ đón và trả khách trên toàn bộ hai tệp có tọa độ:

|   year | role    |   checked |    valid |   unmatched |   multi |   boundary | spatial_success_rate   |
|-------:|:--------|----------:|---------:|------------:|--------:|-----------:|:-----------------------|
|   2009 | pickup  |  14092413 | 13879090 |       86398 |       0 |          0 | 97.8732%               |
|   2009 | dropoff |  14092413 | 13882754 |       94586 |       0 |          0 | 97.8411%               |
|   2010 | pickup  |  14863778 | 14595514 |       77161 |       0 |          0 | 97.6761%               |
|   2010 | dropoff |  14863778 | 14600768 |       89775 |       0 |          0 | 97.6265%               |

## 9. Dị thường dữ liệu

Top kết quả theo số dòng vi phạm. Các quy tắc P99 sử dụng ngưỡng riêng cho từng tệp. Giá trị trùng tại ngưỡng có thể làm tỷ lệ vượt ngưỡng thấp hơn 1%.

| file                            | rule_id          |   checked_rows |   failed_rows | failed_rate   | severity   |
|:--------------------------------|:-----------------|---------------:|--------------:|:--------------|:-----------|
| yellow_tripdata_2009-01.parquet | DQ-CODE-002      |       14092413 |      14092413 | 100.0000%     | Medium     |
| yellow_tripdata_2020-01.parquet | DQ-AMOUNT-007    |        6405008 |       1951061 | 30.4615%      | Medium     |
| yellow_tripdata_2020-01.parquet | DQ-AMOUNT-006    |        6405008 |       1951061 | 30.4615%      | Medium     |
| yellow_tripdata_2026-01.parquet | DQ-AMOUNT-006    |        3724889 |       1432812 | 38.4659%      | Medium     |
| yellow_tripdata_2026-01.parquet | DQ-AMOUNT-007    |        3724889 |       1432500 | 38.4575%      | Medium     |
| yellow_tripdata_2025-01.parquet | DQ-AMOUNT-006    |        3475226 |       1111807 | 31.9924%      | Medium     |
| yellow_tripdata_2025-01.parquet | DQ-AMOUNT-007    |        3475226 |       1111802 | 31.9922%      | Medium     |
| yellow_tripdata_2026-01.parquet | DQ-PASSENGER-001 |        3724889 |       1088058 | 29.2105%      | Medium     |
| yellow_tripdata_2026-01.parquet | DQ-CODE-002      |        3724889 |       1088058 | 29.2105%      | Medium     |
| yellow_tripdata_2023-01.parquet | DQ-AMOUNT-007    |        3066766 |        831520 | 27.1139%      | Medium     |
| yellow_tripdata_2023-01.parquet | DQ-AMOUNT-006    |        3066766 |        831520 | 27.1139%      | Medium     |
| yellow_tripdata_2024-01.parquet | DQ-AMOUNT-006    |        2964624 |        761838 | 25.6976%      | Medium     |
| yellow_tripdata_2024-01.parquet | DQ-AMOUNT-007    |        2964624 |        761838 | 25.6976%      | Medium     |
| yellow_tripdata_2022-01.parquet | DQ-AMOUNT-006    |        2463931 |        745970 | 30.2756%      | Medium     |
| yellow_tripdata_2022-01.parquet | DQ-AMOUNT-007    |        2463931 |        745970 | 30.2756%      | Medium     |
| yellow_tripdata_2015-01.parquet | DQ-AMOUNT-006    |       12741035 |        691080 | 5.4240%       | Medium     |
| yellow_tripdata_2015-01.parquet | DQ-AMOUNT-007    |       12741035 |        691069 | 5.4240%       | Medium     |
| yellow_tripdata_2025-01.parquet | DQ-PASSENGER-001 |        3475226 |        540149 | 15.5428%      | Medium     |
| yellow_tripdata_2025-01.parquet | DQ-CODE-002      |        3475226 |        540149 | 15.5428%      | Medium     |
| yellow_tripdata_2021-01.parquet | DQ-AMOUNT-007    |        1369769 |        387096 | 28.2599%      | Medium     |

Tỷ lệ của một số quy tắc chung trên cả 18 mẫu:

|   Năm | Lệch tổng tiền > 0,05 USD   | Dòng trùng hoàn toàn   | Thiếu số khách   | Pickup ngoài kỳ   |
|------:|:----------------------------|:-----------------------|:-----------------|:------------------|
|  2009 | 0.0056%                     | 0.0002%                | 0.0000%          | 0.0000%           |
|  2010 | 1.5875%                     | 0.0001%                | 0.0000%          | 0.0000%           |
|  2011 | 0.0001%                     | 0.0008%                | 0.0000%          | 0.0000%           |
|  2012 | 0.0000%                     | 0.0005%                | 0.0000%          | 0.0000%           |
|  2013 | 0.0000%                     | 0.0010%                | 0.0000%          | 0.0000%           |
|  2014 | 0.0718%                     | 0.0012%                | 0.0000%          | 0.0000%           |
|  2015 | 5.4240%                     | 0.0018%                | 0.0000%          | 0.0000%           |
|  2016 | 0.0007%                     | 0.0000%                | 0.0000%          | 0.0000%           |
|  2017 | 0.1980%                     | 0.0000%                | 0.0000%          | 0.0000%           |
|  2018 | 0.1725%                     | 0.0000%                | 0.0000%          | 0.0039%           |
|  2019 | 0.2102%                     | 0.0000%                | 0.3725%          | 0.0070%           |
|  2020 | 30.4615%                    | 0.2022%                | 1.0217%          | 0.0033%           |
|  2021 | 28.2599%                    | 0.0000%                | 7.1802%          | 0.0018%           |
|  2022 | 30.2756%                    | 0.0000%                | 2.9020%          | 0.0021%           |
|  2023 | 27.1139%                    | 0.0000%                | 2.3394%          | 0.0016%           |
|  2024 | 25.6976%                    | 0.0000%                | 4.7278%          | 0.0006%           |
|  2025 | 31.9922%                    | 0.0000%                | 15.5428%         | 0.0006%           |
|  2026 | 38.4575%                    | 0.0000%                | 29.2105%         | 0.0002%           |

Mẫu có tỷ lệ cao nhất theo từng quy tắc trong bảng trên:

| rule_id          |   year |   failed_rows |   checked_rows | failed_rate   |
|:-----------------|-------:|--------------:|---------------:|:--------------|
| DQ-AMOUNT-007    |   2026 |       1432500 |        3724889 | 38.4575%      |
| DQ-DUP-001       |   2020 |         12949 |        6405008 | 0.2022%       |
| DQ-PASSENGER-001 |   2026 |       1088058 |        3724889 | 29.2105%      |
| DQ-TIME-004      |   2019 |           537 |        7696617 | 0.0070%       |

Percentile theo file:

| file                            |   dur_p50 |   dur_p90 |   dur_p95 |   dur_p99 |          dur_max |   dist_p99 |   speed_p99 |        speed_max |
|:--------------------------------|----------:|----------:|----------:|----------:|-----------------:|-----------:|------------:|-----------------:|
| yellow_tripdata_2009-01.parquet |   9       |   20.0833 |   25.15   |   39.7    |  60554.8         |      17.1  |     44.7    |  59580           |
| yellow_tripdata_2010-01.parquet |   9       |   20      |   25      |   38      |  20170.5         |      17.39 |     36.5265 |  64800           |
| yellow_tripdata_2011-01.parquet |   9.75    |   22      |   27.2833 |   42.6    |  90791.5         |      17.6  |     35.2941 |  66600           |
| yellow_tripdata_2012-01.parquet |   9.33333 |   21      |   26      |   39.0167 |  40323.8         |      17.8  |     37.7924 | 196920           |
| yellow_tripdata_2013-01.parquet |   9.25    |   21.25   |   26.9667 |   41.6167 |      1.16541e+06 |      18    |     37.6615 | 125280           |
| yellow_tripdata_2014-01.parquet |  10       |   23.1667 |   29.2167 |   46      |      1.00928e+06 |      18.05 |     36.4675 |  83880           |
| yellow_tripdata_2015-01.parquet |   9.95    |   23.45   |   29.5833 |   46.7667 | 548556           |      18.22 |     36.1165 |      2.02838e+08 |
| yellow_tripdata_2016-01.parquet |  10.4667  |   25.5167 |   32.7    |   53.9    | 119913           |      18.65 |     35.7919 |      3.8859e+08  |
| yellow_tripdata_2017-01.parquet |  10.3     |   25.4667 |   32.6833 |   52.6667 |   1439.93        |      18.71 |     35.5556 |  81720           |
| yellow_tripdata_2018-01.parquet |  10.3667  |   25.6833 |   33.0333 |   54.4667 |   5382.07        |      18.72 |     34.9091 |      1.01812e+07 |
| yellow_tripdata_2019-01.parquet |  10.1833  |   25.65   |   33.1167 |   53.7167 |  43648           |      18.96 |     36.0442 |  73440           |
| yellow_tripdata_2020-01.parquet |  10.4833  |   25.6167 |   33.05   |   53.4333 |   8525.12        |      19.1  |     36.8182 | 194068           |
| yellow_tripdata_2021-01.parquet |   9.06667 |   22.8667 |   30.3667 |   51.4167 |  28817.7         |      19.24 |     38.3665 |      1.05412e+06 |
| yellow_tripdata_2022-01.parquet |  10.1833  |   24.6333 |   31.9333 |   50.85   |   8513.18        |      19.7  |     39.2259 |      7.40846e+06 |
| yellow_tripdata_2023-01.parquet |  11.5167  |   27.9417 |   36.4667 |   57.25   |  10029.2         |      20.06 |     38.0926 |      2.58928e+06 |
| yellow_tripdata_2024-01.parquet |  11.6333  |   28.8667 |   37.9333 |   60.45   |   9455.4         |      20    |     37.008  |      1.44333e+06 |
| yellow_tripdata_2025-01.parquet |  11.7     |   27.55   |   36.2    |   58.9167 |   5626.32        |      19.5  |     35.5423 |      3.7225e+06  |
| yellow_tripdata_2026-01.parquet |  13.3667  |   32.25   |   42.75   |   71.4333 |   7507.9         |      19.54 |     35.2267 |      2.2189e+06  |

`10_anomaly_summary.csv` chứa điều kiện SQL, số dòng kiểm tra, số dòng vi phạm, tỷ lệ, mức độ và khuyến nghị theo tệp. Các quy tắc có thể cùng gắn cờ một dòng. `11_anomaly_samples.parquet` có tối đa 3 mẫu cho mỗi quy tắc chính trên mỗi tệp và tối đa 10 mẫu không gian cho mỗi vai trò pickup/dropoff. Giá trị âm được gắn cờ để kiểm tra giao dịch đảo hoặc điều chỉnh. Kiểm tra cân bằng tiền dùng dung sai 0,01 và 0,05 USD, với khoản phí thiếu tạm tính bằng 0 khi cộng. Các chênh lệch cần được đối chiếu với cách ghi từng khoản phí trước khi kết luận.

Số dòng được gắn cờ khi kiểm tra phí theo thời điểm hoặc địa điểm. `—` biểu thị quy tắc không áp dụng cho schema của tệp. Cần xem lại timestamp và cách nhà cung cấp ghi phí cho các dòng được gắn cờ.

|   Năm |   Phí sân bay ngoài JFK/LGA | Phí CBD trước mốc 05/01/2025   |   Phụ phí trước mốc quy tắc |
|------:|----------------------------:|:-------------------------------|----------------------------:|
|  2011 |                           0 | —                              |                           1 |
|  2012 |                           0 | —                              |                           0 |
|  2013 |                           0 | —                              |                           2 |
|  2014 |                           0 | —                              |                          25 |
|  2015 |                           0 | —                              |                           0 |
|  2016 |                           0 | —                              |                           0 |
|  2017 |                           0 | —                              |                           0 |
|  2018 |                           0 | —                              |                          51 |
|  2019 |                           0 | —                              |                          71 |
|  2020 |                           0 | —                              |                          29 |
|  2021 |                           0 | —                              |                           3 |
|  2022 |                        5630 | —                              |                          13 |
|  2023 |                       21125 | —                              |                           1 |
|  2024 |                       10887 | —                              |                           4 |
|  2025 |                        8076 | 401                            |                           0 |
|  2026 |                        6080 | 0                              |                           0 |

## 10. Data Quality Rules

Rule registry ở `09_data_quality_rules.csv`; nhóm FILE, SCHEMA, TIME, PASSENGER, DISTANCE, LOCATION, CODE, AMOUNT, DUP và SPATIAL. `Critical/High` không đồng nghĩa xóa; pipeline mặc định quarantine hoặc giữ-và-gắn-cờ theo ảnh hưởng.

## 11. Canonical schema và Staging

Staging tối thiểu gồm canonical fields trong `04_schema_evolution.csv`, cộng `source_file`, `source_row_group`, `ingested_at`, `schema_version`, `record_hash`, `cast_error_flags`, `dq_flags`, tọa độ gốc và LocationID native/derived tách biệt. `record_hash` chỉ phục vụ phát hiện ứng viên trùng, không phải trip ID chính thức.

## 12. Grain, fact và dimension sơ bộ

**Grain:** một dòng fact đại diện một bản ghi chuyến Yellow Taxi hoàn tất từ meter-on đến meter-off; những dòng không chứng minh được hoàn tất được giữ ở quarantine/staging, không ép vào trusted fact.

`fact_taxi_trip`: surrogate key; pickup/dropoff date/time/zone keys; vendor/payment/rate keys; trip_count=1; passenger_count; distance; duration; speed; fare/extra/tax/tip/tolls/surcharges/total; source lineage; DQ flags. Role-playing: Pickup/Dropoff Date, Time và Zone.

Dimensions có bằng chứng từ yêu cầu phân tích: `dim_date` (day-month-year, weekday), `dim_time` (hour bands), `dim_zone` (borough/zone/service zone/geometry reference), `dim_vendor`, `dim_payment_type`, `dim_rate_code`. Domain version/SCD cần thiết nếu nghĩa mã thay đổi theo thời gian.

## 13. Kiến trúc đề xuất

```mermaid
flowchart LR
  A[Official raw + checksums] --> B[Versioned Staging + lineage]
  B --> Q[DQ quarantine/flags]
  B --> C[Conformed DDS dimensions]
  C --> F[fact_taxi_trip]
  F --> R[OLAP / Power BI / map]
  Z[Zone CSV + shape] --> C
```

## 14. Hạn chế

- Khảo sát bao phủ tháng 1 của 18 năm. Các tháng còn lại cần được kiểm tra khi nạp dữ liệu vào kho.
- Data dictionary hiện hành không mô tả đầy đủ domain lịch sử 2009/2010; cần tài liệu versioned hoặc xác nhận nghiệp vụ.
- Phần spatial row-level trên 2009/2010 nên chạy batch riêng và kiểm định predicate (`within` so với `covers`) trước khi nạp chính thức.
- User Guide 2019 còn mô tả CSV/cadence cũ, trong khi trang hiện tại nói Parquet và công bố hàng tháng; ưu tiên trạng thái trang tại ngày truy cập.

## 15. Kết luận và quyết định cần thống nhất

Nhóm cần chốt: (1) ngưỡng thời lượng/vận tốc nghiệp vụ sau khi xem percentile; (2) policy passenger >6 và zero; (3) xử lý giao dịch âm/đảo; (4) tolerance cân bằng tiền; (5) predicate spatial và Unknown key; (6) duplicate survivorship; (7) domain mã theo thời gian; (8) whether revenue uses pickup or dropoff zone; (9) SCD strategy cho dimensions.

## Tài liệu tham khảo

Các URL chính thức nêu ở mục 3. Danh mục nguồn gốc lập ngày 2026-10-30. Số liệu của bản mở rộng được tính lại từ các tệp Parquet có SHA-256 trong `representative_files.csv`.

from __future__ import annotations

import json

import pandas as pd

from common import ANOMALIES, CHECKED_AT, MAPPINGS, PROFILES, REPORTS, TLC_PAGE, init_dirs, logger
from run_data_quality_checks import source_mapping

CANONICAL=["vendor_id","pickup_datetime","dropoff_datetime","passenger_count","trip_distance","pickup_longitude","pickup_latitude","dropoff_longitude","dropoff_latitude","rate_code_id","store_and_fwd_flag","pu_location_id","do_location_id","payment_type_id","fare_amount","extra","mta_tax","tip_amount","tolls_amount","improvement_surcharge","total_amount","congestion_surcharge","airport_fee","cbd_congestion_fee"]
KEYMAP={"vendor":"vendor_id","pickup":"pickup_datetime","dropoff":"dropoff_datetime","passenger":"passenger_count","distance":"trip_distance","pu_lon":"pickup_longitude","pu_lat":"pickup_latitude","do_lon":"dropoff_longitude","do_lat":"dropoff_latitude","rate":"rate_code_id","store":"store_and_fwd_flag","pu":"pu_location_id","do":"do_location_id","payment":"payment_type_id","fare":"fare_amount","extra":"extra","mta":"mta_tax","tip":"tip_amount","tolls":"tolls_amount","improvement":"improvement_surcharge","total":"total_amount","congestion":"congestion_surcharge","airport":"airport_fee","cbd":"cbd_congestion_fee"}
TYPES={"vendor_id":"VARCHAR","pickup_datetime":"TIMESTAMP","dropoff_datetime":"TIMESTAMP","passenger_count":"DECIMAL(8,2)","trip_distance":"DOUBLE","pickup_longitude":"DOUBLE","pickup_latitude":"DOUBLE","dropoff_longitude":"DOUBLE","dropoff_latitude":"DOUBLE","rate_code_id":"VARCHAR","store_and_fwd_flag":"VARCHAR(1)","pu_location_id":"INTEGER","do_location_id":"INTEGER","payment_type_id":"VARCHAR","fare_amount":"DECIMAL(12,2)","extra":"DECIMAL(12,2)","mta_tax":"DECIMAL(12,2)","tip_amount":"DECIMAL(12,2)","tolls_amount":"DECIMAL(12,2)","improvement_surcharge":"DECIMAL(12,2)","total_amount":"DECIMAL(12,2)","congestion_surcharge":"DECIMAL(12,2)","airport_fee":"DECIMAL(12,2)","cbd_congestion_fee":"DECIMAL(12,2)"}


def schema_evolution(schema):
    lookup={(int(r.year),r.column_name):r for r in schema.itertuples()}; rows=[]
    versions = {year: source_mapping(group.column_name) for year, group in schema.groupby("year")}
    for cf in CANONICAL:
        vals={}; types=set(); present=[]
        for y, mapping in versions.items():
            inv={KEYMAP[k]:v for k,v in mapping.items() if k in KEYMAP}
            src=inv.get(cf,""); rec=lookup.get((y,src)) if src else None
            vals[str(y)]=(f"{src} [{rec.logical_type}]" if rec else "—")
            if rec: types.add(rec.logical_type); present.append(y)
        change=[]
        names=[v.split(" [")[0] for v in vals.values() if v!="—"]
        if len(set(names))>1: change.append("renamed/case changed")
        if len(types)>1: change.append("type changed")
        if len(present)<len(versions): change.append("not present in all versions")
        rule="Keep source lineage and cast to canonical type; distinguish absent source columns, observed nulls, and cast failures"
        if cf.endswith("location_id"): rule="Use native LocationID when present; derive a separate spatial-match field from coordinates for legacy coordinate files; never overwrite raw"
        rows.append({"Canonical field":cf,**vals,"Thay đổi":"; ".join(change) or "stable","Quy tắc chuẩn hóa":rule})
    pd.DataFrame(rows).to_csv(PROFILES/"04_schema_evolution.csv",index=False,encoding="utf-8-sig")


def mapping(schema):
    rows=[]
    versions = {year: source_mapping(group.column_name) for year, group in schema.groupby("year")}
    for r in schema.itertuples():
        y=int(r.year); rev={v:KEYMAP[k] for k,v in versions[y].items() if k in KEYMAP}; cf=rev.get(r.column_name,"source_extra__"+r.column_name.lower())
        transform=f"TRY_CAST({r.column_name} AS {TYPES.get(cf,'VARCHAR')}); retain raw value and source lineage"
        target="fact_taxi_trip" if cf in CANONICAL else "stg_yellow_taxi_trip"
        tf=cf if target=="fact_taxi_trip" else cf
        dq="DQ-SCHEMA-001"
        if "datetime" in cf: dq="DQ-TIME-001..005"
        elif "location" in cf or "longitude" in cf or "latitude" in cf: dq="DQ-LOCATION-001..004 / DQ-SPATIAL-001..002"
        elif cf.endswith("amount") or cf in ("extra","mta_tax","improvement_surcharge","congestion_surcharge","airport_fee","cbd_congestion_fee"): dq="DQ-AMOUNT-001..007"
        rows.append({"Source file/version":r.file,"Source field":r.column_name,"Source type":r.logical_type,"Canonical field":cf,"Staging type":TYPES.get(cf,"VARCHAR"),"Target table":target,"Target field":tf,"Transformation":transform,"DQ rule":dq})
    pd.DataFrame(rows).to_csv(MAPPINGS/"12_source_to_target_mapping.csv",index=False,encoding="utf-8-sig")


def dq_rules(anom):
    defs=anom.sort_values(["rule_id","year"]).groupby("rule_id",as_index=False).first()
    agg=anom.groupby("rule_id",as_index=False).agg(checked_rows=("checked_rows","sum"),failed_rows=("failed_rows","sum"))
    out=defs[["rule_id","description","condition","severity","recommendation"]].merge(agg,on="rule_id")
    out["failed_rate"]=out.failed_rows/out.checked_rows
    out.insert(1,"group",out.rule_id.str.extract(r"DQ-([A-Z]+)-")[0]); out.insert(2,"field","see condition")
    out=out.rename(columns={"rule_id":"Mã rule","group":"Nhóm","field":"Trường","condition":"Điều kiện kiểm tra","severity":"Mức độ","failed_rows":"Số dòng lỗi","failed_rate":"Tỷ lệ","recommendation":"Cách xử lý","description":"Mô tả","checked_rows":"Số dòng kiểm tra"})
    extras=pd.DataFrame([
      {"Mã rule":"DQ-FILE-001","Nhóm":"FILE","Trường":"file","Điều kiện kiểm tra":"HTTP status not 200/206 or unreadable Parquet footer","Mức độ":"Critical","Số dòng lỗi":0,"Tỷ lệ":0,"Cách xử lý":"Reject file; retain log; retry official URL","Mô tả":"File inaccessible/corrupt","Số dòng kiểm tra":0},
      {"Mã rule":"DQ-SCHEMA-001","Nhóm":"SCHEMA","Trường":"schema","Điều kiện kiểm tra":"Actual field/type differs from version mapping","Mức độ":"Info","Số dòng lỗi":0,"Tỷ lệ":0,"Cách xử lý":"Apply versioned mapping; do not treat valid evolution as row error","Mô tả":"Schema evolution","Số dòng kiểm tra":0}])
    pd.concat([out,extras],ignore_index=True).to_csv(ANOMALIES/"09_data_quality_rules.csv",index=False,encoding="utf-8-sig")


def md_table(df,cols=None,n=20):
    x=df[cols] if cols else df; return x.head(n).to_markdown(index=False)


def report():
    mf=pd.read_csv(PROFILES/"01_yellow_taxi_file_manifest.csv"); fp=pd.read_csv(PROFILES/"02_parquet_file_profile.csv"); sc=pd.read_csv(PROFILES/"03_schema_by_file.csv", keep_default_na=False); zi=pd.read_csv(PROFILES/"06_taxi_zone_lookup_issues.csv"); sp=pd.read_csv(PROFILES/"07_shapefile_profile.csv"); cp=pd.read_csv(PROFILES/"08_csv_shapefile_comparison.csv"); an=pd.read_csv(ANOMALIES/"10_anomaly_summary.csv"); ds=pd.read_csv(ANOMALIES/"distribution_percentiles.csv")
    total=int(fp.total_rows.sum()); linked=int(mf.file_name.fillna("").ne("").sum()); missing=int(mf.file_name.fillna("").eq("").sum())
    recheck = json.loads((PROFILES / "2024_01_recheck.json").read_text(encoding="utf-8"))
    jan2024 = fp.loc[fp.year.eq(2024)].iloc[0]
    comparison = (
        an.loc[an.rule_id.isin(["DQ-TIME-004", "DQ-PASSENGER-001", "DQ-DUP-001", "DQ-AMOUNT-007"])]
          .pivot(index="year", columns="rule_id", values="failed_rate")
          .rename(columns={"DQ-TIME-004":"Pickup ngoài kỳ", "DQ-PASSENGER-001":"Thiếu số khách",
                           "DQ-DUP-001":"Dòng trùng hoàn toàn", "DQ-AMOUNT-007":"Lệch tổng tiền > 0,05 USD"})
          .map(lambda rate: f"{rate:.4%}").reset_index().rename(columns={"year":"Năm"})
    )
    schema_fields = ["PULocationID", "RatecodeID", "passenger_count", "congestion_surcharge", "airport_fee", "cbd_congestion_fee"]
    observed_types = (
        sc.assign(field=sc.column_name.str.casefold())
          .pivot(index="year", columns="field", values="logical_type")
          .reindex(columns=[field.casefold() for field in schema_fields])
          .set_axis(schema_fields, axis=1).fillna("—").reset_index().rename(columns={"year":"Năm"})
    )
    highlights = (
        an.loc[an.rule_id.isin(["DQ-TIME-004", "DQ-PASSENGER-001", "DQ-DUP-001", "DQ-AMOUNT-007"])]
          .sort_values(["rule_id", "failed_rate", "year"], ascending=[True, False, True])
          .drop_duplicates("rule_id")[["rule_id", "year", "failed_rows", "checked_rows", "failed_rate"]]
    )
    highlights.failed_rate = highlights.failed_rate.map(lambda rate: f"{rate:.4%}")
    spatial = pd.read_csv(ANOMALIES / "legacy_spatial_summary.csv")
    spatial.spatial_success_rate = spatial.spatial_success_rate.map(lambda rate: f"{rate:.4%}")
    top=an.sort_values("failed_rows",ascending=False)[["file","rule_id","checked_rows","failed_rows","failed_rate","severity"]].head(20).copy(); top.failed_rate=top.failed_rate.map(lambda x:f"{x:.4%}")
    shpmetrics=dict(zip(sp.metric,sp.value)); cmpissues=int(cp.issues.fillna("").ne("").sum())
    fee_results = an.loc[an.rule_id.isin(["DQ-AMOUNT-008", "DQ-AMOUNT-009", "DQ-AMOUNT-010"])]
    fee_flags = fee_results.pivot(index="year", columns="rule_id", values="failed_rows").astype("Int64")
    fee_flags = fee_flags.astype("string").fillna("—").reset_index().rename(columns={
        "year":"Năm", "DQ-AMOUNT-008":"Phí sân bay ngoài JFK/LGA",
        "DQ-AMOUNT-009":"Phí CBD trước mốc 05/01/2025",
        "DQ-AMOUNT-010":"Phụ phí trước mốc quy tắc",
    })
    text=f"""# NYC Yellow Taxi Source Survey and Data Quality Report

**Ngày khảo sát ban đầu:** {CHECKED_AT} (Asia/Bangkok)

**Nguồn chính:** {TLC_PAGE}

**Phạm vi mở rộng:** 18 tệp Parquet tháng 1, mỗi năm một tệp từ 2009 đến 2026, cùng Taxi Zone CSV và Shapefile.

## 1. Executive Summary

Khảo sát đọc metadata của **{len(fp)} tệp Parquet** và chạy truy vấn tổng hợp trên toàn bộ **{total:,} dòng**. Danh mục gốc ghi nhận **{linked}** liên kết tháng Yellow Taxi trong khung 2009–2026 và **{missing}** vị trí không được parser nhận diện tại thời điểm lập danh mục.

Các vị trí không có anchor trong HTML crawl: 2023-05, 2023-07 đến 2023-11; 2024-01 đến 2024-03; và 2026-10 đến 2026-12. Đây là kết quả crawl trang tại ngày kiểm tra, không phải khẳng định file vật lý không tồn tại; cần điều tra riêng nếu backfill production.

Hai mẫu tháng 1/2009 và 1/2010 dùng tọa độ. Kiểm tra bổ sung cho thấy **mẫu tháng 1/2011 đã có `PULocationID` và `DOLocationID`**. Đây là thời điểm xuất hiện sớm nhất quan sát được trong các tệp Parquet tải về. Staging cần nhận diện schema theo cột thực tế và lưu thông tin nguồn.

## 2. Phạm vi và phương pháp

- Giữ nguyên danh mục crawl và ngày khảo sát ban đầu. Bổ sung tháng 1 của 2011–2014, 2016–2018 và 2020–2023 từ các URL đã ghi trong danh mục.
- Tháng 1/2024 thay cho tháng 4/2024. [URL Parquet trên CDN của TLC]({recheck['url']}) trả HTTP {recheck['http_status']} tại lần kiểm tra bổ sung ngày {recheck['checked_at'][:10]}. Bản lưu cục bộ khớp SHA-256 của danh mục ETL, có {recheck['size_bytes']:,} byte và đọc được {int(jan2024.total_rows):,} dòng. Bằng chứng ở `2024_01_recheck.json` và `representative_files.csv`.
- Mỗi tệp được xác nhận đọc được footer và ghi SHA-256. Sáu mẫu tháng 1 giữ lại từ khảo sát gốc khớp SHA-256 đã ghi trong `representative_files_2026-10-30.csv`. Mười một mẫu bổ sung khớp dung lượng trong danh mục gốc và lần này mới ghi SHA-256.
- PyArrow đọc footer, schema, row-group statistics. DuckDB quét toàn file để tính DQ và percentile. Không sửa raw.
- Ngưỡng duration/distance/speed dùng P99 quan sát của từng file như cờ thống kê; không khẳng định mọi dòng trên P99 là sai.
- Quy tắc có điều kiện áp dụng theo các cột có trong tệp. Bộ kiểm tra giới hạn mã vendor/payment dùng các năm có phạm vi mã đã thiết lập trong khảo sát gốc. Chi tiết mẫu và điều kiện được lưu theo từng tệp.

Tài liệu đồ án yêu cầu phân tích chuyến/hành khách theo thời gian, doanh thu theo borough/vendor, payment, pickup/dropoff, nhóm hành khách/rate/distance, tuyến phổ biến, tip và tốc độ. Các yêu cầu này là căn cứ cho grain, fact và dimension dưới đây.

## 3. Danh mục nguồn

| Nguồn | URL tải/chứng cứ | Vai trò |
|---|---|---|
| TLC Trip Record Data | {TLC_PAGE} | Trang gốc/crawl manifest |
| Yellow dictionary (18-03-2025) | https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf | Ý nghĩa trường và domain hiện hành |
| Trip Record User Guide | https://www.nyc.gov/assets/tlc/downloads/pdf/trip_record_user_guide.pdf | Grain và lịch sử nguồn |
| Working With Parquet | https://www.nyc.gov/assets/tlc/downloads/pdf/working_parquet_format.pdf | Hướng dẫn định dạng |
| Taxi Zone lookup | https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv | Dimension mô tả |
| Taxi Zone shapefile | https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip | Geometry không gian |

## 4. Khảo sát Yellow Taxi Parquet

{md_table(fp,["file","size_bytes","row_groups","total_rows","num_columns","read_metadata_seconds","status"],len(fp))}

Chi tiết từng cột, physical/logical type, nullable, min/max và null count từ metadata nằm ở `03_schema_by_file.csv`. Nullability mô tả khả năng chứa NULL. Null count để trống khi thiếu thống kê cần thiết từ footer.

## 5. Schema evolution 2009-2026

- 2009: 18 cột, tên như `vendor_name`, `Trip_Pickup_DateTime`, tọa độ `Start_Lon/Lat`; datetime vật lý/logical là string.
- 2010: 18 cột nhưng đổi tên/case (`vendor_id`, `pickup_datetime`, `pickup_longitude`); rate từ double sang string trong mẫu.
- Các mẫu tháng 1/2011 đến tháng 1/2024 có 19 cột, gồm timestamp, LocationID và các trường phí. Chẳng hạn, `congestion_surcharge` có kiểu `double` trong mẫu 2014 và 2018, nhưng metadata chỉ ghi lần lượt 2 và 12 dòng có giá trị. Cần phân biệt sự xuất hiện của cột với mức độ trường được điền.
- Mẫu 2025–2026 có 20 cột, gồm `cbd_congestion_fee`.

Kiểu Arrow quan sát theo mẫu tháng 1. `—` biểu thị cột vắng mặt, `null` là kiểu Arrow của cột.

{md_table(observed_types, n=len(fp))}

Bảng canonical đầy đủ: `04_schema_evolution.csv`. Quy tắc cốt lõi: cast vào cột canonical nhưng đồng thời giữ `source_file`, `source_year_month`, `source_field`, raw value khi cast lỗi và `schema_version`.

## 6. Taxi Zone CSV

CSV có 265 dòng, 4 cột. `LocationID` phải được kiểm chứng theo membership; không suy ra hợp lệ từ min/max. Có {len(zi)} dòng issue/special-case được ghi trong `06_taxi_zone_lookup_issues.csv`; một phần là airport/Unknown/N/A/Outside NYC được chủ động liệt kê, không đồng nghĩa lỗi.

## 7. Taxi Zone Shapefile

- Feature: **{shpmetrics.get('feature_count')}**; geometry: **{shpmetrics.get('geometry_types')}**; CRS: **{shpmetrics.get('crs')}**.
- Geometry null/empty/invalid: **{shpmetrics.get('geometry_null')}/{shpmetrics.get('geometry_empty')}/{shpmetrics.get('geometry_invalid')}**.
- CSV có 265 dòng, shapefile 263 feature; bảng outer comparison có **{cmpissues}** dòng mang cờ khác biệt hoặc chỉ ở một nguồn.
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

{md_table(spatial,["year","role","checked","valid","unmatched","multi","boundary","spatial_success_rate"])}

## 9. Dị thường dữ liệu

Top kết quả theo số dòng vi phạm. Các quy tắc P99 sử dụng ngưỡng riêng cho từng tệp. Giá trị trùng tại ngưỡng có thể làm tỷ lệ vượt ngưỡng thấp hơn 1%.

{md_table(top,n=20)}

Tỷ lệ của một số quy tắc chung trên cả 18 mẫu:

{md_table(comparison,n=len(fp))}

Mẫu có tỷ lệ cao nhất theo từng quy tắc trong bảng trên:

{md_table(highlights)}

Percentile theo file:

{md_table(ds,["file","dur_p50","dur_p90","dur_p95","dur_p99","dur_max","dist_p99","speed_p99","speed_max"],len(fp))}

`10_anomaly_summary.csv` chứa điều kiện SQL, số dòng kiểm tra, số dòng vi phạm, tỷ lệ, mức độ và khuyến nghị theo tệp. Các quy tắc có thể cùng gắn cờ một dòng. `11_anomaly_samples.parquet` có tối đa 3 mẫu cho mỗi quy tắc chính trên mỗi tệp và tối đa 10 mẫu không gian cho mỗi vai trò pickup/dropoff. Giá trị âm được gắn cờ để kiểm tra giao dịch đảo hoặc điều chỉnh. Kiểm tra cân bằng tiền dùng dung sai 0,01 và 0,05 USD, với khoản phí thiếu tạm tính bằng 0 khi cộng. Các chênh lệch cần được đối chiếu với cách ghi từng khoản phí trước khi kết luận.

Số dòng được gắn cờ khi kiểm tra phí theo thời điểm hoặc địa điểm. `—` biểu thị quy tắc không áp dụng cho schema của tệp. Cần xem lại timestamp và cách nhà cung cấp ghi phí cho các dòng được gắn cờ.

{md_table(fee_flags, n=len(fp))}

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

Các URL chính thức nêu ở mục 3. Danh mục nguồn gốc lập ngày {CHECKED_AT}. Số liệu của bản mở rộng được tính lại từ các tệp Parquet có SHA-256 trong `representative_files.csv`.
"""
    (REPORTS/"NYC_Yellow_Taxi_Source_Survey_and_Data_Quality_Report.md").write_text(text,encoding="utf-8")


def main():
    init_dirs(); log=logger("generate_deliverables")
    schema=pd.read_csv(PROFILES/"03_schema_by_file.csv", keep_default_na=False); anom=pd.read_csv(ANOMALIES/"10_anomaly_summary.csv")
    schema_evolution(schema); mapping(schema); dq_rules(anom); report(); log.info("Generated schema evolution, DQ registry, mapping and report")


if __name__=="__main__": main()

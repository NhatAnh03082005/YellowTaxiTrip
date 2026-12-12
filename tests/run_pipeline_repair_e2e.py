"""Tiny end-to-end acceptance, ONLY inside the disposable repair Docker network.

Run in a writable private copy with PROJECT_ROOT=/tmp/repair and database
pipeline_repair_e2e_96db on repair-pg. Never reads production configuration.
"""
import csv
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path('/tmp/repair')
DB='pipeline_repair_e2e_96db'


def main():
    if os.environ.get('PROJECT_ROOT')!=str(ROOT) or not Path('/.dockerenv').exists():
        raise RuntimeError('Disposable Docker runtime and private copy required')
    os.environ.update(POSTGRES_HOST='repair-pg',POSTGRES_PORT='5432',POSTGRES_HOST_PORT='5432',
        POSTGRES_DB=DB,POSTGRES_USER='postgres',POSTGRES_PASSWORD='',DBT_HOST='repair-pg',DBT_PORT='5432',
        DBT_PROFILES_DIR=str(ROOT/'.dbt'),MAGE_STAGE_LOAD_MODE='direct',MAGE_PREPARE_MODE='streaming',
        MAGE_STAGE_STORAGE='slim',ALLOW_STAGING_CLEANUP='1',MAGE_BATCH_SIZE='2')
    sys.path[:0]=[str(ROOT),str(ROOT/'deployment/scripts'),str(ROOT/'mage_project')]
    import run_24_month_backfill as runner
    from utils.parquet_utils import calculate_file_sha256,inspect_parquet
    import pyarrow as pa
    import pyarrow.parquet as pq
    target=runner.execute('SELECT current_database() db,inet_server_addr() host,inet_server_port() port',fetch=True)[0]
    assert target['db']==DB and target['port']==5432,target
    assert not runner.execute("SELECT 1 FROM information_schema.tables WHERE table_schema='control'",fetch=True),'Target must be empty'
    if not runner.execute("SELECT 1 FROM pg_roles WHERE rolname='nyc_taxi'",fetch=True):
        runner.execute('CREATE ROLE nyc_taxi')
    sql='\n'.join(line for line in (ROOT/'sql/bootstrap/000_full_database_bootstrap.sql').read_text().splitlines()
                  if not line.lstrip().startswith('\\'))
    # Provision pre-011 metadata, then exercise the additive populated upgrade.
    pre011=sql.split('-- SOURCE: sql/migrations/011_durable_ingestion_ownership.sql')[0]
    with runner.connection() as connection:
        with connection.cursor() as cursor:cursor.execute(pre011)
    legacy_run=runner.create_backfill_run(['2025-06'])
    legacy=runner.execute("SELECT * FROM control.start_batch('pl_taxi_master','yellow_taxi_tripdata',"
                          "'BACKFILL','1970-01-01'::timestamptz)",fetch=True)[0]['batch_id']
    runner.execute("SELECT control.discover_file(%s,'yellow_tripdata_2025-06.parquet','2025-06','fixture',NULL)",(legacy,))
    runner.update_backfill_file(legacy_run,'2025-06','RUNNING',batch_id=legacy)
    runner.execute("SELECT control.fail_batch(%s,'FIXTURE_INTERRUPTION','Synthetic pre-upgrade attempt')",(legacy,))
    legacy_child=runner.execute('SELECT * FROM control.etl_backfill_file WHERE backfill_run_id=%s',(legacy_run,),fetch=True)
    migration='\n'.join(line for line in (ROOT/'sql/migrations/011_durable_ingestion_ownership.sql').read_text().splitlines()
                        if not line.lstrip().startswith('\\'))
    with runner.connection() as connection:
        with connection.cursor() as cursor:cursor.execute(migration)
    upgraded=runner.execute('SELECT backfill_run_id,source_year_month,status FROM control.etl_batch WHERE batch_id=%s',
                            (legacy,),fetch=True)[0]
    assert upgraded==dict(backfill_run_id=legacy_run,source_year_month='2025-06',status='FAILED'),upgraded
    assert runner.execute('SELECT * FROM control.etl_backfill_file WHERE backfill_run_id=%s',
                          (legacy_run,),fetch=True)==legacy_child
    runner.execute("INSERT INTO stage.taxi_zone_raw(location_id,borough,zone_name,service_zone) "
                   "SELECT i,'Queens','Synthetic zone '||i,'Fixture' FROM generate_series(1,265) i")
    (ROOT/'.dbt').mkdir(exist_ok=True)
    (ROOT/'.dbt/profiles.yml').write_text((ROOT/'dbt_project/profiles.yml.example').read_text())
    (ROOT/'.env').write_text('POSTGRES_HOST=repair-pg\nPOSTGRES_HOST_PORT=5432\n')
    data=ROOT/'data'; data.mkdir(exist_ok=True)
    records=[]
    for month in ('2024-05','2024-06'):
        first=datetime.fromisoformat(month+'-01T12:00:00')
        rows=[]
        for i in range(3):
            pickup=first+timedelta(hours=i)
            rows.append(dict(VendorID=1,tpep_pickup_datetime=pickup,tpep_dropoff_datetime=pickup+timedelta(minutes=10),
                passenger_count=1,trip_distance=2.,RatecodeID=1,store_and_fwd_flag='N',PULocationID=132,DOLocationID=138,
                payment_type=1,fare_amount=10.,extra=0.,mta_tax=.5,tip_amount=2.,tolls_amount=0.,
                improvement_surcharge=1.,total_amount=16.,congestion_surcharge=2.5,Airport_fee=0.))
        path=data/('yellow_tripdata_'+month+'.parquet');pq.write_table(pa.Table.from_pylist(rows),path)
        records.append(dict(source_year_month=month,file_name=path.name,source_url=path.as_uri(),
            content_length=path.stat().st_size,last_modified='2024-07-01T00:00:00+00:00',
            sha256=calculate_file_sha256(path),schema_fingerprint=inspect_parquet(path)['schema_fingerprint'],
            schema_version='yt_schema_v001',local_path=path.name,validation_status='VALIDATED'))
    catalog=data/'catalog.csv'
    def publish(rows):
        with catalog.open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(records[0]));writer.writeheader();writer.writerows(rows)
    publish(records)
    registry=data/'registry.csv';registry.write_text('schema_fingerprint,schema_version\n'+records[0]['schema_fingerprint']+',yt_schema_v001\n')
    runner.CATALOG=catalog;runner.SCHEMA_REGISTRY=registry
    def scalar(sql):return next(iter(runner.execute(sql,fetch=True)[0].values()))
    run=runner.create_backfill_run(['2024-05'])
    staged=runner.run_ingestion('2024-05',backfill_run_id=run)
    batch=staged['batch_id']
    real_dbt=runner.run_dbt
    def interrupt(arguments,*args,**kwargs):
        if arguments[0]=='test':raise RuntimeError('Controlled interruption after committed DDS model build')
        return real_dbt(arguments,*args,**kwargs)
    with patch.object(runner,'run_dbt',side_effect=interrupt):
        try:runner.run_downstream(batch)
        except RuntimeError as error:assert 'Controlled interruption' in str(error)
        else:raise AssertionError('Interruption did not fire')
    original=runner.execute('SELECT trip_key,source_record_key,file_version_id FROM dds.fact_taxi_trip ORDER BY trip_key',fetch=True)
    assert len(original)==3,original
    # Preserve a strict subset of committed A to exercise partial same-version Fact.
    runner.execute('DELETE FROM dds.fact_taxi_trip WHERE trip_key=%s',(original[-1]['trip_key'],))
    preserved=original[:2]
    # Isolated simulation of loss of UNLOGGED transient relations, never shared data.
    runner.execute('TRUNCATE stage.yellow_taxi_trip_data,dds.int_taxi_trip_classified')
    runner.execute("UPDATE dds.dbt_minimal_workspace_state SET valid=false")
    b=data/'B.parquet';pq.write_table(pa.Table.from_pylist([rows[0]]),b)
    revised={**records[0],'local_path':b.name,'sha256':calculate_file_sha256(b),'content_length':b.stat().st_size}
    publish([revised,records[1]])
    try:runner.recover_lost_staging(batch,True)
    except RuntimeError as error:assert 'Original recovery bytes unavailable' in str(error)
    else:raise AssertionError('B was accepted as A')
    result=runner.recover_lost_staging(batch,True,recovery_file=data/records[0]['file_name'])
    retry=result['retry_batch_id']
    after=runner.execute('SELECT trip_key,source_record_key,file_version_id FROM dds.fact_taxi_trip ORDER BY trip_key',fetch=True)
    assert len(after)==3 and after[:2]==preserved,(preserved,after)
    assert {r['source_record_key'] for r in after}=={r['source_record_key'] for r in original}
    assert {r['file_version_id'] for r in after}=={original[0]['file_version_id']}
    assert not runner.execute('SELECT file_version_id FROM control.source_file_version WHERE source_file_sha256=%s',
                              (revised['sha256'],),fetch=True),'Revised B was registered/published'
    assert scalar('SELECT count(*) FROM stage.yellow_taxi_trip_data')==0
    assert scalar("SELECT status FROM control.etl_batch WHERE batch_id="+str(retry))=='SUCCESS'
    assert scalar("SELECT cleanup_status FROM control.etl_backfill_file WHERE batch_id="+str(retry))=='SUCCESS'
    publish(records)
    options=SimpleNamespace(continue_run=None,replay_file_version=None,replay_requested_by=None,replay_reason=None,
                            run_type='INCREMENTAL',no_cleanup=False)
    runner.run_files(options,['2024-05','2024-06'])  # Skipped and new in one chronological parent.
    watermark=runner.execute('SELECT * FROM control.etl_watermark',fetch=True)
    runner.run_files(options,['2024-05'])
    assert runner.execute('SELECT * FROM control.etl_watermark',fetch=True)==watermark
    assert scalar('SELECT count(*) FROM dds.fact_taxi_trip')==6
    # Use the real Mage graph scheduler and persisted block outputs, not direct calls.
    from mage_ai.data_preparation.models.pipeline import Pipeline
    import yaml
    metadata=ROOT/'mage_project/pipelines/pl_yellow_taxi_ingestion/metadata.yaml'
    config=yaml.safe_load(metadata.read_text());config['variables_dir']=str(ROOT/'mage_data')
    config['variables'].update(catalog_path=str(catalog),schema_registry_path=str(registry),data_root=str(data),
        source_year_month_from='2024-05',source_year_month_to='2024-05',run_type='BACKFILL')
    metadata.write_text(yaml.safe_dump(config,sort_keys=False))
    pipeline=Pipeline.get('pl_yellow_taxi_ingestion',repo_path=str(ROOT/'mage_project'),use_repo_path=True)
    counts=dict(staging=0,dbt=0,cleanup=0)
    def forbidden(name):
        def fail(*args,**kwargs):counts[name]+=1;raise AssertionError('Unexpected '+name+' dispatch')
        return fail
    # Instrument the actual data publication/controller gates, while graph blocks execute.
    import utils.atomic_stage as atomic
    import deployment.scripts.run_24_month_backfill as native_controller
    with patch.object(atomic,'load_direct',side_effect=forbidden('staging')), \
         patch.object(native_controller,'run_dbt',side_effect=forbidden('dbt')), \
         patch.object(native_controller,'clean_transient_storage',side_effect=forbidden('cleanup')):
        for _ in range(2):
            pipeline.execute_sync(global_vars=config['variables'],run_tests=True)
            saved=pipeline.variable_manager.get_variable(pipeline.uuid,'run_dbt_and_cleanup','output_0')
            assert saved['status']=='SKIPPED' and saved['dds_committed'] is False,saved
    assert not any(counts.values()),counts
    assert runner.execute('SELECT * FROM control.etl_watermark',fetch=True)==watermark
    assert scalar('SELECT count(*) FROM dds.fact_taxi_trip')==6
    latest=runner.execute('SELECT status,error_code FROM control.etl_batch ORDER BY batch_id DESC LIMIT 1',fetch=True)[0]
    assert latest==dict(status='CANCELLED',error_code='ALREADY_PROCESSED'),latest
    print('REPAIR_E2E_PASS '+json.dumps(dict(recovery_retry=retry,fact_rows=6,native_dispatch=counts,target=dict(target)),default=str),flush=True)


if __name__=='__main__':main()


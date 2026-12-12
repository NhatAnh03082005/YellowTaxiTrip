"""Opt-in tests ONLY for the disposable pipeline_repair_test_96db database.

Set PIPELINE_REPAIR_TEST_PORT to its verified loopback Docker mapping. This
suite resets fixture schemas in that exact database; never point it at a demo.
"""
import importlib
import csv
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'mage_project'))
sys.path.insert(0, str(ROOT / 'deployment/scripts'))
DB = 'pipeline_repair_test_96db'


@unittest.skipUnless(os.environ.get('PIPELINE_REPAIR_TEST_PORT'), 'Isolated PostgreSQL target not configured')
class PipelineRepairPostgres(unittest.TestCase):
    def connect(self):
        import psycopg2
        return psycopg2.connect(host='127.0.0.1', port=int(os.environ['PIPELINE_REPAIR_TEST_PORT']),
                                dbname=DB, user='postgres', connect_timeout=5,
                                application_name='isolated_pipeline_repair_tests')

    def query(self, sql, params=None, fetch=False):
        from psycopg2.extras import RealDictCursor
        with self.connect() as connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(sql, params)
                return [dict(row) for row in cursor.fetchall()] if fetch else None

    def setUp(self):
        target = self.query('SELECT current_database() AS db, inet_server_addr()::text AS host, '
                            'inet_server_port() AS port', fetch=True)[0]
        self.assertEqual(target['db'], DB)
        self.assertEqual(target['port'], 5432)
        # Caller verified Docker mapping; never accept localhost's normal PostgreSQL service port.
        self.assertNotIn(int(os.environ['PIPELINE_REPAIR_TEST_PORT']), (5432, 5433))
        self.query('DROP SCHEMA IF EXISTS control,audit,stage,dds,dq CASCADE; '
                   'CREATE SCHEMA control; CREATE SCHEMA audit; CREATE SCHEMA stage; '
                   'CREATE SCHEMA dds; CREATE SCHEMA dq;')
        for source in ('sql/control/001_control_tables.sql','sql/control/002_control_indexes.sql',
                       'sql/control/003_control_functions.sql','sql/migrations/011_durable_ingestion_ownership.sql'):
            sql = '\n'.join(line for line in (ROOT/source).read_text(encoding='utf-8').splitlines()
                            if not line.lstrip().startswith('\\'))
            self.query(sql)
        self.query('''CREATE TABLE stage.yellow_taxi_raw(batch_id bigint);
            CREATE TABLE stage.yellow_taxi_canonical(batch_id bigint);
            CREATE TABLE stage.stage_file_batch(batch_id bigint,file_version_id bigint);
            CREATE TABLE dds.int_taxi_trip_classified(batch_id bigint);
            CREATE TABLE dds.fact_taxi_trip(file_version_id bigint);
            CREATE TABLE dq.technical_quarantine(batch_id bigint);
            CREATE TABLE dq.business_quarantine(batch_id bigint);
            CREATE TABLE dq.duplicate_quarantine(batch_id bigint);''')

    def start(self, run=None, month='2024-05', parent=None, run_type='BACKFILL'):
        return self.query('SELECT * FROM control.start_owned_batch(%s,%s,%s,%s)',
                          (run, month, run_type, parent), True)[0]

    def file(self, batch, sha='a', state='STAGED', fingerprint='b'*64, size=100):
        version = self.query('''INSERT INTO control.source_file_version
            (source_file,source_year_month,source_file_sha256,schema_fingerprint,schema_version,content_length)
            VALUES ('yellow_tripdata_2024-05.parquet','2024-05',%s,%s,'v1',%s)
            ON CONFLICT(source_file,source_file_sha256) DO UPDATE SET verified_at=now()
            RETURNING file_version_id''', (sha if len(sha)==64 else sha*64,fingerprint,size), True)[0]['file_version_id']
        self.query('''INSERT INTO control.etl_file(batch_id,source_file,source_year_month,source_file_sha256,
            schema_fingerprint,schema_version,content_length,file_version_id,file_status)
            VALUES (%s,'yellow_tripdata_2024-05.parquet','2024-05',%s,%s,'v1',%s,%s,%s)''',
            (batch,sha if len(sha)==64 else sha*64,fingerprint,size,version,state))
        return version

    def successful(self, sha='a', **metadata):
        b = self.start()
        version = self.file(b['batch_id'],sha,**metadata)
        self.query("UPDATE control.etl_batch SET status='SUCCESS',ended_at=now() WHERE batch_id=%s;"
                   "UPDATE control.etl_backfill_file SET status='SUCCESS',cleanup_status='SUCCESS' WHERE batch_id=%s;",
                   (b['batch_id'],b['batch_id']))
        columns = ['source_rows','canonical_rows','technical_rows','fact_rows','business_rows','duplicate_rows',
                   'source_amount_eligible_rows','canonical_amount_eligible_rows','technical_amount_eligible_rows',
                   'fact_amount_eligible_rows','business_amount_eligible_rows','duplicate_amount_eligible_rows',
                   'source_amount','canonical_amount','technical_amount','fact_amount','business_amount',
                   'duplicate_amount','source_row_delta','trusted_row_delta','source_amount_delta','trusted_amount_delta']
        self.query('INSERT INTO control.file_reconciliation_history(file_version_id,successful_batch_id,'+
                   ','.join(columns)+') VALUES (%s,%s,'+','.join(['0']*len(columns))+')', (version,b['batch_id']))
        return b, version

    def test_atomic_rollback_conflicts_and_committed_interruption_ownership(self):
        with self.connect() as connection:
            cursor = connection.cursor()
            cursor.execute("SELECT * FROM control.start_owned_batch(NULL,'2024-05','BACKFILL')")
            connection.rollback()
        self.assertEqual(self.query('SELECT count(*) AS n FROM control.etl_batch',fetch=True)[0]['n'],0)
        b = self.start()  # Actual commit completes before the controlled interruption.
        try:
            raise KeyboardInterrupt('after durable creation')
        except KeyboardInterrupt:
            linked = self.query('SELECT batch_id FROM control.etl_backfill_file WHERE backfill_run_id=%s '
                                'AND source_year_month=%s',(b['backfill_run_id'],'2024-05'),True)[0]
        self.assertEqual(linked['batch_id'],b['batch_id'])
        import psycopg2
        with self.assertRaises(psycopg2.Error):
            self.start(b['backfill_run_id'])
        with self.assertRaises(psycopg2.Error):
            self.start(b['backfill_run_id'],'2024-06')
        self.assertEqual(self.query('SELECT count(*) AS n FROM control.etl_batch',fetch=True)[0]['n'],1)
        version = self.file(b['batch_id'])
        self.assertEqual(self.query('SELECT file_version_id FROM control.etl_backfill_file',fetch=True)[0]['file_version_id'],version)

    def test_native_noop_closed_watermark_fact_unchanged_actual_blocks(self):
        from utils import database
        from transformers.filter_incremental import filter_incremental
        prior, version = self.successful()
        self.query('INSERT INTO dds.fact_taxi_trip VALUES (%s)',(version,))
        b = self.start()
        self.file(b['batch_id'],state='SKIPPED_ALREADY_PROCESSED')
        self.query("UPDATE control.etl_batch SET discovery_status='SUCCESS',catalog_expected_count=1,"
                   "catalog_checked_count=1,files_discovered=1,files_validated=1 WHERE batch_id=%s;"
                   "UPDATE control.etl_step_run SET status='SUCCESS',started_at=now(),ended_at=now() "
                   "WHERE batch_id=%s AND step_name IN ('DISCOVERY','FILE_VALIDATION')",(b['batch_id'],b['batch_id']))
        before = self.query('SELECT * FROM control.etl_watermark',fetch=True)
        gate = lambda sql,params=None: self.query(sql,params)
        block = importlib.import_module('transformers.filter_incremental')
        with patch.object(block,'execute',side_effect=gate), patch.object(database,'execute',side_effect=gate):
            context = filter_incremental({'batch_id':b['batch_id'],'files':[{
                'action':'SKIP_ALREADY_PROCESSED','file_name':'yellow_tripdata_2024-05.parquet','file_version_id':version}]})
            for _ in range(2):
                for package,name in [('transformers','load_source_files'),('transformers','canonicalize_schema'),
                        ('transformers','standardize_and_validate'),('data_exporters','write_technical_quarantine'),
                        ('data_exporters','load_stage'),('transformers','verify_stage'),('data_exporters','run_dbt_and_cleanup')]:
                    context=getattr(importlib.import_module(package+'.'+name),name)(context)
        self.assertEqual(context['status'],'SKIPPED')
        self.assertEqual(self.query('SELECT * FROM control.etl_watermark',fetch=True),before)
        self.assertEqual(self.query('SELECT count(*) AS n FROM dds.fact_taxi_trip',fetch=True)[0]['n'],1)
        self.assertEqual(self.query('SELECT status,error_code FROM control.etl_batch WHERE batch_id=%s',
                                   (b['batch_id'],),True)[0],{'status':'CANCELLED','error_code':'ALREADY_PROCESSED'})

    def test_latest_scoped_history_and_revision(self):
        from tests.test_incremental_discovery import load_trigger,row
        a,_=self.successful('a')
        b,_=self.successful('c')
        self.query("INSERT INTO control.etl_batch(pipeline_name,source_name,run_type,lset,cet,status,started_at,ended_at) "
                   "VALUES ('other','yellow_taxi_tripdata','TEST',now(),now(),'SUCCESS',now(),now()) RETURNING batch_id",fetch=True)
        other=self.query('SELECT max(batch_id) AS id FROM control.etl_batch',fetch=True)[0]['id']
        self.file(other,'a')
        failed=self.start()
        self.file(failed['batch_id'],'a')
        self.query("UPDATE control.etl_batch SET status='FAILED',ended_at=now() WHERE batch_id=%s",(failed['batch_id'],))
        m=load_trigger()
        with patch.object(m.runner,'execute',side_effect=self.query):
            history=m.history()
        self.assertEqual(history[0]['batch_id'],b['batch_id'])
        self.assertTrue(m.plan([row('2024-05')],history)['attention'])
        with patch.object(m.runner,'execute',side_effect=self.query):
            self.assertEqual([item['batch_id'] for item in m.blockers()],[failed['batch_id']])

    def test_parent_conflicts_and_immutable_metadata_fail_atomically(self):
        import psycopg2
        b=self.start()
        version=self.file(b['batch_id'])
        self.query("UPDATE control.etl_batch SET status='FAILED',ended_at=now() WHERE batch_id=%s",(b['batch_id'],))
        self.query("UPDATE control.etl_backfill_file SET status='SUCCESS',cleanup_status='SUCCESS' WHERE batch_id=%s",(b['batch_id'],))
        with self.assertRaises(psycopg2.Error):
            self.start(b['backfill_run_id'],'2024-05',b['batch_id'],'RETRY')
        self.query("UPDATE control.etl_backfill_file SET status='PENDING',cleanup_status='PENDING' WHERE batch_id=%s",(b['batch_id'],))
        self.query("UPDATE control.etl_backfill_run SET pipeline_name='wrong' WHERE backfill_run_id=%s",(b['backfill_run_id'],))
        with self.assertRaises(psycopg2.Error):
            self.start(b['backfill_run_id'],'2024-05',b['batch_id'],'RETRY')
        fresh=self.start()
        attempt=self.query("SELECT control.discover_file(%s,'yellow_tripdata_2024-05.parquet','2024-05',NULL,NULL) AS id",
                           (fresh['batch_id'],),True)[0]['id']
        with self.assertRaises(psycopg2.Error):
            self.query('SELECT control.validate_file(%s,101,%s,%s,%s)',(attempt,'a'*64,'b'*64,'v1'))
        self.assertEqual(self.query('SELECT content_length FROM control.source_file_version WHERE file_version_id=%s',
                                   (version,),True)[0]['content_length'],100)

    def test_latest_validation_rejects_historical_match(self):
        self.successful('a')
        self.successful('c')
        fresh=self.start()
        attempt=self.query("SELECT control.discover_file(%s,'yellow_tripdata_2024-05.parquet','2024-05',NULL,NULL) AS id",
                           (fresh['batch_id'],),True)[0]['id']
        action=self.query('SELECT control.validate_file(%s,100,%s,%s,%s) AS action',
                          (attempt,'a'*64,'b'*64,'v1'),True)[0]['action']
        self.assertEqual(action,'STOP_SOURCE_VERSION_CHANGED')

    def test_existing_file_lifecycle_approval_retry_fixture(self):
        sql='\n'.join(line for line in (ROOT/'tests/control/test_file_lifecycle.sql').read_text().splitlines()
                      if not line.lstrip().startswith('\\'))
        # Legacy fixture predates the DDS/reporting split; retain all six DDS gates.
        sql=sql.replace(", 'DBT_BUILD_OLAP'", '')
        self.query(sql)

    def test_recovery_rejects_B_before_reset_then_prepares_verified_A(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        import run_24_month_backfill as runner
        from utils.parquet_utils import REQUIRED_COLUMNS,calculate_file_sha256,inspect_parquet
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            a,b=root/'A.parquet',root/'B.parquet'
            pq.write_table(pa.table({key:[1] for key in REQUIRED_COLUMNS}),a)
            pq.write_table(pa.table({key:[2] for key in REQUIRED_COLUMNS}),b)
            owned=self.start()
            sha=calculate_file_sha256(a)
            version=self.file(owned['batch_id'],sha=sha,fingerprint=inspect_parquet(a)['schema_fingerprint'],size=a.stat().st_size)
            self.query("UPDATE control.etl_batch SET status='DBT_RUNNING' WHERE batch_id=%s",(owned['batch_id'],))
            catalog=root/'catalog.csv'
            catalog.write_text('file_name,local_path\nyellow_tripdata_2024-05.parquet,B.parquet\n')
            with patch.object(runner,'execute',side_effect=self.query),patch.object(runner,'connection',side_effect=self.connect), \
                 patch.object(runner,'CATALOG',catalog),patch.object(runner,'DATA_ROOT',root):
                with self.assertRaisesRegex(RuntimeError,'Original recovery bytes unavailable'):
                    runner.recover_lost_staging(owned['batch_id'],False)
                self.assertEqual(self.query('SELECT status FROM control.etl_batch WHERE batch_id=%s',
                                           (owned['batch_id'],),True)[0]['status'],'DBT_RUNNING')
                identity=runner.recovery_identity(owned['batch_id'],a)
                # Partial committed A is preserved; different B cannot silently coexist.
                self.query('INSERT INTO dds.fact_taxi_trip VALUES (%s)',(version,))
                other=self.query('''INSERT INTO control.source_file_version
                    (source_file,source_year_month,source_file_sha256,schema_fingerprint,schema_version,content_length)
                    SELECT source_file,source_year_month,%s,schema_fingerprint,schema_version,content_length
                    FROM control.source_file_version WHERE file_version_id=%s RETURNING file_version_id''',
                    (calculate_file_sha256(b),version),True)[0]['file_version_id']
                self.query('INSERT INTO dds.fact_taxi_trip VALUES (%s)',(other,))
                with self.assertRaisesRegex(RuntimeError,'different Fact version'):
                    runner.prepare_lost_staging_retry(owned['batch_id'],identity)
                self.assertEqual(self.query('SELECT status FROM control.etl_batch WHERE batch_id=%s',
                    (owned['batch_id'],),True)[0]['status'],'DBT_RUNNING')
                self.query('DELETE FROM dds.fact_taxi_trip WHERE file_version_id=%s',(other,))
                run,month=runner.prepare_lost_staging_retry(owned['batch_id'],identity)
                retry=self.start(run,month,owned['batch_id'],'RETRY')
                self.assertEqual(retry['backfill_run_id'],owned['backfill_run_id'])
                self.assertEqual(identity['sha256'],sha)
                self.assertEqual(identity['file_version_id'],version)
                self.assertEqual(self.query('SELECT count(*) AS n FROM dds.fact_taxi_trip WHERE file_version_id=%s',
                    (version,),True)[0]['n'],1)
                # Execute actual discovery/verification for the newly owned retry of A.
                snapshot=root/'original.csv'
                with snapshot.open('w',newline='') as stream:
                    writer=csv.DictWriter(stream,fieldnames=list(identity))
                    writer.writeheader()
                    writer.writerow(identity)
                registry=root/'schemas.csv'
                registry.write_text('schema_fingerprint,schema_version\n'+identity['schema_fingerprint']+',v1\n')
                discovery=importlib.import_module('transformers.discover_source_files')
                validation=importlib.import_module('transformers.verify_checksum')
                one=lambda sql,params=None: self.query(sql,params,True)[0]
                gate=lambda sql,params=None: self.query(sql,params)
                with patch.object(discovery,'fetch_one',side_effect=one),patch.object(discovery,'execute',side_effect=gate), \
                     patch.object(validation,'fetch_one',side_effect=one),patch.object(validation,'execute',side_effect=gate):
                    context=discovery.discover_source_files({'batch_id':retry['batch_id']},catalog_path=snapshot,
                        source_year_month_from=month,source_year_month_to=month)
                    context=validation.verify_checksum(context,schema_registry_path=registry,
                        data_root=root,recovery_identity=identity)
                self.assertEqual(context['files'][0]['file_version_id'],version)
                self.assertEqual(context['files'][0]['source_file_sha256'],sha)
                self.assertEqual(self.query('SELECT file_version_id FROM control.etl_backfill_file '
                    'WHERE batch_id=%s',(retry['batch_id'],),True)[0]['file_version_id'],version)

    def test_actual_native_verification_closes_matching_repeat(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        from utils.parquet_utils import REQUIRED_COLUMNS,calculate_file_sha256,inspect_parquet
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source=root/'A.parquet'
            pq.write_table(pa.table({key:[1] for key in REQUIRED_COLUMNS}),source)
            sha=calculate_file_sha256(source)
            fingerprint=inspect_parquet(source)['schema_fingerprint']
            prior,version=self.successful(sha,fingerprint=fingerprint,size=source.stat().st_size)
            self.query('INSERT INTO dds.fact_taxi_trip VALUES (%s)',(version,))
            snapshot=root/'catalog.csv'
            record=dict(file_name='yellow_tripdata_2024-05.parquet',source_year_month='2024-05',
                sha256=sha,schema_fingerprint=fingerprint,schema_version='v1',content_length=source.stat().st_size,
                last_modified='2024-06-01T00:00:00+00:00',local_path='A.parquet',validation_status='VALIDATED',source_url='fixture')
            with snapshot.open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=list(record));writer.writeheader();writer.writerow(record)
            registry=root/'schemas.csv'
            registry.write_text('schema_fingerprint,schema_version\n'+fingerprint+',v1\n')
            modules=[importlib.import_module(name) for name in ('data_loaders.get_extraction_window',
                'transformers.discover_source_files','transformers.verify_checksum','transformers.filter_incremental')]
            before=self.query('SELECT * FROM control.etl_watermark',fetch=True)
            def one(sql,params=None):
                rows=self.query(sql,params,True)
                return rows[0] if rows else None
            gate=lambda sql,params=None: self.query(sql,params)
            with ExitStack() as stack:
                for module in modules:
                    for name,handler in [('fetch_one',one),('execute',gate)]:
                        if hasattr(module,name): stack.enter_context(patch.object(module,name,side_effect=handler))
                context=modules[0].get_extraction_window(source_year_month_from='2024-05',source_year_month_to='2024-05')
                context=modules[1].discover_source_files(context,catalog_path=snapshot,
                    source_year_month_from='2024-05',source_year_month_to='2024-05')
                context=modules[2].verify_checksum(context,schema_registry_path=registry,data_root=root)
                context=modules[3].filter_incremental(context)
            self.assertEqual(context['status'],'SKIPPED')
            self.assertEqual(self.query('SELECT * FROM control.etl_watermark',fetch=True),before)
            self.assertEqual(self.query('SELECT count(*) AS n FROM dds.fact_taxi_trip',fetch=True)[0]['n'],1)


if __name__=='__main__':
    unittest.main()

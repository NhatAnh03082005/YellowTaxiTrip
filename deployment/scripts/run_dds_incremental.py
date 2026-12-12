"""Plan validated catalog identities, then dispatch through the DDS controller."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
from email.utils import parsedate_to_datetime
import io
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace
import tempfile

import run_24_month_backfill as runner

PIPELINE = 'pl_taxi_master'
SOURCE = 'yellow_taxi_tripdata'
ATTENTION = 2
FIELDS = ('source_year_month', 'file_name', 'source_url', 'content_length',
          'last_modified', 'sha256', 'schema_fingerprint', 'schema_version',
          'local_path', 'validation_status')


def month(value):
    if not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', value):
        raise ValueError('Expected source month YYYY-MM: ' + value)
    return value


def read_catalog(content, start, end):
    """Reject ambiguity before creating any batch; controller scopes by month."""
    month(start)
    month(end)
    if start > end:
        raise ValueError('Source month range is reversed')
    reader = csv.DictReader(io.StringIO(content))
    if (not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames)
            or not set(FIELDS).issubset(reader.fieldnames)):
        raise ValueError('Missing or duplicate catalog columns')
    selected, names, months = [], set(), set()
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError('Malformed catalog row')
        current = month(row['source_year_month'])
        if not start <= current <= end:
            continue
        # Even unvalidated duplicates make a monthly controller scope ambiguous.
        if current in months or row['file_name'] in names:
            raise ValueError('Duplicate catalog month or filename: ' + current)
        months.add(current)
        names.add(row['file_name'])
        if row['validation_status'] != 'VALIDATED':
            continue
        if any(not row[key].strip() for key in FIELDS):
            raise ValueError('Missing required catalog value: ' + current)
        if row['file_name'] != 'yellow_tripdata_{}.parquet'.format(current):
            raise ValueError('Filename/month mismatch: ' + current)
        for key in ('sha256', 'schema_fingerprint'):
            if not re.fullmatch('[0-9a-f]{64}', row[key]):
                raise ValueError('Invalid ' + key)
        if not row['content_length'].isdecimal() or int(row['content_length']) <= 0:
            raise ValueError('Invalid content_length')
        try:
            stamp = parsedate_to_datetime(row['last_modified'])
        except (ValueError, TypeError):
            stamp = datetime.fromisoformat(row['last_modified'])
        if stamp.tzinfo is None:
            raise ValueError('last_modified requires timezone')
        selected.append(row)
    return sorted(selected, key=lambda row: (row['source_year_month'], row['file_name']))


def history():
    return runner.execute("""
        SELECT DISTINCT ON (f.source_file) f.source_file, f.source_year_month,
               f.source_file_sha256, f.file_version_id, f.content_length,
               f.schema_fingerprint, f.schema_version, b.batch_id
        FROM control.etl_file f JOIN control.etl_batch b USING (batch_id)
        WHERE b.pipeline_name = %(pipeline)s AND b.source_name = %(source)s
          AND b.status = 'SUCCESS' AND f.file_status = 'STAGED'
        ORDER BY f.source_file, b.ended_at DESC NULLS LAST,
                 b.batch_id DESC, f.etl_file_id DESC
    """, {'pipeline': PIPELINE, 'source': SOURCE}, fetch=True)


def blockers():
    # Unresolved failures without file evidence also block: never guess staging ownership.
    return runner.execute("""
        SELECT b.batch_id, b.status FROM control.etl_batch b
        WHERE b.pipeline_name = %(pipeline)s AND b.source_name = %(source)s
          AND b.status NOT IN ('SUCCESS', 'CANCELLED')
          AND NOT (b.status = 'FAILED' AND EXISTS (
              SELECT 1 FROM control.etl_file f WHERE f.batch_id = b.batch_id
          ) AND NOT EXISTS (
              SELECT 1 FROM control.etl_file f WHERE f.batch_id = b.batch_id
              AND NOT EXISTS (
                  SELECT 1 FROM control.etl_file newer
                  JOIN control.etl_batch nb ON nb.batch_id = newer.batch_id
                  WHERE newer.source_file = f.source_file AND nb.batch_id > b.batch_id
                    AND nb.pipeline_name = b.pipeline_name AND nb.source_name = b.source_name
                    AND nb.status = 'SUCCESS' AND newer.file_status = 'STAGED'
              )
          )) ORDER BY b.batch_id
    """, {'pipeline': PIPELINE, 'source': SOURCE}, fetch=True)


def plan(rows, successful):
    latest = {item['source_file']: item for item in successful}
    result = {'pending': [], 'skipped': [], 'attention': []}
    for row in rows:
        prior = latest.get(row['file_name'])
        if prior is None:
            result['pending'].append(row)
        elif prior['source_file_sha256'] != row['sha256']:
            result['attention'].append({'file': row['file_name'], 'batch_id': prior['batch_id'],
                'previous_sha256': prior['source_file_sha256'], 'catalog_sha256': row['sha256'],
                'action': 'Awaiting replacement approval; use existing reviewed source-version approval and bound replacement workflow'})
        elif (not prior['file_version_id'] or any(str(prior[key]) != row[catalog_key]
                for key, catalog_key in (('source_year_month', 'source_year_month'),
                    ('content_length', 'content_length'), ('schema_fingerprint', 'schema_fingerprint'),
                    ('schema_version', 'schema_version')))):
            result['attention'].append({'file': row['file_name'], 'batch_id': prior['batch_id'],
                                        'action': 'Immutable identity metadata mismatch; investigate catalog/control evidence'})
        else:
            result['skipped'].append(row['file_name'])
    return result


def trigger(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-month', default=os.environ.get('DDS_FROM_MONTH', '2024-01'))
    parser.add_argument('--to-month', default=os.environ.get('DDS_TO_MONTH', '2025-12'))
    parser.add_argument('--plan', action='store_true', help='Read-only DB/catalog plan; exit 2 if attention required')
    parser.add_argument('--v2-approval-file', help='Existing controller approval gate for 24 eligible files')
    args = parser.parse_args(argv)
    runner.load_dotenv()
    catalog = Path(os.environ.get('DDS_CATALOG_PATH', runner.CATALOG)).resolve()
    content = catalog.read_text(encoding='utf-8-sig')
    rows = read_catalog(content, args.from_month, args.to_month)
    with runner.runner_lock():
        result = plan(rows, history())
        for batch in blockers():
            result['attention'].append({**batch, 'action':
                'Inspect staging and controller logs; use --resume-batch only with intact staging, or documented --recover-lost-staging-parent for verified lost staging; do not start a new overlapping batch'})
        for gate in (runner.require_no_pending_cleanup, runner.require_no_pending_replacement):
            try:
                gate()
            except RuntimeError as error:
                result['attention'].append({'action': str(error)})
        print(json.dumps(result, default=str), flush=True)
        if result['attention']:
            return ATTENTION
        if args.plan or not result['pending']:
            return 0
        forecast = os.environ.get('DDS_EXPECTED_PEAK_BYTES', '')
        if not forecast.isdecimal() or int(forecast) <= 0:
            raise RuntimeError('DDS_EXPECTED_PEAK_BYTES must be a positive disk forecast')
        if os.environ.get('ALLOW_STAGING_CLEANUP') != '1':
            raise RuntimeError('ALLOW_STAGING_CLEANUP=1 required for sequential ingestion')
        runner.check_disk_safety(int(forecast))
        if len(result['pending']) == 24:
            runner.validate_v2_approval(args.v2_approval_file)
        # Immutable private snapshot prevents catalog edits between planning and discovery.
        # Local Parquet bytes/schema are still verified by the existing controller.
        previous = runner.CATALOG
        with tempfile.TemporaryDirectory(prefix='dds_catalog_') as directory:
            snapshot = Path(directory) / 'catalog.csv'
            with snapshot.open('w', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(result['pending'])
            try:
                runner.CATALOG = snapshot
                options = SimpleNamespace(continue_run=None, replay_file_version=None,
                    replay_requested_by=None, replay_reason=None, run_type='INCREMENTAL',
                    no_cleanup=False)
                runner.run_files(options, [row['source_year_month'] for row in result['pending']])
            finally:
                runner.CATALOG = previous
    return 0


if __name__ == '__main__':
    raise SystemExit(trigger())

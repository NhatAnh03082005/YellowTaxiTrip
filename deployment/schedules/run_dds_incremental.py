"""Run the taxi DDS catalog job from Windows Task Scheduler without a console."""

import argparse
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[2]


def run_job(expected_peak_bytes, log):
    quiet = {'stdin': subprocess.DEVNULL, 'stdout': log, 'stderr': subprocess.STDOUT,
             'cwd': ROOT, 'creationflags': subprocess.CREATE_NO_WINDOW}
    start_postgres = ['docker', 'compose', 'start', 'postgres']
    print('Starting the existing taxi PostgreSQL service.', file=log, flush=True)
    if subprocess.run(start_postgres, timeout=120, **quiet).returncode != 0:
        print('Starting Docker Desktop for the scheduled job.', file=log, flush=True)
        subprocess.run(['docker', 'desktop', 'start'], check=True, timeout=180, **quiet)
        subprocess.run(start_postgres, check=True, timeout=120, **quiet)
    ready = ['docker', 'compose', 'exec', '-T', 'postgres', 'pg_isready', '-q', '-U', 'nyc_taxi', '-d', 'nyc_taxi']
    deadline = time.monotonic() + 120
    while subprocess.run(ready, timeout=15, **quiet).returncode != 0:
        if time.monotonic() >= deadline:
            raise RuntimeError('Taxi PostgreSQL did not become ready.')
        time.sleep(3)

    environment = {**os.environ, 'POSTGRES_HOST': '127.0.0.1', 'POSTGRES_DB': 'nyc_taxi',
                   'ALLOW_STAGING_CLEANUP': '1', 'DDS_EXPECTED_PEAK_BYTES': str(expected_peak_bytes),
                   'MAGE_PREPARE_MODE': 'streaming', 'MAGE_STAGE_STORAGE': 'slim', 'MAGE_STAGE_LOAD_MODE': 'direct'}
    python = Path(sys.executable).with_name('python.exe')
    controller = ROOT / 'deployment' / 'scripts' / 'run_dds_incremental.py'
    # Validated entries for later months can be added without replacing the task.
    return subprocess.run([str(python), str(controller), '--from-month', '2024-01', '--to-month', '2099-12'],
                          env=environment, **quiet).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-peak-bytes', type=int, required=True)
    args = parser.parse_args()
    if args.expected_peak_bytes <= 0:
        parser.error('--expected-peak-bytes must be positive')

    directory = ROOT / 'logs' / 'scheduled_incremental'
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    with (directory / f'{stamp}.log').open('w', encoding='utf-8') as log:
        try:
            status = run_job(args.expected_peak_bytes, log)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            print(error, file=log, flush=True)
            status = 1
        print(f'Incremental controller exit code {status}', file=log, flush=True)
        return status


if __name__ == '__main__':
    sys.exit(main())

"""GB-14 / QA 2 i 5. Wyłącznie izolowana baza testowa po acceptance."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from etl.extract.delivery import sha256
from etl.staging import importer
from etl.tests.acceptance import check, scalar


def dataset(root, day):
    path = root / day
    (path / 'shop').mkdir(parents=True)
    files = []
    for name, body in [('offers', 'offer_code,sku_code\nRESTART-O,RESTART-S\n'),
                       ('payments', 'payment_id,order_number,confirmed_at,amount_gross_pln\n')]:
        rel = f'shop/{name}.csv'
        data = body.encode()
        (path / rel).write_bytes(data)
        files.append(dict(path=rel, rows=body.count('\n')-1, sha256=sha256(data)))
    (path / 'manifest.json').write_text(json.dumps(dict(synthetic=True, data_day=day,
        seed=1, generator='GB-10', generator_version='GB14-restart-1', files=files)), encoding='utf-8')
    return path


def crash(directory):
    original = importer._copy

    def stop_after_copy(*args):
        original(*args)
        os._exit(73)  # Rzeczywista utrata procesu i sesji bez finally i rollback w Pythonie.

    with importer.connect() as conn, patch.object(importer, '_copy', stop_after_copy):
        if not scalar(conn, 'SELECT current_database()').startswith('gadgetbox_gb14_'):
            raise RuntimeError("Niedozwolona baza")
        importer.import_delivery(conn, directory)


def test(root):
    first = dataset(root, '2026-10-16')
    second = dataset(root, '2026-10-17')
    with importer.connect() as conn:
        check(scalar(conn, 'SELECT current_database()').startswith('gadgetbox_gb14_'),
              'Izolowana baza GB-14')
        conn.execute("SET lock_timeout='10s'")
        child = subprocess.run([sys.executable, '-m', 'etl.tests.restart', '--child', str(first)],
                               timeout=40)
        check(child.returncode == 73, 'Przerwano proces po COPY w transakcji')
        orphan, = conn.execute("""SELECT run_id FROM staging.load_run
                                   WHERE importer='GB-14' AND status='running'""").fetchall()
        lookup = "SELECT count(*) FROM staging.shop_offers WHERE offer_code='RESTART-O'"
        check(scalar(conn, lookup) == 0, 'Po przerwaniu brak danych częściowych')
        other = conn.execute("""INSERT INTO staging.load_run (source_system, importer)
            VALUES ('shop', 'QA-OTHER') RETURNING run_id""").fetchone()
        a = importer.import_delivery(conn, first)
        check(scalar(conn, "SELECT status FROM staging.load_run WHERE run_id=%s", other) == 'running',
              'Obcy przebieg pozostał bez zmian')
        conn.execute("""UPDATE staging.load_run SET status='failed',finished_at=clock_timestamp()
                        WHERE run_id=%s""", other)
        check(a['status']=='succeeded' and a['recovered_run_ids']==[orphan[0]]
              and scalar(conn, "SELECT status FROM staging.load_run WHERE run_id=%s", orphan)=='failed',
              'Start zamknął tylko osierocony przebieg GB-14')
        b = importer.import_delivery(conn, second)
        check(b['status']=='succeeded' and b['completeness_requires_review'],
              'Nowa data z powtórzonymi plikami wymaga potwierdzenia kompletności')
        replay = importer.import_delivery(conn, second)
        check(replay['status']=='skipped_manifest' and replay['completeness_requires_review']
              and b['original_skips']==replay['original_skips'] and len(b['original_skips'])==2,
              'Replay zachował flagę i oba pominięcia')
        check(scalar(conn, lookup)==1, 'Jeden zapis oferty mimo powtórzeń')
    # Nowa sesja, bez dostępu do raportu z procesu źródłowego.
    with importer.connect() as conn:
        rows = conn.execute("""SELECT o.file_name,o.manifest_rows,c.files_skipped,c.rows_skipped,
            c.rows_read,c.rows_accepted,c.rows_rejected
            FROM staging.load_file_occurrence o JOIN staging.delivery d USING(delivery_id)
            JOIN staging.load_count c ON c.run_id=o.run_id AND c.table_name=o.table_name
            JOIN staging.load_file f ON f.load_file_id=o.load_file_id
            WHERE d.generator_version='GB14-restart-1' AND d.data_date='2026-10-17'
              AND f.data_date='2026-10-16' AND o.skipped AND c.step='import'
            ORDER BY 1""").fetchall()
        check(rows==[('shop/offers.csv',1,1,1,0,0,0),('shop/payments.csv',0,1,0,0,0,0)],
              'SQL bez JSON: trwałe wystąpienia pełnego i pustego pliku')
        check(scalar(conn, """SELECT count(*) FROM staging.load_file_occurrence o
              JOIN staging.delivery d USING(delivery_id) WHERE d.generator_version='GB14-restart-1'""")==4,
              'Dwa dni po dwa pliki, replay niczego nie dopisał')


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--child':
        crash(Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory() as temp:
            test(Path(temp))

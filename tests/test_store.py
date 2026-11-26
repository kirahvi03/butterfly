from pathlib import Path
import sqlite3
import tempfile
import unittest

from butterfly.store import Store

HEADER = 'observed_at,facility_id,metric,value,unit,source,split\n'


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name) / 'test.sqlite3')

    def tearDown(self):
        self.temp.cleanup()

    def test_versioned_runs_keep_old_result_and_snapshot(self):
        first = self.store.run({"name": "测试方案", "config": {"population": 50, "repetitions": 3}})
        second = self.store.run({"name": "测试方案", "scenario_id": first['scenario_id'],
                                 "config": {"population": 50, "repetitions": 3, "shift_minutes": 30}})
        self.assertEqual((first['version'], second['version']), (1, 2))
        restored = self.store.get_run(first['id'])
        self.assertEqual(restored['config']['shift_minutes'], 20)
        self.assertEqual(first['summary'], restored['summary'])
        self.assertEqual(8, len(restored['model_snapshot']['evidence']))
        self.assertEqual(first['id'], self.store.history()[1]['id'])
        with self.store.connection() as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute('UPDATE scenario_version SET version_number=99')

    def test_csv_atomic_reject_and_day_split(self):
        good = '2026-11-20T12:00:00+08:00,C1,wait_minutes,4,min,field-observer,calibration\n'
        self.store.import_observations(HEADER + good)
        bad = '2026-11-21T12:00:00+08:00,C2,wait_minutes,-1,min,field-observer,validation\n'
        with self.assertRaises(ValueError):
            self.store.import_observations(HEADER + '2026-11-22T12:00:00+08:00,C1,wait_minutes,2,min,test,calibration\n' + bad)
        with self.assertRaises(ValueError):
            self.store.import_observations(HEADER + good.replace('12:00:00', '12:05:00').replace('calibration', 'validation'))
        with self.assertRaises(ValueError):
            self.store.import_observations(HEADER + good)
        with self.store.connection() as db:
            self.assertEqual(1, db.execute('SELECT count(*) FROM observation').fetchone()[0])
            self.assertEqual(1, db.execute('SELECT count(*) FROM observation_batch').fetchone()[0])

    def test_reject_nonfinite_unit_mismatch_and_missing_source(self):
        for value, unit, source in [('nan','min','field'),('inf','min','field'),('2','persons','field'),('2','min','')]:
            with self.assertRaises(ValueError):
                self.store.import_observations(HEADER + f'2026-11-20T12:00:00+08:00,C1,wait_minutes,{value},{unit},{source},calibration\n')
        self.assertEqual({}, self.store.catalogue()['observations'])

    def test_objection_is_pending_and_does_not_change_engine(self):
        before = self.store.catalogue()['relations']
        self.store.add_objection({'relation_id':'R3','perspective':'student','content':'无法看到食堂实时排队人数'})
        after = self.store.catalogue()
        self.assertEqual(before, after['relations'])
        self.assertEqual('pending', after['objections'][0]['status'])


if __name__ == '__main__':
    unittest.main()

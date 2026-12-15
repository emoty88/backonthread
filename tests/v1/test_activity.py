"""Synthetic work histories for the local inactivity review."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from collab.v1.activity import review
from collab.v1.api import run
from collab.v1.store import transaction


class Activity(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "work.db"
        self.start = datetime(2025,1,1,tzinfo=timezone.utc)
        self.clock = self.start
        for target in ('collab.v1.store.now', 'collab.v1.activity.now'):
            clock = patch(target, side_effect=lambda: self.clock.isoformat())
            clock.start()
            self.addCleanup(clock.stop)
        self.data = dict(goal='Write',done='Reviewed',next='Draft')
        self.call('init',root=str(self.root),data=self.data)

    def call(self, op, **opts):
        return run(self.db, 'a', op, 'DEMO', **opts)

    def edit(self, op, **opts):
        return self.call(op,expected=self.call('status')['guard'],**opts)

    def rows(self, days=0, config=None):
        with transaction(self.db) as db:
            result = review(db,'a','DEMO',as_of=self.start+timedelta(days=days),config=config)
        return {r['branch']: r for r in result['rows']}

    def test_boundaries_and_no_read_writes(self):
        before = self.db.read_bytes()
        for days, label in [(0,'recent'),(.999,'recent'),(1,'quiet'),(3,'idle'),(7,'stale'),
                            (14,'dormant'),(30,'long inactive')]:
            row = self.rows(days)['main']
            self.assertEqual(row['activity'],label)
            self.assertEqual(row['attention'],days>=7)
            self.assertNotIn('archiving',row['suggestion'])
        self.call('review')
        self.call('graph')
        self.call('status')
        self.assertEqual(self.db.read_bytes(),before)

    def test_enter_return_fork_and_no_preview_reset(self):
        self.call('switch',ref='main')
        self.clock += timedelta(days=16)
        self.edit('branch',name='independent')
        self.assertEqual(self.rows(16)['independent']['days'],0)
        self.assertEqual(self.rows(16)['main']['days'],16)
        self.edit('switch',create='child')
        self.edit('switch',create='leaf')
        self.clock += timedelta(days=5)
        self.edit('commit',message='Checked')
        rows=self.rows(22)
        self.assertEqual(rows['main']['days'],1)
        self.assertEqual(rows['child']['days'],1)
        self.assertEqual(rows['independent']['days'],6)
        self.assertFalse(self.rows(40)['main']['attention'])
        self.clock+=timedelta(days=20)
        self.edit('switch',ref='-')
        self.assertEqual(self.rows(41)['child']['days'],0)
        self.edit('switch',ref='-')
        self.assertEqual(self.rows(41)['main']['days'],0)
        self.assertEqual(self.rows(41)['leaf']['days'],20)
        self.assertIn('archiving',self.rows(47)['independent']['suggestion'])
        self.edit('archive',ref='independent')
        self.assertNotIn('independent',self.rows(47))

    def test_lifecycle_and_snooze(self):
        self.call('switch',ref='main')
        for state in ('paused','completed','abandoned'):
            self.edit('commit',message='Recorded',lifecycle=state)
            self.assertFalse(self.rows(32)['main']['attention'])
        self.edit('commit',message='Waiting',lifecycle='active',data={'blocker':'Needs signoff'})
        self.assertTrue(self.rows()['main']['attention'])
        self.edit('commit',message='Wait',snooze_until='2025-01-11T01:00:00+01:00')
        self.assertFalse(self.rows(9)['main']['attention'])
        self.assertTrue(self.rows(10)['main']['attention'])
        self.edit('commit',message='Ready',snooze_until='off',data={'blocker':None})
        self.assertFalse(self.rows()['main']['attention'])
        self.assertIn('owning chat',self.rows(15)['main']['suggestion'])
        saved = self.call('status')
        with self.assertRaises(ValueError):
            self.edit('commit',message='Invalid',snooze_until='later')
        self.assertEqual(saved,self.call('status'))

    def test_config_and_scope(self):
        folder=self.root/'other'
        folder.mkdir()
        run(self.db,'b','init','OTHER',root=str(folder),data=self.data)
        settings={'days':{'stale':8},'projects':{'DEMO':{'stale':4}}}
        (self.root/'review.json').write_text(json.dumps(settings))
        self.assertTrue(self.rows(5)['main']['attention'])
        self.assertEqual(len(self.call('review')['rows']),1)
        self.assertEqual(len(self.call('review',all=True)['rows']),2)
        self.assertNotIn('owner',self.call('review')['rows'][0])
        with self.assertRaises(ValueError):
            self.rows(3,{'days':{'quiet':5}})

    def test_claim_release_and_idempotent_replay(self):
        self.clock+=timedelta(days=10)
        self.call('switch',ref='main',operation='take')
        self.clock+=timedelta(days=3)
        self.call('switch',ref='main',operation='take')
        self.edit('release')
        self.assertEqual(self.rows(13)['main']['days'],3)
        self.assertEqual(self.rows(13)['main']['access'],'available')

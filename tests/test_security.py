"""Use synthetic data and an isolated account directory only."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]/'plugins/backonthread/skills/backonthread/scripts'


class Security(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home/'example'
        self.root.mkdir()
        self.storage = self.home/'registry'
        self.db = self.storage/'registry.db'
        self.state = self.root/'.backonthread/state.json'
        self.env = dict(PATH=os.environ['PATH'], HOME=str(self.home),
                        BACKONTHREAD_HOME=str(self.storage))
        self.call('--session', 'owner', 'init', 'Prepare', 'Done', 'Continue')

    def call(self, *args, fail=None, event=None, **env):
        result = subprocess.run([sys.executable, '-I', '-B', SCRIPTS/'backonthread.py',
                                 '--root', self.root, *args], input=json.dumps(event), cwd=self.root,
                                env={**self.env, **env}, capture_output=True, text=True, timeout=10)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(fail, result.stderr)
            self.assertNotIn('Traceback', result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_identity_conflicts(self):
        before = self.state.read_bytes()
        ids = dict(CODEX_THREAD_ID='owner', CLAUDE_CODE_SESSION_ID='visitor',
                   BACKONTHREAD_SESSION='other', CLAUDE_SESSION_ID='legacy')
        for args in [('boot',), ('checkpoint','Draft','Verify','-r','1'), ('storage','sqlite')]:
            self.call(*args, fail='Conflicting session IDs', **ids)
        self.assertEqual(self.call('--session-source','codex','boot',**ids)['access'],'mine')
        for source in ['claude','claude-legacy','hook']:
            self.assertEqual(self.call('--session-source',source,'boot',**ids)['access'],'unassigned')
        self.assertEqual(self.call('--session','owner','boot',**ids)['access'],'mine')
        self.call('--session-source','codex','boot',CLAUDE_SESSION_ID='visitor',fail='unavailable')
        self.assertEqual(self.call('boot',CLAUDE_SESSION_ID='owner',CLAUDE_CODE_SESSION_ID='owner')['access'],'mine')
        self.assertEqual(self.call('boot')['access'],'unassigned')
        self.call('storage','sqlite',fail='Provide a session')
        self.call('backup',str(self.home/'backup.db'),fail='Provide a session')
        self.assertEqual(before,self.state.read_bytes())
        self.assertFalse(self.storage.exists())
        event=dict(cwd=str(self.root), session_id='owner', hook_event_name='SessionStart')
        reply=self.call('hook','codex',event=event,**ids)
        self.assertIn('"access": "mine"',reply['hookSpecificOutput']['additionalContext'])

    def test_private_registry_and_backups(self):
        self.env['CODEX_THREAD_ID']='owner'
        self.call('storage','sqlite')
        for path, mode in [(self.storage,0o700),(self.db,0o600)]:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),mode)
            path.chmod(mode | 0o044)
            before=self.db.read_bytes()
            for args in [('resume',),('registry',),('lookup','example'),
                         ('checkpoint','Draft','Verify','-r','1'),('storage','json')]:
                self.call(*args,fail='Unsafe storage')
            self.assertEqual(before,self.db.read_bytes())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),mode | 0o044)
            path.chmod(mode)
        shared=self.home/'shared'
        shared.mkdir()
        shared.chmod(0o755)
        self.call('backup',str(shared/'copy.db'),fail='Unsafe storage')
        self.assertFalse((shared/'copy.db').exists())
        backup=self.home/'copy.db'
        self.call('backup',str(backup))
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode),0o600)
        self.call('backup',str(backup),fail='unused')
        self.assertEqual(self.call('lookup','example')['context']['access'],'mine')

    def test_wrong_owner_and_links(self):
        sys.path.insert(0,str(SCRIPTS))
        try:
            from runtime.store import require_private
        finally:
            sys.path.pop(0)
        with patch('os.geteuid',return_value=os.geteuid()+1):
            with self.assertRaisesRegex(ValueError,'Unsafe storage'):
                require_private(self.home,directory=True)
        self.env['CODEX_THREAD_ID']='owner'
        self.call('storage','sqlite')
        link=self.home/'linked'
        link.symlink_to(self.storage)
        self.call('backup',str(link/'copy.db'),fail='Unsafe storage')
        sidecar=self.storage/'registry.db-wal'
        sidecar.symlink_to(self.home/'absent')
        self.call('resume',fail='Unsafe storage')
        sidecar.unlink()
        os.link(self.db,self.home/'alias')
        self.call('resume',fail='Unsafe storage')


class Provenance(unittest.TestCase):
    def test_verified_installer(self):
        root = Path(__file__).resolve().parents[1]
        install = (root/'INSTALL.md').read_text()
        guide = (SCRIPTS.parent/'references/install.md').read_text()
        block = install.split('```sh\n', 1)[1].split('```')[0]
        self.assertIn(block,guide)
        origin = 'https://github.com/emoty88/backonthread.git'
        tag = 'v'+json.loads((SCRIPTS.parents[2]/'.codex-plugin/plugin.json').read_text())['version']
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve()
            env = dict(PATH=os.environ['PATH'], HOME=temp, GIT_CONFIG_NOSYSTEM='1')
            def git(*args):
                return subprocess.check_output(['git',*args], cwd=home, env=env,
                                               text=True, stderr=subprocess.PIPE).strip()
            git('init','-q')
            (home/'sample').write_text('fixture')
            git('add','sample')
            git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','sample')
            sha = git('rev-parse','HEAD')
            git('tag',tag)
            # Only the transport is replaced. Exercise both verification steps against real Git.
            url = home.as_uri()
            block = block.replace(origin, '"'+url+'"')
            self.assertNotIn('github.com',block)
            def check(pin, name, ok, prepare=True):
                target = home/name
                call = 'prepare_backonthread && verify_backonthread'
                script = block if prepare else block.replace(call,'verify_backonthread')
                result = subprocess.run(['sh','-c',script.strip()+' && echo verified'],cwd=home,
                    env=dict(env,BACKONTHREAD_COMMIT=pin,BACKONTHREAD_DIR=str(target)),
                    capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode==0,ok,result.stderr)
                self.assertEqual('verified' in result.stdout,ok)
            check('', 'empty', False)
            check(sha[:8], 'short', False)
            check('0'*40, 'wrong', False)
            self.assertFalse((home/'wrong/sample').exists())
            check(sha, 'good path', True)
            check('0'*40, 'good path', False, False)
            check(sha, 'good path', False)
            (home/'good path/sample').write_text('changed')
            check(sha, 'good path', False, False)
            check(sha, 'clean', True)
            git('-C','clean','remote','set-url','origin','file:///other')
            check(sha,'clean',False,False)

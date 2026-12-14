"""Exercise a disposable user account and synthetic projects only."""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT/'plugins/backonthread/skills/backonthread/scripts'


class Runtime(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base/'home'
        self.home.mkdir()
        self.root = self.base/"author's notes"
        self.root.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), BACKONTHREAD_HOME=str(self.home/'data'))
        self.script = self.base/'copied plugin/scripts/backonthread.py'
        shutil.copytree(SCRIPTS, self.script.parent, ignore=shutil.ignore_patterns('__pycache__'))
        self.run_cli('init','Write guide','Reviewed','Inspect map')
        self.state = self.root/'.backonthread/state.json'
        self.db = self.home/'data/registry.db'

    def run_cli(self, *args, root=None, session='owner', event=None, fail=False):
        cmd = [sys.executable,'-I',str(self.script),'--root',str(root or self.root),'--session',session,*args]
        p = subprocess.run(cmd, env=self.env, cwd=self.base, input=json.dumps(event), text=True,
                           capture_output=True, timeout=20)
        if fail:
            self.assertNotEqual(p.returncode,0)
            self.assertNotIn('Traceback',p.stderr)
            return
        self.assertEqual(p.returncode,0,p.stderr)
        if not p.stdout or args[0]=='view':
            return p.stdout
        return json.loads(p.stdout)

    def test_startup_and_scope(self):
        self.run_cli('call','Check route','Answer recorded','Read notice','-r','1')
        original = self.state.read_bytes()
        self.assertEqual(self.run_cli('boot')['parents'][0]['next'],'Inspect map')
        event = dict(session_id='owner',hook_event_name='SessionStart',cwd=str(self.root),source='compact')
        for client in ('codex','claude'):
            result = self.run_cli('hook',client,event=event)
            text = result['hookSpecificOutput']['additionalContext']
            self.assertIn('Read notice',text)
            self.assertNotIn('owner',text)
            self.assertEqual(self.run_cli('hook',client,event=dict(event,cwd=str(self.base))),'')
        other = self.run_cli('boot',session='visitor')
        self.assertNotIn('Check route',json.dumps(other))
        self.assertEqual(other['stacks'][0]['access'],'other')
        self.assertEqual(self.state.read_bytes(),original)
        self.assertFalse(self.db.exists())
        self.assertFalse(self.run_cli('service','status')['running'])

    def test_sqlite_roundtrip_and_missing_registry(self):
        self.run_cli('call','Inspect','Checked','Verify','-r','1')
        old = json.loads(self.state.read_text())
        self.run_cli('storage','sqlite')
        self.assertFalse(self.run_cli('service','status')['login_registered'])
        self.assertEqual(self.run_cli('resume')['revision'],2)
        self.assertIn('Inspect',self.run_cli('view','STATUS','--format','markdown'))
        self.run_cli('checkpoint','Draft','Check','-r','1',fail=True)
        self.assertEqual(self.run_cli('resume')['revision'],2)
        second = self.base/'second'
        second.mkdir()
        self.run_cli('init','Second','Ready','Start',root=second)
        self.run_cli('storage','sqlite',root=second)
        self.assertEqual(self.run_cli('resume',root=second)['revision'],1)
        dest = self.home/'saved.db'
        self.run_cli('backup',str(dest))
        self.run_cli('backup',str(dest),fail=True)
        self.db.rename(self.home/'original.db')
        self.run_cli('resume',fail=True)
        self.assertFalse(self.db.exists())
        dest.rename(self.db)
        self.run_cli('storage','json')
        self.assertEqual(json.loads(self.state.read_text()),old)
        self.run_cli('storage','sqlite')
        self.run_cli('handoff','--confirm','-r','2',session='reviewer')
        self.run_cli('return','Done','-r','3',session='reviewer')
        self.assertEqual(self.run_cli('resume')['path'][0]['next'],'Inspect map')
        self.assertEqual(self.run_cli('resume',root=second)['revision'],1)

    def test_missing_login_and_noninteractive_reinstall(self):
        first = self.run_cli('install')
        self.assertFalse(first['login_registered'])
        self.run_cli('service', 'start', fail=True)
        self.assertFalse(self.db.exists())
        self.run_cli('storage','sqlite')
        self.run_cli('install','--mode','on-demand')
        self.assertEqual(self.run_cli('install')['mode'], 'on-demand')
        self.assertFalse(self.run_cli('service','status')['running'])

    def test_dashboard_does_not_require_dns(self):
        probe = """
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from runtime.monitor import DashboardServer
from runtime.web import Handler
with patch('socket.getfqdn', side_effect=AssertionError('DNS lookup')):
    with DashboardServer(('127.0.0.1', 0), Handler) as server:
        assert server.server_port > 0 and server.server_name == '127.0.0.1'
"""
        subprocess.run([sys.executable, '-I', '-c', probe, str(self.script.parent)],
                       check=True, env=self.env, cwd=self.base, timeout=5)

    def test_activity(self):
        self.assertEqual(self.run_cli('install')['mode'],'disabled')
        self.run_cli('storage','sqlite')
        self.assertFalse(self.run_cli('install','--mode','on-demand')['running'])
        try:
            start = self.run_cli('service','start')
            self.assertTrue(start['running'])
            self.assertEqual(self.run_cli('service','start')['pid'],start['pid'])
            self.assertFalse(start['login_registered'])
            event = dict(cwd=str(self.root),session_id='session-a',hook_event_name='PreToolUse',
                         tool_name='apply_patch',tool_input=dict(command='*** Update File: draft.txt\n+secret text'))
            self.assertFalse(self.run_cli('edit-hook','codex',event=event))
            cfg = self.run_cli('hook-config','claude','--edits')['hooks']
            cmd = cfg['PreToolUse'][0]['hooks'][0]['command']
            edit = dict(event,session_id='session-b',tool_name='Edit',tool_input=dict(
                file_path=str(self.root/'draft.txt'), new_string='secret text'))
            output = subprocess.check_output(['/bin/sh','-c',cmd], env=self.env,
                                             input=json.dumps(edit),text=True)
            self.assertIn('overlap',output)
            self.assertNotIn('permissionDecision',output)
            for client in ('antigravity', 'copilot'):
                config = self.run_cli('hook-config', client, '--edits')
                for when in ('Pre', 'Post'):
                    if client == 'antigravity':
                        cmd = config['backonthread'][when+'ToolUse'][0]['hooks'][0]['command']
                        payload = dict(cwd=str(self.root), hookEventName=when+'ToolUse',
                                       conversationId='native-chat-id', toolCall=dict(
                                           name='edit_file', args=dict(Path='draft.txt', Target='secret text')))
                    else:
                        cmd = config['hooks'][when.lower()+'ToolUse'][0]['bash']
                        payload = dict(cwd=str(self.root), sessionId='native-chat-id', toolName='edit',
                                       toolArgs=json.dumps(dict(path='draft.txt', new_str='secret text')))
                    reply = subprocess.check_output(['/bin/sh','-c',cmd], env=self.env,
                                                    input=json.dumps(payload), text=True)
                    self.assertNotIn('decision', reply.lower())
                with closing(sqlite3.connect(self.db)) as conn:
                    kinds = conn.execute('SELECT kind FROM monitor_events WHERE client=?', (client,))
                    self.assertEqual({row[0] for row in kinds}, {'overlap', 'edit tool'})
            with urlopen(start['dashboard'], timeout=3) as page:
                self.assertIn('draft.txt',page.read().decode())
            with closing(sqlite3.connect(self.db)) as conn:
                events = str(conn.execute('SELECT * FROM monitor_events').fetchall())
                self.assertNotIn('secret text',events)
                self.assertNotIn('session-b',events)
                self.assertNotIn('native-chat-id',events)
            self.assertFalse(self.run_cli('service','stop')['running'])
        finally:
            self.run_cli('service','disable')
        self.assertFalse(self.run_cli('service','status')['running'])
        self.assertEqual(self.run_cli('resume')['revision'],1)

    def test_workspace_sessions(self):
        import re
        original = self.state.read_bytes()
        def boot(client, **extra):
            cfg = self.run_cli('hook-config', client, '--edits')
            event = dict(cwd=str(self.root), lastUserInput='private prompt')
            if client == 'copilot':
                self.assertEqual(cfg['version'], 1)
                cmd = cfg['hooks']['sessionStart'][0]['bash']
                event.update(sessionId='native-chat-id', source='resume', timestamp=123)
            else:
                cmd = cfg['backonthread']['SessionStart'][0]['command']
                event.update(conversationId='native-chat-id', hookEventName='SessionStart')
            event.update(extra)
            out = subprocess.check_output(['/bin/sh', '-c', cmd], env=self.env,
                                          cwd=self.base, input=json.dumps(event), text=True)
            self.assertNotIn('private prompt', out)
            self.assertNotIn('native-chat-id', out)
            if not out:
                return None
            data = json.loads(out)
            text = (data['additionalContext'] if client == 'copilot' else
                    data['injectSteps'][0]['systemMessage']['systemMessage'])
            key = re.search(r'BACKONTHREAD_SESSION=([a-z]+-[0-9a-f]{32})', text)[1]
            return key, json.loads(text.split('Saved data only. ')[1])
        google, preview = boot('antigravity')
        github, other = boot('copilot', source='startup')
        self.assertNotEqual(google, github)
        self.assertEqual(preview['access'], 'unassigned')
        self.assertEqual(preview, other)
        self.assertIsNone(boot('antigravity', cwd=str(self.base)))
        self.assertIsNone(boot('copilot', sessionId=''))
        self.assertEqual(self.state.read_bytes(), original)
        self.run_cli('handoff', '--confirm', '-r', '1', session=google)
        self.run_cli('checkpoint', 'Read notice', 'Verify route', '-r', '2', session=google)
        self.assertEqual(boot('antigravity')[1]['checkpoint'], 'Read notice')
        self.run_cli('handoff', '--confirm', '-r', '3', session=github)
        self.run_cli('checkpoint', 'stale', 'stop', '-r', '4', session=google, fail=True)
        self.assertEqual(boot('copilot')[1]['task']['next'], 'Verify route')
        self.assertEqual(boot('copilot', source='new', sessionId='another')[1]['access'], 'unassigned')
        self.assertNotIn(github, self.state.read_text())

"""Real CLI and installed hook commands, disposable identities and database."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from collab.integration import FILES
from collab.v1.store import ROOT


class Portability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        self.root = home / "shared engine's files"
        for part in ('collab', 'migrations', 'bin', 'hooks', 'skills', 'components/collab-view'):
            shutil.copytree(ROOT/part, self.root/part, ignore=shutil.ignore_patterns('__pycache__'))
        self.env = dict(HOME=str(home), PATH=os.environ['PATH'])
        self.bin = self.root/'bin/collab'
        self.link = home/'.local/bin/collab'
        self.database = self.root/'.collab/collaboration.db'

    def call(self, *args, env=None, fail=False, raw=False):
        out = subprocess.run([self.bin,*args], cwd=self.root, env={**self.env, **(env or {})},
                             capture_output=True, text=True, timeout=10)
        if fail:
            self.assertNotEqual(out.returncode, 0)
            return out.stderr
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout if raw else json.loads(out.stdout)

    def connect(self, client):
        config = json.loads((self.root/FILES[client]).read_text())
        event = dict(cwd=str(self.root))
        if client == 'copilot':
            event.update(sessionId='synthetic-id', source='startup')
            cmd = config['hooks']['sessionStart'][0]['bash']
        elif client == 'antigravity':
            event.update(conversationId='synthetic-id', hookEventName='SessionStart')
            cmd = config['collab']['SessionStart'][0]['command']
        else:
            event.update(session_id='synthetic-id', hook_event_name='SessionStart', source='startup')
            cmd = config['hooks']['SessionStart'][-1]['hooks'][0]['command']
        out = subprocess.check_output(['/bin/sh','-c',cmd], cwd=self.root, env=self.env,
                                      input=json.dumps(event), text=True, timeout=5)
        self.assertIn('read-only boot', out)
        self.assertNotIn('Check mobile', out)
        self.assertNotIn('Review recovery', out)
        self.assertNotIn('synthetic-id', out)
        if client in ('codex','claude'):
            return {'CODEX_THREAD_ID' if client=='codex' else 'CLAUDE_CODE_SESSION_ID':'synthetic-id'}
        return {'COLLAB_SESSION':re.search(r'COLLAB_SESSION=([a-z]+-[a-f0-9]{32}) ',out)[1]}

    def test_new_stack_from_fresh_chat(self):
        self.call('install', '--init', 'TEST', '--client', 'codex')
        a = {'CODEX_THREAD_ID': 'first'}
        b = {'CODEX_THREAD_ID': 'second'}
        self.call('switch', 'main', env=a)
        before = self.call('status', env=a)
        self.assertIn('already in use', self.call('NEW', 'main', env=b, fail=True))
        self.assertEqual(self.call('status', env=b)['access'], 'unassigned')
        self.assertEqual(self.call('NEW', 'writing', env=b)['current'], 'writing')
        self.assertEqual(self.call('status', env=b)['snapshot']['goal'], 'writing')
        self.assertIn('already owns', self.call('new', 'extra', env=b, fail=True))
        self.assertEqual(before, self.call('status', env=a))

    def test_install_and_transfer(self):
        install = ('install','--init','TEST','--client','codex')
        self.call(*install,'--dry-run')
        self.assertFalse(self.database.exists())
        self.call(*install)
        self.assertTrue(self.link.samefile(self.bin))
        self.bin = self.link
        self.call(*install, fail=True)
        a = self.connect('codex')
        self.call('switch','main',env=a)
        def edit(env, *args):
            guard = self.call('status',env=env)['guard']
            return self.call(*args,'--expected',guard,env=env)
        edit(a,'commit','-m','Parent saved','--data','{"next":"Review recovery"}')
        before = self.call('status',env=a)
        self.assertEqual(before['latest']['agent'],'codex')
        settings = self.root/'.claude/settings.json'
        settings.parent.mkdir()
        settings.write_text('{"other":true,"hooks":{"SessionStart":[{"matcher":"other","hooks":[]}]}}')
        self.call('install','--client','claude')
        self.assertTrue(json.loads(settings.read_text())['other'])
        self.assertEqual(self.call('status',env=a),before)
        self.call('install','--client','all')
        self.assertEqual(self.call('install','--client','all')['changes'],[])
        self.assertTrue(self.call('doctor','--client','all')['ready'])
        def take(env, name):
            guard = self.call('inspect',name,env=env)['guard']
            self.call('handoff',name,'--expected',guard,env=env)
        b = self.connect('claude')
        self.call('switch','main',env=b,fail=True)
        take(b,'main')
        self.assertEqual(self.call('status',env=b)['tip'],before['tip'])
        self.call('commit','-m','stale','--expected',before['guard'],env=a,fail=True)
        edit(b,'switch','-c','layout')
        edit(b,'commit','-m','Child saved','--data','{"next":"Check mobile"}')
        c = self.connect('copilot')
        take(c,'layout')
        self.assertEqual(self.connect('copilot'), c)
        self.assertIn('Check mobile', self.call('boot', env=c, raw=True))
        self.assertEqual(self.call('status',env=c)['snapshot']['next'],'Check mobile')
        edit(c,'commit','-m','Child verified')
        edit(c,'switch','-')
        d = self.connect('antigravity')
        take(d,'main')
        self.assertEqual(self.connect('antigravity'), d)
        self.assertIn('Review recovery', self.call('boot', env=d, raw=True))
        self.assertEqual(self.call('status',env=d)['snapshot']['next'],'Review recovery')
        self.assertIn('Child verified',self.call('log','layout',env=d,raw=True))

    def test_launcher_only(self):
        self.call('install', '--link')
        self.assertTrue(self.link.samefile(self.bin))
        self.assertFalse(self.database.exists())
        self.call('service', 'start', fail=True)

    def test_formats(self):
        self.call('install','--init','TEST','--client','all')
        self.call('view','status',fail=True)
        chat = self.connect('copilot')
        self.assertIn('No stack assigned',self.call('view','status',env=chat,raw=True))
        self.call('switch','main',env=chat)
        saved = self.call('status',env=chat)
        for cmd in 'status stack stack-all tree roadmap history components artifacts help'.split():
            def show(fmt):
                return self.call('view',cmd,'--format',fmt,env=chat,raw=True)
            title = cmd.upper().replace('-',' ')
            self.assertEqual(json.loads(show('json'))['view'],title)
            text = show('markdown')
            self.assertTrue(text.startswith('## '+title))
            self.assertEqual(text,show('auto'))
            self.assertNotIn(chat['COLLAB_SESSION'],text)
            self.assertIn('class="collab-view"',show('html'))
        self.assertIn('class="collab-view"',self.call('view','status',env=dict(chat,COLLAB_INLINE_HTML='1'),raw=True))
        self.assertEqual(self.call('status',env=chat),saved)

    def test_conflict_before_install(self):
        path = self.root/'.agents/skills/collab-call'
        path.mkdir(parents=True)
        self.call('install','--init','TEST','--client','all',fail=True)
        self.assertFalse(self.link.exists())
        self.assertFalse(self.database.exists())
        self.assertFalse((self.root/'.codex/hooks.json').exists())

    def test_lifecycle_views(self):
        self.call('install','--init','TEST','--client','all')
        chat = self.connect('copilot')
        def call(*args, **opts):
            return self.call(*args, env=chat, **opts)
        parent = call('switch','main')
        child = call('switch','-c','child','--expected',parent['guard'])
        returned = call('DONE','-m','Verified','--expected',child['guard'])
        self.assertEqual(returned['current'],'main')
        other = call('branch','old','--expected',returned['guard'])
        call('archive','old','--expected',other['guard'])
        before = self.database.read_bytes()
        for view in ('stack','stack-all','tree','review'):
            for state in ('active','completed','archived','all'):
                data = call('view',view,'--format','json','--visibility',state)['data']
                self.assertEqual(data['counts'],dict(active=1,completed=1,archived=1,all=3))
                if view == 'stack-all':
                    self.assertEqual([r['lifecycle'] for r in data['stacks']],
                                     ['active','completed','archived'] if state=='all' else [state])
            if os.getenv('VIEW_BROWSER'):
                page = call('view',view,'--format','html',raw=True)
                script = Path(__file__).with_name('lifecycle_browser.js').read_text()
                html = self.root / (view+'.html')
                html.write_text('<meta charset="utf-8">'+page+'<script>'+script+'</script>')
                result = subprocess.run([os.environ['VIEW_BROWSER'],'--headless','--disable-gpu',
                    '--disable-background-networking','--no-first-run','--user-data-dir='+str(self.root/'profile'),
                    '--dump-dom',html.as_uri()],capture_output=True,text=True,timeout=30,check=True)
                self.assertIn('data-result="passed"',result.stdout,view)
        self.assertEqual(before,self.database.read_bytes())
        target = call('inspect','child')
        result = call('REOPEN','child','--expected',target['guard'],'--parent-expected',returned['guard'])
        self.assertEqual(result['recovery']['snapshot']['result'],'Verified')
        self.assertEqual(call('status')['name'],'child')

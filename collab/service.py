"""Explicit service lifecycle and macOS user login registration."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

from . import settings
from .ipc import request, endpoint
from .live import live_store
from .storage import save

LABEL = 'local.collab.monitor'
DOMAIN = f'gui/{os.getuid()}'


def login_path():
    return Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')


def command(root):
    return [sys.executable, '-I', str(root / 'bin/collab'), 'service', '_run']


def login_definition(root):
    return dict(Label=LABEL, ProgramArguments=command(root), WorkingDirectory=str(root),
                RunAtLoad=True, KeepAlive={'SuccessfulExit': False}, ProcessType='Background',
                ThrottleInterval=15)


def launchctl(*args, check=True):
    result = subprocess.run(['/bin/launchctl', *args], capture_output=True, text=True, timeout=10)
    if check and result.returncode:
        raise OSError(result.stderr.strip() or 'launchctl failed')
    return result.returncode == 0


def plist(data, fmt):
    # Use the native macOS encoder without requiring a Python XML extension.
    result = subprocess.run(['/usr/bin/plutil', '-convert', fmt, '-o', '-', '--', '-'],
                            input=data, capture_output=True, timeout=5)
    if result.returncode:
        raise ValueError('Invalid login property list')
    return result.stdout


def check_login(root):
    path = login_path()
    if path.is_symlink():
        raise ValueError('Unexpected login file symlink')
    if not path.exists():
        return False
    info = json.loads(plist(path.read_bytes(), 'json'))
    if info.get('Label') != LABEL or info.get('WorkingDirectory') != str(root):
        raise ValueError('Login registration belongs to a different installation')
    return True


def unregister(root):
    if not check_login(root):
        return
    name = DOMAIN + '/' + LABEL
    if launchctl('print', name, check=False):
        launchctl('bootout', name)
    login_path().unlink()


def register(root):
    if sys.platform != 'darwin':
        raise ValueError('Login registration requires macOS')
    path = login_path()
    if check_login(root):
        unregister(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = plist(json.dumps(login_definition(root)).encode(), 'xml1')
    with path.open('xb') as output:
        output.write(raw)
    try:
        launchctl('bootstrap', DOMAIN, str(path))
    except Exception:
        path.unlink(missing_ok=True)
        raise


def hook_rule(root, client, key):
    tool = '^apply_patch$' if client == 'codex' else '^(Edit|Write|MultiEdit)$'
    args = ['python3', '-I', str(root/'hooks/edit.py'), client, key]
    return dict(matcher=tool, hooks=[dict(type='command', command=shlex.join(args), timeout=2)])


@contextmanager
def configure_hooks(root, config):
    """Merge only our two rules into existing project settings. Roll back failed starts."""
    enabled = config['service']['mode'] != 'disabled' and any(
        config['monitoring'][k] for k in ('agent_activity','conflict_detection'))
    with live_store(root).transaction() as tx:
        projects = {}
        for key, base in tx.registry().items():
            projects.setdefault(Path(base), key)
    changed = []
    try:
        for base, key in projects.items():
            for client, filename in [('codex','.codex/hooks.json'),('claude','.claude/settings.json')]:
                path = base/filename
                if path.is_symlink() or path.parent.is_symlink():
                    raise ValueError(f'Refusing to edit symlink {path}')
                if not path.exists():
                    if enabled:
                        raise ValueError(f'Missing Stage 1 hook file {path}')
                    continue
                original = json.loads(path.read_text())
                updated = json.loads(json.dumps(original))
                hooks = updated.setdefault('hooks', {})
                rule = hook_rule(root, client, key)
                for event in ('PreToolUse', 'PostToolUse'):
                    entries = hooks.get(event, [])
                    if not isinstance(entries, list):
                        raise ValueError(f'Invalid {event} in {path}')
                    if enabled and rule not in entries:
                        hooks[event] = entries + [rule]
                    elif not enabled and rule in entries:
                        hooks[event] = [entry for entry in entries if entry != rule]
                        if not hooks[event]:
                            del hooks[event]
                if updated != original:
                    if json.loads(path.read_text()) != original:
                        raise ValueError(f'Settings changed while configuring {path}')
                    save(updated, path)
                    changed.append((path, original, updated))
        yield
    except BaseException:
        for path, original, updated in reversed(changed):
            if json.loads(path.read_text()) == updated:
                save(original, path)
        raise


def status(root):
    config = settings.read(root)
    info = request(root, {'op':'status'}, timeout=1) or {'running':False}
    return dict(mode=config['service']['mode'], login_registered=check_login(root),
                monitoring=config['monitoring'], retention_days=config['privacy']['retention_days'], **info)


def wait_for(root, running, process=None):
    for _ in range(80):
        if process is not None and process.poll() is not None:
            raise OSError('Monitor exited during startup. Check the database and dashboard port.')
        if not running and not endpoint(root).exists():
            return
        if running and request(root, {'op':'status'}, timeout=1):
            return
        time.sleep(0.075)
    raise OSError('Monitor did not reach the requested state')


def stop(root):
    if request(root, {'op':'stop'}, timeout=1):
        wait_for(root, False)


def start(root, mode):
    if mode == 'always-on':
        if not check_login(root):
            raise ValueError('Login job absent. Run service enable explicitly.')
        if launchctl('print', DOMAIN+'/'+LABEL, check=False):
            launchctl('kickstart', DOMAIN+'/'+LABEL)
        else:
            launchctl('bootstrap', DOMAIN, str(login_path()))
        wait_for(root, True)
    else:
        process = subprocess.Popen(command(root), cwd=root, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   start_new_session=True)
        try:
            wait_for(root, True, process)
        except Exception:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=4)
            raise


def configure(root, mode, run_now=False):
    if mode == 'disabled':
        # Stop first, even if a hand-edited preference is invalid.
        fresh = not (root/'.collab/settings.json').exists() and not login_path().exists()

        stop(root)
        unregister(root)
        config = settings.defaults()
        try:
            config['privacy'] = settings.read(root)['privacy']
        except ValueError:
            pass
        settings.write(root, config)
        if not fresh:
            with configure_hooks(root, config):
                pass
        return
    previous = settings.read(root)
    active = previous['service']['mode']
    if mode == 'always-on' and sys.platform != 'darwin':
        raise ValueError('Login registration requires macOS')
    config = settings.read(root)
    config['service'] = settings.defaults(mode)['service']
    if active == 'disabled':
        config['monitoring'] = settings.defaults(mode)['monitoring']
    if request(root, {'op':'status'}):
        if active == mode and (mode != 'always-on' or check_login(root)):
            return
        stop(root)
    with configure_hooks(root, config):
        if mode != 'always-on':
            unregister(root)
        settings.write(root, config)
        try:
            if mode == 'always-on':
                register(root)
                wait_for(root, True)
            elif run_now:
                start(root, mode)
        except BaseException:
            if mode == 'always-on' and check_login(root):
                unregister(root)
            settings.write(root, previous if active != 'always-on' else settings.defaults())
            raise


def add_commands(commands):
    install = commands.add_parser('install', help='Choose optional monitoring. Standard is the default.')
    install.add_argument('--mode', choices=settings.MODES)
    install.add_argument('--learn-more', action='store_true')
    install.add_argument('--link', action='store_true', help='Link bin/collab in ~/.local/bin')
    service = commands.add_parser('service', help='Manage optional monitoring')
    service.add_argument('operation', metavar='ACTION',
                         choices=('status','start','stop','enable','disable','info','_run'),
                         help='status, start, stop, enable (macOS login), disable, info')


def manage(root, args):
    operation = getattr(args, 'operation', 'install')
    if operation == '_run':
        from .monitor import serve
        serve(root)
        return
    if operation == 'info' or getattr(args,'learn_more',False):
        print(settings.INFO)
        return
    if operation == 'status':
        print(json.dumps(status(root), indent=2))
        return
    mode = None
    if operation == 'install':
        mode = args.mode
        if not mode and sys.stdin.isatty():
            try:
                mode = settings.choose()
            except EOFError:
                mode = 'disabled'
        if args.link:
            link = Path.home()/'.local/bin/collab'
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.resolve() != root/'bin/collab':
                link.symlink_to(root/'bin/collab')
    with (root/'.collab/service.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if operation == 'install':
            if mode is not None or not (root/'.collab/settings.json').exists():
                configure(root, mode or 'disabled')
        elif operation == 'stop':
            stop(root)
        elif operation == 'disable':
            configure(root, 'disabled')
        elif operation == 'enable':
            configure(root, 'always-on')
        elif operation == 'start':
            config = settings.read(root)
            mode = config['service']['mode']
            if mode == 'always-on':
                if not request(root, {'op':'status'}):
                    with configure_hooks(root, config):
                        start(root, mode)
            else:
                configure(root, 'on-demand', run_now=True)
        print(json.dumps(status(root), indent=2))

"""Install workspace adapters around one shared checkout without claiming work."""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import runpy
import tempfile

from . import clients
from .identity import active_client, chat_id
from .live import is_v1
from .presentation import automatic_format
from .storage import save
from .v1.api import run
from .v1.store import locate, transaction, require

FILES = {'codex': '.codex/hooks.json', 'claude': '.claude/settings.json', **clients.FILES}
SKILLS = 'nav status stack stack-all tree roadmap history artifacts components help resume checkpoint call return park new claim handoff release'.split()


def detected():
    apps = {'codex': 'ChatGPT', 'claude': 'Claude', 'antigravity': 'Antigravity'}
    found = {client for client, app in apps.items() if any(
        (base / (app+'.app')).is_dir() for base in (Path('/Applications'), Path.home()/'Applications'))}
    for name, binary in [('codex','codex'),('claude','claude'),('copilot','copilot'),('antigravity','agy')]:
        if shutil.which(binary):
            found.add(name)
    if (Path('/Applications/Visual Studio Code.app/Contents/Resources/app/extensions/copilot').is_dir()
            or any((Path.home()/'.vscode/extensions').glob('github.copilot-chat-*'))):
        found.add('copilot')
    return found


def startup(root, client, key):
    if client in clients.FILES:
        return clients.rules(client, key, root)
    script = clients.script_path(root, 'start')
    scope = '' if key == 'COLLAB' else ' '+shlex.quote(key)
    action = dict(type='command', command=f'python3 -I {script} {client}{scope}', timeout=3)
    return {'hooks': {'SessionStart': [dict(matcher='^(startup|resume|clear|compact|fork)$', hooks=[action])]}}


def check_path(base, path):
    for parent in (path, *path.parents):
        if parent == base:
            return
        require(not parent.is_symlink(), f'Refusing symlink in {path}')
    raise ValueError('Outside project')


def plan(root, base, key, selected):
    links = {Path.home()/'.local/bin/collab': root/'bin/collab'}
    changes, report = {}, {}
    for client in selected:
        folder = base / ('.claude' if client == 'claude' else '.agents') / 'skills'
        check_path(base, folder)
        count = 0
        for slug in SKILLS:
            name = 'collab-'+slug
            source, dest = root/'skills'/name, folder/name
            require((source/'SKILL.md').is_file(), f'Missing skill {name}')
            if dest.resolve() == source.resolve() and dest.is_dir():
                count += int(slug != "nav")
            else:
                require(not os.path.lexists(dest), f'Conflicting skill: {dest}')
                links[dest] = source
        path = base/FILES[client]
        check_path(base, path)
        raw = path.read_bytes() if path.exists() else None
        config = json.loads(raw) if raw is not None else {}
        expected = startup(root, client, key)
        group = 'collab' if client == 'antigravity' else 'hooks'
        event = 'sessionStart' if client == 'copilot' else 'SessionStart'
        entries = config.setdefault(group, {}).setdefault(event, [])
        require(isinstance(entries, list), f'Invalid startup rules in {path}')
        if client == 'copilot':
            require(config.setdefault('version', 1) == 1, 'Unsupported Copilot hook version')
        rule = expected[group][event][0]
        existing = [item for item in entries if '/hooks/start.py' in json.dumps(item) and client in json.dumps(item)]
        require(not existing or existing == [rule], f'Conflicting Collab startup hook in {path}')
        if not existing:
            entries.append(rule)
            changes[path] = (raw, config)
        report[client] = dict(startup=bool(existing), shortcuts=count,
                              navigator=(folder/'collab-nav').exists())
    cli = Path.home()/'.local/bin/collab'
    if cli.resolve() == root/'bin/collab':
        del links[cli]
    else:
        require(not os.path.lexists(cli), f'Another command exists at {cli}')
    return links, changes, report


def apply(links, changes):
    created, written = [], []
    try:
        for dest, source in links.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(os.path.relpath(source, dest.parent))
            created.append(dest)
        for path, (raw, config) in changes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            require((path.read_bytes() if path.exists() else None) == raw, f'Concurrent edit: {path}')
            save(config, path)
            written.append(path)
    except BaseException:
        for path in reversed(written):
            raw, config = changes[path]
            if not path.is_symlink() and json.loads(path.read_bytes()) == config:
                if raw is None:
                    path.unlink()
                else:
                    path.write_bytes(raw)
        for dest in reversed(created):
            if dest.is_symlink() and dest.resolve() == links[dest]:
                dest.unlink()
        raise


def main(root, action, argv):
    parser = argparse.ArgumentParser(prog='collab '+action, allow_abbrev=False,
        description='Connect local clients to the current registered workspace.' if action == 'install'
        else 'Check local registration, skill links, session and view templates.',
        epilog='Use install --mode or install --link separately for legacy monitoring and launcher options.')
    parser.add_argument('--client', choices=[*FILES, 'all'], action='append')
    if action == 'install':
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--init', metavar='KEY', help='Initialize an empty private checkout only')
    args = parser.parse_args(argv)
    db = root/'.collab/collaboration.db'
    initialize = getattr(args,'init',None)
    if initialize:
        require(not db.parent.is_symlink() and not os.path.lexists(db) and not
                any((db.parent/n).exists() for n in ('state.json','projects.json','collaboration.db-wal')),
                'Existing or legacy registry detected. Never reinitialize it.')
        from .v1.store import name
        key, base = name(initialize), root
    else:
        require(is_v1(db), 'Expected the existing Collab 1.0 registry. For a new checkout use install --init KEY.')
        with transaction(db) as con:
            project = locate(con)
            key, base = project['key'], Path(project['root'])
            require(con.execute('PRAGMA quick_check').fetchone()[0]=='ok', 'Registry integrity check failed')
    available = detected()
    selected = set(args.client or available)
    if 'all' in selected:
        selected = set(FILES)
    require(selected, 'No local clients detected. Specify --client.')
    selected = sorted(selected)
    current, identified = active_client(), bool(chat_id())
    for filename in ('bin/collab', 'hooks/start.py', 'skills/collab-nav/scripts/nav.py',
                     'skills/collab-nav/references/shortcuts.md', 'components/collab-view/render.py'):
        require((root/filename).is_file(), f'Missing runtime file: {filename}')
    require(os.access(root/'bin/collab', os.X_OK), 'Launcher is not executable')
    links, changes, report = plan(root, base, key, selected)
    pending = [str(p) for p in [*links,*changes]]
    if action == 'install' and not args.dry_run:
        if initialize:
            db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=db.parent) as tmp:
                candidate = Path(tmp)/'new.db'
                run(candidate, 'installer', 'init', key, root=str(root),
                    data=dict(goal=base.name, done='Project initialized', next='Select a task.'))
                os.link(candidate, db)
        apply(links, changes)
        links, changes, report = plan(root, base, key, selected)
        require(not links and not changes, 'Incomplete installation. Run collab doctor.')
    result = dict(project=key, registry='new' if initialize else 'verified',
                  detected=sorted(available), clients=report, client=current,
                  identity=identified, format=automatic_format(),
                  ready=not links and not changes and db.exists())
    if action == 'install':
        result.update(dry_run=args.dry_run, changes=pending)
    else:
        result['missing'] = pending
        views = root/'components/collab-view'
        engine = runpy.run_path(str(views/'render.py'))
        templates = [views/(mode+suffix) for mode in engine['MODES'].values()
                     for suffix in ('.html', '.js')]
        templates.extend(views/'shared'/filename for filename in
                         ('theme.css','layout.html','header.html','footer.html','checkpoints.js','timeline-row.html'))
        result['missing'].extend(str(f) for f in templates if not f.is_file())
        if not pending:
            result['renderer'] = 'HELP smoke test passed' if 'collab-help' in engine['render']('help') else 'failed'
            result['ready'] = result['renderer'] != 'failed'
    print(json.dumps(result, indent=2))
    if action == 'doctor' and not result['ready']:
        raise SystemExit(1)

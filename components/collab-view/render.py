"""Render a read-only collab-nav snapshot for the chat visualization host."""
import argparse
from collections import defaultdict
from datetime import datetime
from html import escape
from string import Template
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import json
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
NAV = HERE.parents[1] / 'skills/collab-nav/scripts/nav.py'
ACCESS = {'mine': 'This chat', 'other': 'Other chat', 'available': 'Available'}


def read_stack(nav, root, key):
    # The original navigator takes a state file. The live store takes a project root.
    source = root if 'live_store' in nav else root / '.collab/state.json'
    return nav['read_stack'](source, key)


def activity_index(nav):
    if 'live_store' not in nav or not (nav['ROOT'] / '.collab/collaboration.db').is_file():
        return {}
    from collab.live import is_v1
    from collab.v1.api import run
    db = nav['ROOT'] / '.collab/collaboration.db'
    if not is_v1(db):
        return {}
    report = run(db, nav['chat_id'](), 'review', all=True, visibility='all')
    return {(r['project'], r['branch']): r for r in report['rows']}


def snapshot(nav, directory=None, timelines=None):
    activity = activity_index(nav) if timelines is None else {}
    data, projects, roots = {}, {}, {}
    home = None
    for entry in nav['run']({'op': 'STACK'}):
        key = entry['key']
        try:
            db, stack = read_stack(nav, Path(entry['root']), key)
            view = nav['view'](db, stack, False)
            project, point = view['project'], view['checkpoint']
            path = view['path']
            history = sorted((c for c in db['checkpoints'] if c['stack_id'] == stack['id']),
                             key=lambda c: c['revision'], reverse=True)
            rows = [dict(revision=c['revision'], text=c.get('name') or c['summary'],
                         timestamp=checkpoint_time(c.get('created_at'))) for c in history]
            if timelines is not None:
                timelines[key] = [dict(row, event=c.get('event'), summary=c.get('summary'),
                                       next_action=c.get('next_action'))
                                  for row, c in zip(reversed(rows), reversed(history))]
            title = project.get('name') or project['key'].replace('-', ' ').title()
            root = roots.get(entry['root'], key)
            data[key] = dict(title=title if root == key else key, access=ACCESS[entry['access']],
                             project_key=root, branch=stack.get('branch_name') or key,
                             path='Root · No active child' if len(path)==1 else ' › '.join(f['goal'] for f in path),
                             rev=stack['revision'], name=point.get('name'), summary=point['summary'],
                             next=path[-1]['resume_at'],
                             history=rows)
            review = activity.get((project['key'], stack.get('branch_name')))
            state = review['lifecycle'] if review else stack.get('status', 'active')
            data[key]['lifecycle'] = state
            if state == 'archived':
                data[key]['access'] = 'Unassigned'
            if review:
                data[key]['activity'] = review['activity'] + ' · ' + review['age']
            roots[entry['root']] = root
            projects[key] = (project.get('parent'), project.get('category')) if root == key else (root, None)
            if directory is not None:
                item = directory.setdefault(root, dict(name=title, parent=project.get('parent'),
                                                       goal=project.get('goal', ''), stacks=[]))
                if review and review['attention']:
                    item['attention'] = item.get('attention', 0) + 1
                item.setdefault('states', {})[key] = state
                item['stacks'].append((key, data[key]['access']))
            if entry['access'] == 'mine':
                home = key
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            if timelines is not None:
                timelines[key] = []
            projects[key] = (None, None)
            data[key] = dict(title=key, access='Unavailable', path='Unknown', rev='—',
                             name='Unavailable', summary='Could not read this stack.',
                             next='Check the project registry and local state.', history=[])
    if not home:
        home = 'No active stack'
        data[home] = dict(title='No active stack', access='Unassigned', path='No selection',
                          rev='—', name='No selection', summary='Choose a stack to preview.',
                          next='Resume a saved stack or start a new one.', history=[])
    return data, home, projects, len(roots)


def project_map(directory):
    """Render each project once, even with missing or cyclic parent records."""
    children = defaultdict(list)
    for key, item in directory.items():
        parent = item['parent']
        children[parent if parent in directory else None].append(key)
    seen = set()

    def node(key):
        if key in seen:
            return ''
        seen.add(key)
        item = directory[key]
        name = item['name']
        label = name if len(name) <= 17 else key
        button = (f'<button data-p="{escape(key)}" title="{escape(name)}" '
                  f'aria-label="{escape(name)} ({escape(key)})">{escape(label)}</button>')
        nested = ''.join(node(k) for k in children[key])
        group = f'<ul>{nested}</ul>' if nested else ''
        return f'<li>{button}{group}</li>'

    return ''.join(node(k) for k in [*children[None], *directory])


def tree(data, home, projects):
    children = defaultdict(lambda: defaultdict(list))
    for key, (parent, category) in projects.items():
        if parent in projects and category == projects[parent][1]:
            category = None
        children[parent if parent in projects else None][category].append(key)
    seen = set()

    def branch(label, content, start):
        attr = ' data-start open' if start else ''
        return f'<details{attr}><summary>{escape(label)}</summary><div>{content}</div></details>'

    def descendants(parent):
        result = ''
        for category, keys in children[parent].items():
            content = ''.join(node(k) for k in keys)
            if category and content:
                content = branch(category, content, 'class="mine"' in content)
            result += content
        return result

    def node(key):
        if key in seen:
            return ''
        seen.add(key)
        status = data[key]['access']
        cls = {'This chat':'mine', 'Other chat':'other'}.get(status, '')
        item = data[key]
        project = item.get('project_key', key)
        nested = descendants(key)
        label = key
        if key != project:
            label = item['branch'].removeprefix(project + ':').removeprefix(project + '-')
            label = ' '.join(word.upper() if word.upper() in {'UI', 'OSS', 'API'} else word.lower()
                             for word in label.split('-'))
            label = label[:1].upper() + label[1:]
        elif nested:
            label = 'Main'
        title = escape(f"{key} · {status} · {item.get('lifecycle', 'active')}")
        button = (f'<button data-k="{escape(key)}" class="{cls}" title="{title}" '
                  f'aria-label="{title}"><span>{escape(label)}</span></button>')
        if not nested:
            return button
        return branch(key, button+nested, key == home or 'class="mine"' in nested)

    return descendants(None) + ''.join(node(k) for k in projects if k not in seen)


def milestones(path, queue=False):
    """Read top-level milestones, retaining nested updates as supporting text."""
    if not path.is_file():
        return []
    rows = []
    markers = {'✅': 0, '[x]': 0, '[X]': 0, '🟡': 1, '[-]': 1, '⬜': 2, '[ ]': 2}
    for raw in path.read_text().splitlines():
        match = re.match(r'^(\s*)[-*] (✅|🟡|⬜|\[[ xX-]\])\s+(.+)', raw)
        if not match:
            continue
        indent, mark, text = match.groups()
        text = re.sub(r'\[([^]]+)\]\([^)]+\)', r'\1', text).replace('`', '')
        if indent:
            if rows:
                rows[-1][2] = (rows[-1][2] + ' ' + mark + ' ' + text).strip()
            continue
        title, _, note = text.replace(' · ', ' — ', 1).partition(' — ')
        rows.append([title, markers[mark], note])
    if queue and not any(row[1] == 1 for row in rows):
        for row in rows:
            if row[1] == 2:
                row[1] = 1
                break
    return rows


class Fragment(str):
    """Rendered markup. All other template arguments are plain text."""


def component(file, **fields):
    template = Template((HERE / file).read_text())
    values = {key: value if isinstance(value, Fragment) else escape(str(value))
              for key, value in fields.items()}
    return Fragment(template.substitute(values))


# Root, command, icon, header controls and footer content. Only static markup here.
VIEWS = {
    'review': ('collab-review', 'REVIEW', 'clipboard-list',
        '<select aria-label="Filter stacks"></select>',
        'Read-only · No automatic changes<span></span>'),
    'graph': ('collab-work', 'GRAPH', 'git-branch',
        '<select aria-label="Project"></select>',
        'Read-only · Branch history<span></span>'),
    'compact': ('stack-demo', 'STACK', 'layers',
        '<select id="stack-inspect" aria-label="Preview stack"></select>',
        '<span class="row"><i data-lucide="eye" aria-hidden="true"></i>Read-only snapshot · @@COUNT@@</span><button type="button">@@HOME@@</button>'),
    'tree': ('stack-tree', 'STACK ALL', 'folder-tree',
        '<small>@@COUNT@@</small><button id="expand">Expand all</button>',
        '<span class="row"><span class="mine">This chat</span><span class="other">Other chat</span><span>Available</span></span><button id="home">Back to this chat</button>'),
    'projects': ('project-map', 'TREE', 'network',
        '<small>@@COUNT@@</small><button>@@RESET@@</button>',
        '<i data-lucide="eye" aria-hidden="true"></i>@@FOCUS@@'),
    'roadmap': ('road-preview', 'ROADMAP', 'milestone',
        '<nav><button>Current stack</button><button>Whole project</button></nav>',
        ''),
    'history': ('hist-demo', 'HISTORY', 'history',
        '<select aria-label="Preview stack"></select>',
        'Read-only · Pacific time<span></span>'),
    'artifacts': ('artifact-preview', 'ARTIFACTS', 'files',
        '<select aria-label="Project"><option value="all">All projects</option></select>',
        'Read-only · File presence checked · Accepted files count as delivered'),
    'components': ('catalog-demo', 'COMPONENTS', 'blocks',
        '<select aria-label="Origin stack"><option value="all">All origins</option></select>',
        'Read-only component catalog'),
    'help': ('collab-help', 'HELP', 'book-open',
        '<input type="search" placeholder="Search commands or goals…" aria-label="Search all commands">',
        'Read-only guide · Expand a command for usage and examples.'),
    'status': ('collab-status', 'STATUS', 'activity',
        '<span>@@PROJECT@@</span><small>Revision @@REVISION@@</small>',
        '<details><summary>@@LABEL@@</summary>@@DETAILS@@</details>'),
}


def layout(mode, **slots):
    """Compose the shell first, then insert escaped text or trusted fragments once."""
    root, command, icon, controls, content = VIEWS[mode]
    header = component('shared/header.html', command=command, icon=icon,
                       controls=Fragment(controls))
    footer = component('shared/footer.html', content=Fragment(content)) if content or mode == "roadmap" else ''
    page = component('shared/layout.html', root=root, command=command,
                     theme=Fragment((HERE / 'shared/theme.css').read_text()),
                     header=header, footer=footer,
                     body=Fragment((HERE / (mode+'.html')).read_text()),
                     script=Fragment((HERE / (mode+'.js')).read_text()))
    if mode in ('compact', 'tree', 'projects', 'review'):
        slots['LIFECYCLE'] = Fragment((HERE / 'shared/lifecycle.js').read_text())
    if mode in ('compact', 'tree', 'history'):
        slots['CHECKPOINTS'] = Fragment((HERE / 'shared/checkpoints.js').read_text())

    def insert(match):
        value = slots[match[1]]
        return value if isinstance(value, Fragment) else escape(str(value))
    return re.sub(r'@@([A-Z]+)@@', insert, page)


def timeline(events):
    return Fragment(''.join(component('shared/timeline-row.html', kind=kind,
                                      icon=icon, label=label, text=text)
                            for kind, icon, label, text in events))


def checklist(rows):
    if not rows:
        return ''
    count = sum(row[1] == 0 for row in rows)
    segments = ''.join('<span></span>' if row[1] == 0 else '<span class="pending"></span>'
                       for row in rows)
    return Fragment(f'<div class="progress-label">Branch checklist · {count} of {len(rows)} complete</div>'
                    f'<div class="track" aria-hidden="true">{segments}</div>')


def checkpoint_time(value):
    if not value:
        return ''
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if date.tzinfo:
            return date.astimezone(ZoneInfo('America/Los_Angeles')).strftime('%b %d, %Y · %I:%M %p %Z')
    except (ValueError, ZoneInfoNotFoundError):
        pass
    return value


def status_data(view, title, rows):
    frame, point, stack = view['path'][-1], view['checkpoint'], view['stack']
    goal = frame['goal']
    step = frame.get('step') or ''
    if not step.strip() or re.fullmatch(r'legacy frame \d+', step):
        step = goal
    return dict(project=view['project']['key'], title=title, revision=stack['revision'],
                branch=stack.get('branch_name') or stack['key'], goal=goal, now=step,
                saved=point['summary'], next=frame['resume_at'], checklist=rows,
                checkpoint=point.get('name'), timestamp=checkpoint_time(point.get('created_at')))


def status_view(data):
    title, goal, step = data['title'], data['goal'], data['now']
    events = timeline([
        ('saved', 'circle-check', 'Saved', data['saved']),
        ('now', 'circle-dot', 'Now', step),
        ('next', 'circle', 'Next', data['next']),
    ])
    metadata = ' · '.join(filter(None, (data['checkpoint'], data['timestamp'])))
    content = f'<h2>{escape(title)}</h2>'
    if goal != step:
        content += f'<p>{escape(goal)}</p>'
    if metadata:
        content += f'<p>{escape(metadata)}</p>'
    return layout('status', PROJECT=data['project'], REVISION=data['revision'],
                  BRANCH=data['branch'], EVENTS=events, WARNING=data.get('warning', ''),
                  PROGRESS=checklist(data['checklist']), DETAILS=Fragment(content),
                  LABEL='Goal and checkpoint details' if goal != step else 'Checkpoint details')


def scoped_view(nav, mode):
    current = next((s for s in nav['run']({'op':'STACK'}) if s.get('access') == 'mine'), None)
    if not current:
        return dict(message='No stack assigned to this chat.')
    root, key = Path(current['root']), current['key']
    view = nav['view'](*read_stack(nav, root, key), False)
    project = view['project']
    title = project.get('name') or project['key'].replace('-', ' ').title()
    queue = next((p for p in sorted((root / 'stacks').glob('*.md'))
                  if p.read_text().partition('\n')[0].split(' · ')[0] == '# ' + key), None)
    rows = milestones(queue, True) if queue else []
    if mode == 'status':
        if queue:
            title = queue.read_text().partition('\n')[0].partition(' · ')[2] or title
        result = status_data(view, title, rows)
        review = activity_index(nav).get((project['key'], result['branch']))
        if review and review['attention']:
            result['warning'] = review['activity'].title() + ' · ' + review['suggestion']
        return result
    upcoming = next((r[0] for r in rows if r[1] == 2), None)
    next_step = 'Next up · '+upcoming if upcoming else view['path'][-1]['resume_at']
    whole = milestones(root / 'ROADMAP.md')
    active = [r[0] for r in whole if r[1] == 1]
    footer = 'In progress · ' + ' · '.join(active) if active else 'Project milestones'
    views = [[key, next_step, rows], [title, footer, whole]]
    return dict(scopes=views)


def artifacts(nav):
    data, seen, unavailable = {}, set(), []
    for entry in nav['run']({'op': 'STACK'}):
        key = entry['key']
        if 'root' not in entry:
            unavailable.append(key)
            continue
        root = Path(entry['root'])
        if root in seen:
            continue
        seen.add(root)
        db, _ = read_stack(nav, root, key)
        stacks = {s['id']: s['key'] for s in db['stacks']}
        owners = {f['id']: stacks.get(f['stack_id'], 'Unknown') for f in db['frames']}
        for item in db.get('artifacts', []):
            uri = item.get('actual_uri')
            group = 'Planned'
            if uri:
                group = 'Delivered' if (root / uri).is_file() else 'Missing'
            label = uri or item['target_uri']
            if Path(label).is_absolute():
                label = Path(label).name
            status = 'Accepted' if group == 'Delivered' and item.get('status') == 'accepted' else group
            data.setdefault(key, []).append(dict(
                key=f"{key}:{item['id']}", stack=owners.get(item['frame_id'], 'Unknown'),
                goal=item.get('expected_outcome'), kind=item.get('kind'), path=label,
                version=item.get('version_ref'), group=group, status=status))
    return dict(data=data, unavailable=unavailable)


def graph_view(model):
    projects = model if isinstance(model, list) else [model]
    payload = json.dumps(dict(projects=projects), ensure_ascii=True).replace('<', r'\u003c')
    return layout('graph', GRAPH=Fragment(payload))


def view_data(mode, nav_path=NAV, *, all_projects=False):
    if mode == 'review':
        nav = runpy.run_path(str(nav_path))
        from collab.v1.api import run
        return run(nav['ROOT'] / '.collab/collaboration.db', nav['chat_id'](), 'review', all=all_projects, visibility='all')
    if mode == 'graph':
        nav = runpy.run_path(str(nav_path))
        from collab.v1.api import run
        return run(nav['ROOT'] / '.collab/collaboration.db', nav['chat_id'](), 'graph')
    if mode == 'help':
        return json.loads((HERE / 'help.json').read_text())
    if mode == 'components':
        registry = runpy.run_path(str(nav_path))['ROOT'] / '.collab/components.json'
        fields = ('id', 'type', 'purpose', 'origin', 'version', 'usage', 'location', 'changes')
        catalog = []
        for item in (json.loads(registry.read_text()) if registry.exists() else []):
            row = {field: item.get(field) or 'Unspecified' for field in fields}
            row['dependencies'] = item.get('dependencies') or []
            catalog.append(row)
        return catalog
    if mode == 'artifacts':
        return artifacts(runpy.run_path(str(nav_path)))
    if mode == 'history':
        timelines = {}
        _, home, _, _ = snapshot(runpy.run_path(str(nav_path)), timelines=timelines)
        return dict(data=timelines, home=home)
    if mode in ('roadmap', 'status'):
        return scoped_view(runpy.run_path(str(nav_path)), mode)
    directory = {} if mode == 'projects' else None
    data, home, projects, count = snapshot(runpy.run_path(str(nav_path)), directory)
    if directory is not None:
        current = next((k for k, item in directory.items() if any(
            name == home for name, _ in item['stacks'])), None)
        unavailable = [k for k, item in data.items() if item['access'] == 'Unavailable']
        return dict(data=directory, home=current, unavailable=unavailable)
    return dict(data=data, home=home, projects=projects, count=count)


def render(mode, nav_path=NAV, *, all_projects=False):
    model = view_data(mode, nav_path, all_projects=all_projects)
    if mode == 'graph':
        return graph_view(model)
    def encode(value):
        return Fragment(json.dumps(value, ensure_ascii=True).replace('<', r'\u003c'))
    if mode == 'help':
        return layout(mode, GROUPS=encode(list(model.values())))
    if mode in ('components', 'history', 'artifacts', 'review'):
        return layout(mode, DATA=encode(model))
    if 'message' in model:
        return '<p>' + escape(model['message']) + '</p>'
    if mode == 'status':
        return status_view(model)
    if mode == 'roadmap':
        return layout(mode, VIEWS=encode(model['scopes']))
    data, home = model['data'], model['home']
    if mode == 'projects':
        directory, current, unavailable = data, home, model['unavailable']
        focus = 'This chat · '+current if current else 'No active stack'
        if unavailable:
            focus += ' · Unavailable: ' + ', '.join(unavailable)
        if not directory:
            return '<p>No readable projects. ' + escape(focus) + '</p>'
        home = current or next(iter(directory))
        payload = json.dumps(dict(data=directory, home=home)).replace('<', r'\u003c')
        return layout('projects', DATA=Fragment(payload), TREE=Fragment(project_map(directory)),
                      COUNT=f'{len(directory)} projects', FOCUS=focus,
                      RESET='Current project' if current else 'Reset preview')
    projects, count = model['projects'], model['count']
    payload = json.dumps(dict(data=data, home=home), ensure_ascii=True).replace('<', r'\u003c')
    values = dict(DATA=Fragment(payload), HOME='Back to '+home if home in projects else 'Clear preview',
                  COUNT=f'{count} projects · {len(projects)} stacks', TREE=Fragment(tree(data, home, projects)))
    return layout(mode, **values)


MODES = {'REVIEW': 'review', 'GRAPH': 'graph', 'STACK': 'compact', 'STACK ALL': 'tree', 'TREE': 'projects', 'ROADMAP': 'roadmap',
             'HISTORY': 'history', 'ARTIFACTS': 'artifacts', 'COMPONENTS': 'components',
             'STATUS': 'status', 'HELP': 'help'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=MODES)
    args = parser.parse_args()
    print(render(MODES[args.command]))

"""Local view adapters. HTML and text share the same snapshot builders."""
import argparse
import json
import os
import re
import runpy

from .identity import chat_id


def automatic_format():
    # A client identity alone does not prove the host can display HTML.
    return 'html' if os.getenv('COLLAB_INLINE_HTML') == '1' else 'markdown'


def plain(value):
    text = ' '.join(str(value).split())
    return re.sub(r'([\\`*_{}\[\]<>|~])', r'\\\1', text)


def filter_stacks(command, model, visibility):
    """Filter text and JSON snapshots. STACK remains scoped to this chat."""
    from .v1.activity import matches, visibility_counts

    if command == 'REVIEW':
        model['rows'] = [r for r in model['rows'] if matches(r['lifecycle'], visibility)]
        model['attention'] = sum(r['attention'] for r in model['rows'])
    elif command == 'TREE':
        states = []
        for project in model['data'].values():
            states.extend(project['states'].values())
            if not matches('active', visibility):
                project.pop('attention', None)
            project['states'] = {k:s for k,s in project['states'].items() if matches(s, visibility)}
            project['stacks'] = [row for row in project['stacks'] if row[0] in project['states']]
        model['counts'] = visibility_counts(states)
    elif command in ('STACK ALL', 'STACK'):
        data = model['data']
        states = {k:data[k].get('lifecycle', 'active') for k in model['projects']}
        model['counts'] = visibility_counts(states.values())
        model['projects'] = {k:v for k,v in model['projects'].items() if matches(states[k], visibility)}
        if model['home'] in states and model['home'] not in model['projects']:
            model['home'] = 'No matching stack'
            data[model['home']] = dict(path='', summary='', next='', history=[])
    return model


def markdown(command, model):
    lines = ['## '+command, '']

    def heading(text):
        lines.extend(['', '### '+plain(text)])

    def field(label, value):
        if value is not None and value != '':
            lines.append(f'- **{label}** · {plain(value)}')

    def milestones(rows):
        if rows:
            field('Complete', f'{sum(r[1] == 0 for r in rows)} of {len(rows)}')
        for text, state, note in rows:
            field(('Done', 'In progress', 'Planned')[state], text + (' — '+note if note else ''))

    if isinstance(model, dict) and 'counts' in model:
        field('Stacks', ' · '.join(f'{k.title()} {v}' for k,v in model['counts'].items()))
    if isinstance(model, dict) and 'message' in model:
        lines.append(model['message'])
    elif command == 'STATUS':
        field('Work', f"{model['project']} / {model['branch']} · Revision {model['revision']}")
        for name in ('saved', 'now', 'next', 'goal', 'checkpoint', 'timestamp'):
            if name != 'goal' or model['goal'] != model['now']:
                field(name.title(), model[name])
        field('Review', model.get('warning'))
        milestones(model['checklist'])
    elif command == 'ROADMAP':
        for title, note, rows in model['scopes']:
            heading(title)
            milestones(rows)
            lines.append(plain(note))
    elif command == 'HELP':
        for group, commands in model.items():
            heading(group)
            for name, label, detail, *extra in commands:
                field(name, f'{label} {detail}')
                if extra:
                    field('Usage', f'{extra[0]} ({extra[1]})')
    elif command == 'COMPONENTS':
        for row in model:
            heading(row['id'])
            for key, value in row.items():
                if key != 'id':
                    field(key.title(), ', '.join(value) if isinstance(value, list) else value)
    elif command == 'ARTIFACTS':
        for project, items in model['data'].items():
            heading(project)
            for item in items:
                field(item['status'], ' · '.join(str(item[k]) for k in
                      ('path', 'stack', 'kind', 'goal', 'version') if item[k]))
    elif command == 'REVIEW':
        field('Needs attention', f"{model['attention']} of {len(model['rows'])} stacks")
        for row in model['rows']:
            heading(f"{row['project']} / {row['branch']}")
            field('Activity', row['activity'] + ' · ' + row['age'])
            if row['goal'] != row['checkpoint']:
                field('Goal', row['goal'])
            field('State', f"{row['lifecycle']} · {row['access']} · Revision {row['revision']}")
            field('Last activity', row['last_activity'])
            field('Checkpoint', row['checkpoint'])
            field('Blocker', row['blocker'])
            field('Next', row['next'])
            field('Suggestion', row['suggestion'])
    elif command == 'GRAPH':
        heading(model['project'])
        names = {b['id']: b['name'] for b in model['branches']}
        commits = {c['id']: c for c in model['commits']}
        for branch in model['branches']:
            tip = commits.get(branch['tip'])
            field('Branch', f"{branch['name']} · {branch['access']} · Revision {branch['revision']}")
            if tip:
                field('Latest', tip['message'])
                field('Next', tip['snapshot'].get('next'))
        heading('Branch history')
        for c in model['commits']:
            parents = [p[:9] for p in (c['p1'], c['p2']) if p]
            links = ' ← ' + ' + '.join(parents) if parents else ''
            field(c['id'][:9], f"{names[c['branch']]} · {c['kind']} · {c['message']}{links}")
        if model['before']:
            field('Earlier history', f"collab graph --before {model['before']}")
    elif command == 'TREE':
        for key, item in model['data'].items():
            heading(f"{key} · {item['name']}")
            field('Needs attention', item.get('attention'))
            field('Parent', item['parent'])
            field('Purpose', item['goal'])
            for stack, access in item['stacks']:
                field('Stack', f"{stack} · {item['states'][stack]} · {access}")
    elif command == 'STACK ALL':
        for key, (parent, _) in model['projects'].items():
            item = model['data'][key]
            label = f"{parent+' → ' if parent else ''}{key} · Revision {item['rev']}"
            field(item['access'], ' · '.join(filter(None, (label, item.get('lifecycle'), item.get('activity'), item['next']))))
    else:
        home = model['home']
        heading(home)
        if command == 'STACK':
            item = model['data'][home]
            field('Lifecycle', item.get('lifecycle'))
            field('Activity', item.get('activity'))
            for key in ('path', 'summary', 'next'):
                field(key.title(), item[key])
            history = item['history']
        else:
            history = reversed(model['data'].get(home, []))
        for row in history:
            field(f"Revision {row['revision']}", ' · '.join(filter(None, (
                row.get('timestamp'), row.get('event'), row['text']))))
            if row.get('summary') != row['text']:
                field('Details', row.get('summary'))
            field('Next', row.get('next_action'))
    if isinstance(model, dict):
        for key in model.get('unavailable', []):
            field('Unavailable', key)
    if len(lines) == 2:
        lines.append('No records.')
    return '\n'.join(lines)


def main(root, args):
    renderer = runpy.run_path(str(root/'components/collab-view/render.py'))
    parser = argparse.ArgumentParser(prog='collab view')
    parser.add_argument('command', nargs='+', help=', '.join(renderer['MODES']))
    parser.add_argument('--format', choices=('auto','markdown','html','json'), default='auto')
    parser.add_argument('--all', action='store_true', help='Include all projects in REVIEW')
    parser.add_argument('--visibility', choices=('active','completed','archived','all'))
    options = parser.parse_args(args)
    command = ' '.join(options.command).replace('-', ' ').upper()
    if options.all and command != 'REVIEW':
        parser.error('--all is only available for REVIEW')
    if command not in renderer['MODES']:
        parser.error('Unknown view. Choose '+', '.join(renderer['MODES']))
    if command not in ('HELP', 'COMPONENTS') and not chat_id():
        raise ValueError('Missing session identity. Recover your client startup context.')
    mode = renderer['MODES'][command]
    fmt = automatic_format() if options.format == 'auto' else options.format
    if options.visibility and (command not in ('STACK','STACK ALL','TREE','REVIEW') or fmt == 'html'):
        parser.error('Use --visibility for stack, stack-all, tree or review text/JSON. HTML has interactive filters.')
    if fmt == 'html':
        print(renderer['render'](mode, all_projects=options.all))
        return
    data = renderer['view_data'](mode, all_projects=options.all)
    filter_stacks(command, data, options.visibility or 'active')
    if fmt == 'json':
        # The interactive picker needs other stacks. Text clients only need the selected one.
        if command == 'STACK ALL':
            data = dict(home=data['home'], counts=data['counts'], stacks=[
                dict(key=key, parent=parent, **{k:data['data'][key].get(k) for k in
                     ('branch', 'access', 'lifecycle', 'rev', 'next', 'activity')})
                for key, (parent, _) in data['projects'].items()])
        if command in ('STACK', 'HISTORY'):
            home = data['home']
            data = dict(home=home, data=data['data'].get(home), **({'counts': data['counts']} if command == 'STACK' else {}))
        print(json.dumps(dict(view=command, data=data), ensure_ascii=False, indent=2))
    else:
        print(markdown(command, data))

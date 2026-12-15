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

    if isinstance(model, dict) and 'message' in model:
        lines.append(model['message'])
    elif command == 'STATUS':
        field('Work', f"{model['project']} / {model['branch']} · Revision {model['revision']}")
        for name in ('saved', 'now', 'next', 'goal', 'checkpoint', 'timestamp'):
            if name != 'goal' or model['goal'] != model['now']:
                field(name.title(), model[name])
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
    elif command == 'TREE':
        for key, item in model['data'].items():
            heading(f"{key} · {item['name']}")
            field('Parent', item['parent'])
            field('Purpose', item['goal'])
            for stack, access in item['stacks']:
                field('Stack', f'{stack} · {access}')
    elif command == 'STACK ALL':
        for key, (parent, _) in model['projects'].items():
            item = model['data'][key]
            field(item['access'], f"{parent+' → ' if parent else ''}{key} · Revision {item['rev']} · {item['next']}")
    else:
        home = model['home']
        heading(home)
        if command == 'STACK':
            item = model['data'][home]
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
    options = parser.parse_args(args)
    command = ' '.join(options.command).replace('-', ' ').upper()
    if command not in renderer['MODES']:
        parser.error('Unknown view. Choose '+', '.join(renderer['MODES']))
    if command not in ('HELP', 'COMPONENTS') and not chat_id():
        raise ValueError('Missing session identity. Recover your client startup context.')
    mode = renderer['MODES'][command]
    fmt = automatic_format() if options.format == 'auto' else options.format
    if fmt == 'html':
        print(renderer['render'](mode))
        return
    data = renderer['view_data'](mode)
    if fmt == 'json':
        # The interactive picker needs other stacks. Text clients only need the selected one.
        if command == 'STACK ALL':
            data = dict(home=data['home'], stacks=[
                dict(key=key, parent=parent, **{k:data['data'][key].get(k) for k in
                     ('branch', 'access', 'rev', 'next')})
                for key, (parent, _) in data['projects'].items()])
        if command in ('STACK', 'HISTORY'):
            home = data['home']
            data = dict(home=home, data=data['data'].get(home))
        print(json.dumps(dict(view=command, data=data), ensure_ascii=False, indent=2))
    else:
        print(markdown(command, data))

"""Storage-independent stack transitions and ownership rules."""
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .identity import chat_id
from .storage import root_for


def one(rows, **fields):
    matches = [row for row in rows if all(row[k] == v for k, v in fields.items())]
    if len(matches) != 1:
        raise ValueError(f'Expected one record matching {fields}')
    return matches[0]


def view(db, stack, outputs):
    project = one(db['projects'], id=stack['project_id'])
    history = [c for c in db['checkpoints'] if c['stack_id'] == stack['id']]
    checkpoint = one(history, revision=stack['revision'])
    current = stack['head_frame_id']
    if checkpoint['frame_id'] != current:
        raise ValueError('Checkpoint and head disagree')
    path = []
    ids = set()
    while current is not None:
        frame = one(db['frames'], stack_id=stack['id'], id=current)
        if current in ids or frame['status'] != 'open':
            raise ValueError('Invalid active path')
        path.append(frame)
        ids.add(current)
        current = frame['parent_frame_id']
    result = dict(stack=stack, project=project, path=path[::-1], checkpoint=checkpoint)
    if outputs:
        if checkpoint['event'] in ('return', 'park'):
            ids.add(one(history, revision=stack['revision'] - 1)['frame_id'])
        result['artifacts'] = [dict(a, exists=(Path(project['root_uri']) / a['actual_uri']).exists()
                                    if a['actual_uri'] else None)
                               for a in db['artifacts'] if a['frame_id'] in ids]
    return result


def change(db, stack, op, args):
    def take(field):
        value = args.pop(field)
        if not isinstance(value, str) or not value.strip() or '\x00' in value:
            raise ValueError(f'Invalid {field}')
        return value.strip()

    def add(table, **fields):
        rows = db[table]
        row = dict(id=max((r['id'] for r in rows), default=0) + 1,
                   created_at=now, **fields)
        rows.append(row)
        return row

    now = datetime.now(timezone.utc).isoformat()
    if op == 'NEW':
        if one(db['projects'], id=stack['project_id'])['status'] != 'active':
            raise ValueError('Inactive project')
        key = take('new_key').upper()
        if any(s['key'] == key for s in db['stacks']):
            raise ValueError('Stack already in state. Check registry before retrying')
        stack = add('stacks', key=key, project_id=stack['project_id'], revision=1, status='active')
        root = add('frames', stack_id=stack['id'], parent_frame_id=None, goal=take('goal'),
                   done_when=take('done_when'), resume_at=take('next'), status='open', result=None)
        stack['head_frame_id'] = root['id']
        add('checkpoints', stack_id=stack['id'], frame_id=root['id'], revision=1,
            event='new', name=None, summary=root['goal'], next_action=root['resume_at'])
        if args:
            raise ValueError('Unexpected new stack options')
        return view(db, stack, True)

    before = view(db, stack, False)
    frame = before['path'][-1]
    if stack['status'] != 'active' or before['project']['status'] != 'active':
        raise ValueError('Inactive stack or project')
    for field, expected in [('revision', stack['revision']), ('head', frame['id'])]:
        value = args.pop(field)
        if type(value) is not int or value != expected:
            raise ValueError('Stale revision or head')
    name = take('name') if 'name' in args else None
    sid = stack['id']
    if name and any(c['stack_id'] == sid and c['name'] == name for c in db['checkpoints']):
        raise ValueError('Duplicate checkpoint')
    if op == 'CHECKPOINT':
        note = take('summary')
        dest = frame
        dest['resume_at'] = take('next')
    elif op == 'CLOSE_PARKED':
        child_id = args.pop('child')
        if type(child_id) is not int:
            raise ValueError('Expected a parked child id')
        child = one(db['frames'], id=child_id, stack_id=sid,
                    parent_frame_id=frame['id'], status='parked')
        note = take('result')
        child.update(status='done', result=note)
        dest = frame
        if 'parent_next' in args:
            dest['resume_at'] = take('parent_next')
    elif op == 'CALL':
        frame['resume_at'] = take('parent_resume')
        note = take('goal')
        dest = add('frames', stack_id=sid, parent_frame_id=frame['id'], goal=note,
                   done_when=take('done_when'), resume_at=take('next'), status='open', result=None)
        if 'target' in args:
            add('artifacts', frame_id=dest['id'], target_uri=take('target'), kind=take('kind'),
                expected_outcome=take('outcome'), actual_uri=None, version_ref=None, status='planned')
    else:
        if len(before['path']) == 1:
            raise ValueError('Already at root')
        dest = before['path'][-2]
        note = take('result')
        park = args.pop('park', False)
        if type(park) is not bool:
            raise ValueError('park must be boolean')
        if park:
            op = 'PARK'
        frame.update(status='parked' if park else 'done', result=note)
        if 'parent_next' in args:
            dest['resume_at'] = take('parent_next')
        if 'delivered' in args and not park:
            uri = take('delivered')
            artifact = one(db['artifacts'], frame_id=frame['id'], target_uri=uri, status='planned')
            if not (Path(before['project']['root_uri']) / uri).is_file():
                raise ValueError('Missing deliverable')
            artifact.update(actual_uri=uri, version_ref=take('version'), status='delivered')
    if args:
        raise ValueError(f'Unexpected fields {list(args)}')
    stack.update(head_frame_id=dest['id'], revision=stack['revision'] + 1)
    add('checkpoints', stack_id=sid, frame_id=dest['id'], revision=stack['revision'],
        event=op.lower(), name=name, summary=note, next_action=dest['resume_at'])
    return view(db, stack, True)


def checked_stack(db, base, key):
    stack = one(db['stacks'], key=key)
    project = one(db['projects'], id=stack['project_id'])
    if Path(project['root_uri']).resolve() != base:
        raise ValueError('Registered root does not match project root_uri')
    return db, stack


def run(store, request):
    args = request.copy()
    op = args.pop('op').upper()
    key = args.pop('key', '').strip().upper()
    write = op not in ('STACK', 'RESUME')
    if write and getattr(store, 'version', 1) == 2:
        raise ValueError('Legacy writes retired. Run collab status and use Collab 1.0 commands.')
    if write and op not in ('NEW', 'CLAIM', 'HANDOFF', 'RELEASE', 'CALL', 'RETURN', 'CLOSE_PARKED', 'CHECKPOINT'):
        raise ValueError('Invalid operation')
    with store.transaction(write) as transaction:
        return navigate(transaction, op, key, args)


def navigate(store, op, key, args):
    registry = store.registry()
    owners = store.owners()
    chat = chat_id()
    current = next((k for k, v in owners.items() if v['chat'] == chat), None)

    def access(name):
        if name not in owners:
            return 'available'
        return 'mine' if name == current else 'other'

    def state_for(name):
        return root_for(store.root, registry[name])

    if op == 'STACK' and not key and not args:
        stacks = []
        cache = {}
        for name in registry:
            try:
                base = state_for(name)
                if base not in cache:
                    cache[base] = store.load(base)
                stack = checked_stack(cache[base], base, name)[1]
                stacks.append(dict(stack, access=access(name), root=str(base)))
            except (OSError, KeyError, ValueError, TypeError) as error:
                stacks.append(dict(key=name, status='unavailable', error=str(error)))
        return stacks
    key = key or current
    if key not in registry:
        raise ValueError('Choose a registered stack or start a new one')
    if op == 'RELEASE':
        if not chat or key != current or args:
            raise ValueError('Only the controlling chat can release this stack')
        store.set_owner(key, None)
        return dict(key=key, access='available')
    base = state_for(key)
    if op in ('STACK', 'RESUME'):
        if args:
            raise ValueError('Unexpected read options')
        return dict(view(*checked_stack(store.load(base), base, key), op == 'RESUME'), access=access(key),
                    binding=owners.get(key, {}).get('binding'))
    if not chat:
        raise ValueError('Missing chat identity. Set a stable per-chat COLLAB_CHAT_ID')
    if current and (current != key or op == 'NEW'):
        raise ValueError(f'Release {current} explicitly before switching stacks')
    db, stack = checked_stack(store.load(base), base, key)
    if op in ('CALL', 'RETURN', 'CLOSE_PARKED', 'CHECKPOINT'):
        if current != key:
            raise ValueError('Claim this stack or request an explicit handoff first')
        result = change(db, stack, op, args)
        store.save_state(base, db)
        return result
    if op == 'NEW':
        new = args['new_key'].strip().upper()
        if not re.fullmatch('[A-Z][A-Z0-9_-]{0,63}', new) or new in registry or new in owners:
            raise ValueError('Choose a unique uppercase stack key')
        result = change(db, stack, op, args)
        registry[new] = registry[key]
        store.save_state(base, db, registry)
        key = new
    else:
        result = view(db, stack, True)
        if stack['status'] != 'active' or result['project']['status'] != 'active':
            raise ValueError('Inactive stack or project')
        if op == 'HANDOFF':
            expected = dict(binding=owners.get(key, {}).get('binding'),
                            revision=stack['revision'], head=stack['head_frame_id'])
            if access(key) != 'other' or args != expected:
                raise ValueError('Stale handoff. Read RESUME again')
        elif args or (op == 'CLAIM' and key in owners):
            raise ValueError('Invalid ownership change. Read RESUME first')
    store.set_owner(key, dict(chat=chat, binding=uuid.uuid4().hex))
    return dict(result, access='mine')

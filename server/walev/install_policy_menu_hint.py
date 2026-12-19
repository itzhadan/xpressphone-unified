"""Patch only PDF text callbacks in existing server modules; keep live code intact."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

TARGETS = {'policy_flow.py': ('_handle_policy_text', 'handle_policy_media'),
           'policy_access.py': ('handle_restricted_policy_message',)}


def updated(source, names):
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    insertions = []
    for name in names:
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
        if len(functions) != 1 or 'send_text' not in [a.arg for a in functions[0].args.args]:
            raise ValueError('Unexpected callback signature: ' + name)
        node = functions[0]
        segment = ast.get_source_segment(source, node)
        if 'send_text = with_menu_hint(send_text)' in segment:
            continue
        first = node.body[0]
        index = first.end_lineno if (isinstance(first, ast.Expr) and
                isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)) else first.lineno - 1
        insertions.append((index, '    from policy_menu_hint import with_menu_hint\n    send_text = with_menu_hint(send_text)\n'))
    for index, content in sorted(insertions, reverse=True):
        lines.insert(index, content)
    result = ''.join(lines)
    compile(result, '<policy-menu-hint>', 'exec')
    return result


def main():
    base = Path(sys.argv[1]).resolve()
    changes = {}
    for name, functions in TARGETS.items():
        if not (base/name).exists() and name == 'policy_access.py':
            continue
        before = (base/name).read_text()
        after = updated(before, functions)
        if before != after:
            changes[name] = (before, after)
    if not changes:
        print('ALREADY_INSTALLED')
        return
    backup = base/('policy_menu_hint_backup_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'))
    backup.mkdir()
    for name in changes:
        shutil.copy2(base/name, backup/name)
    hashes = {}
    for name, (before, after) in changes.items():
        temporary = base/(name + '.new')
        temporary.write_text(after)
        temporary.chmod((base/name).stat().st_mode & 0o777)
        temporary.replace(base/name)
        hashes[name] = hashlib.sha256(after.encode()).hexdigest()
    (base/'policy_menu_hint_deployment.json').write_text(json.dumps({'backup':str(backup),'files':hashes}))
    print('MENU_HINT_INSTALLED', sorted(changes), str(backup))


if __name__ == '__main__':
    main()

"""Add the literal / menu command to the existing live app without copying secrets.

Run on PythonAnywhere: python install_slash_menu.py /path/to/app.py
Only two command tuples change; existing cancellation and authorization stay intact.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from types import SimpleNamespace


def command_lists(source):
    tree = ast.parse(source)
    targets = []
    for name in ('webhook_receive', 'handle_text'):
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        matches = []
        for node in ast.walk(function):
            if isinstance(node, ast.Compare) and any(isinstance(op, ast.In) for op in node.ops):
                for candidate in node.comparators:
                    if isinstance(candidate, (ast.Tuple, ast.List)):
                        try:
                            values = ast.literal_eval(candidate)
                        except (ValueError, TypeError):
                            continue
                        if ('/start' in values and ('תפריט' in values or 'menu' in values)
                                and (name != 'webhook_receive' or 'בטל' in values)):
                            matches.append((candidate, values))
        if len(matches) != 1:
            raise ValueError('Unexpected command routing in ' + name)
        targets.append((name, function, *matches[0]))
    return targets


def updated(source):
    for name, function, node, values in command_lists(source):
        if '/' not in values:
            segment = ast.get_source_segment(source, node)
            if source.count(segment) != 1:
                raise ValueError('Ambiguous command tuple')
            source = source.replace(segment, repr(tuple(values) + ('/',)), 1)
    compile(source, 'app.py', 'exec')
    return source


def verify(source):
    targets = command_lists(source)
    assert all('/' in values for _, _, _, values in targets)
    webhook = targets[0][1]
    gate = next(n for n in ast.walk(webhook) if isinstance(n, ast.If)
                and any(isinstance(c, ast.Constant) and c.value == '/'
                        for c in ast.walk(n.test)))
    expression = compile(ast.Expression(gate.test), '<menu-gate>', 'eval')
    for body in ('/', ' / ', '/start', 'תפריט'):
        assert eval(expression, {'msg_type':'text','msg':{'text':{'body':body}}}) is True
    assert not eval(expression, {'msg_type':'text','msg':{'text':{'body':'/other'}}})
    calls = [n for n in ast.walk(gate) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert {'cancel_policy','cancel_admin','handle_text'} <= {n.func.id for n in calls}
    # Execute only extracted functions with synthetic state and stubbed sends.
    # No app import, credentials, real messages, or live sessions are used.
    tree = ast.parse(source)
    menu = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'show_main_menu')
    handler = targets[1][1]
    for admin in (False, True):
        for active in (False, True):
            sent = []; cleared = []
            env = {'re':re, 'BUSINESS_NAME':'TEST', 'sessions':{'test':{'step':'ai'}} if active else {},
                   'load_admin_invoice_session':lambda phone:None,
                   'is_admin_wa':lambda phone:admin,
                   'pdf_workflow':lambda:SimpleNamespace(cancel=lambda phone:cleared.append('pdf')),
                   'clear_admin_invoice_session':lambda phone:cleared.append('invoice'),
                   'set_persistent_ai_mode':lambda phone,value:cleared.append('ai'),
                   'clear_ai_memory':lambda phone:None, 'cancel_ai_requests':lambda phone:None,
                   'wa_send_text':lambda *args,**kw:None,
                   'wa_send_list':lambda *args,**kw:sent.append(kw),
                   'jsonify':lambda **kw:kw}
            exec(compile(ast.Module(body=[menu,handler],type_ignores=[]),'<menu-check>','exec'),env)
            assert env['handle_text']('test',' / ') == ({'ok':True},200)
            assert len(sent) == 1 and not env['sessions']
            assert ('menu:admin' in [row['id'] for row in sent[0]['rows']]) == admin
            assert {'pdf','invoice','ai'} <= set(cleared)
    return 'PASS: slash routing, cancellation, regular/admin menus, active/idle sessions'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('app', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    source = args.app.read_text()
    result = updated(source)
    print(verify(result))
    if args.check:
        return
    if source == result:
        print('ALREADY_INSTALLED')
        return
    backup = args.app.parent / ('slash_menu_backup_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'))
    backup.mkdir()
    shutil.copy2(args.app, backup / args.app.name)
    with tempfile.NamedTemporaryFile(mode='w',prefix='.slash_menu_',dir=args.app.parent,delete=False) as output:
        output.write(result)
        temporary = Path(output.name)
    temporary.chmod(args.app.stat().st_mode & 0o777)
    temporary.replace(args.app)
    record = {'backup':str(backup),'before':hashlib.sha256(source.encode()).hexdigest(),
              'after':hashlib.sha256(result.encode()).hexdigest()}
    (args.app.parent / 'slash_menu_deployment.json').write_text(json.dumps(record))
    print('INSTALLED', str(backup))


if __name__ == '__main__':
    main()

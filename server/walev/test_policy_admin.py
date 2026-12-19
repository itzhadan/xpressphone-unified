import sys, tempfile, json, time, os, concurrent.futures
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import policy_admin as a
import unittest

def run():
    old=a.BASE
    old_env=os.environ.pop('POLICY_USER_HASHES',None)
    try:
        with tempfile.TemporaryDirectory() as d:
            a.BASE=Path(d)
            messages=[]
            admins={'972500000001','972500000002'}
            def say(t,p='972500000001'):
                return a.handle_admin_text(p,t,lambda p,s: messages.append(s),lambda p:p in admins)
            assert not say('hello','972500000009')
            assert say('ניהול משתמשים','972500000009') and 'אין הרשאת' in messages[-1]
            assert not (a.BASE/'policy_users.json').exists()
            say('ניהול משתמשים');say('1');say('0501234567');say('12345678')
            assert not (a.BASE/'policy_users.json').exists()
            say('אשר')
            users=a.read_users();phone='972501234567';first=users[phone]
            assert '12345678' not in (a.BASE/'policy_admin.sqlite3').read_bytes().decode('latin1')
            assert (a.BASE/'policy_users.json').stat().st_mode & 0o777 == 0o600
            say('2');say('0501234567');say('abcdefgh');assert 'ספרות' in messages[-1]
            say('87654321');say('בטל');assert a.read_users()[phone]==first
            say('ניהול משתמשים');say('2');say(phone);say('87654321');say('אשר')
            assert a.read_users()[phone]!=first
            say('3');say(phone);say('אשר');assert phone not in a.read_users()
            say('1');say(phone);say('12345678');admins.remove('972500000001');say('אשר')
            assert phone not in a.read_users() and 'אין הרשאת' in messages[-1]
            admins.add('972500000001')
            say('ניהול משתמשים');say('1');say(phone)
            with a.db() as c:c.execute('UPDATE admin_state SET expires=0')
            say('12345678');assert 'זמן הפעולה' in messages[-1]
            say('ניהול משתמשים');say('1');say(phone);say('12345678')
            a.update_user(phone,'concurrent-change',None)
            say('אשר');assert a.read_users()[phone]=='concurrent-change' and 'השתנתה' in messages[-1]
            a.cancel_admin('972500000001');assert not say('אשר')
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda p:a.update_user(p,'hash',None),['972501111111','972502222222']))
            assert len(a.read_users())==3
            os.environ['POLICY_USER_HASHES']='{}'
            say('ניהול משתמשים');say('1');assert 'משתנה שרת' in messages[-1]
            os.environ.pop('POLICY_USER_HASHES')
            assert a.normalize_phone('+972 50-123-4567')==phone
            for invalid in ['bad','12','972501234567 OR 1=1']:
                try:a.normalize_phone(invalid)
                except ValueError:pass
                else:raise AssertionError('invalid accepted')
        print('PASS: admin-only access, add/reset/revoke, confirmation, cancellation, expiry, permission removal, no plaintext storage, atomic concurrent updates, stale-change protection, phone validation')
    finally:
        a.BASE=old
        if old_env is not None:os.environ['POLICY_USER_HASHES']=old_env
class AdminWorkflowTests(unittest.TestCase):
    def test_admin_access_and_user_lifecycle(self):
        run()


if __name__=='__main__':
    unittest.main()

"""Local console alternative to the bot's admin-only user management."""
import getpass
import sys
from policy_admin import normalize_phone, read_users, hash_code, update_user

phone = normalize_phone(sys.argv[1] if len(sys.argv) > 1 else input('WhatsApp number: '))
expected = read_users().get(phone)
code = getpass.getpass('Choose code (8 to 32 digits): ')
encoded = hash_code(code)
if code != getpass.getpass('Repeat code: '):
    raise SystemExit('Codes differ')
update_user(phone, encoded, expected)
print('SAVED', phone)

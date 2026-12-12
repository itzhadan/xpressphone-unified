"""Update only the wording of the PDF notice in the deployed renderer."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

OLD = 'תרגיל כיתתי - אינו אישור ביטוח ואינו בתוקף'
PREVIOUS = 'דוגמה לבדיקה בלבד — אינה אישור ביטוח'
NEW = 'דוגמה לבדיקה בלבד'


def main():
    path = Path(sys.argv[1]).resolve(strict=True)
    source = path.read_bytes()
    old, new = OLD.encode(), NEW.encode()
    if PREVIOUS.encode() in source:
        old = PREVIOUS.encode()
    if old not in source and source.count(new) == 1:
        print('Notice already updated')
        return
    if source.count(old) != 1 or new in source.replace(old, b'', 1):
        raise SystemExit('Unexpected notice; no changes made')
    updated = source.replace(old, new, 1)
    compile(updated, str(path), 'exec')
    backup = path.with_name(path.name + '.before-short-notice')
    with backup.open('xb') as handle:
        handle.write(source)
    shutil.copymode(path, backup)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(updated)
    try:
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    print('PDF notice wording updated')


if __name__ == '__main__':
    main()

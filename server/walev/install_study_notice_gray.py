"""Change only the study notice color; preserve its text, size and placement."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys


def main():
    path = Path(sys.argv[1]).resolve()
    source = path.read_text()
    old = 'c.setFillColorRGB(0.8, 0, 0)'
    new = 'c.setFillColorRGB(0.4, 0.4, 0.4)'
    notice = 'תרגיל כיתתי - אינו אישור ביטוח ואינו בתוקף'
    if notice not in source or 'c.setFont("HebrewFont", 13)' not in source:
        raise SystemExit('Unexpected study notice; no changes made')
    if source.count(old) != 1:
        raise SystemExit('Expected exactly one red study notice; no changes made')
    result = source.replace(old, new, 1)
    compile(result, str(path), 'exec')
    assert result.count(notice) == source.count(notice)
    backup = path.parent/('study_notice_gray_backup_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S'))
    backup.mkdir()
    shutil.copy2(path, backup/path.name)
    temporary = path.with_suffix('.py.new')
    temporary.write_text(result)
    temporary.chmod(path.stat().st_mode & 0o777)
    temporary.replace(path)
    (path.parent/'study_notice_gray_deployment.json').write_text(json.dumps({
        'backup':str(backup), 'before':hashlib.sha256(source.encode()).hexdigest(),
        'after':hashlib.sha256(result.encode()).hexdigest(), 'color':'#666666',
        'notice_preserved':True}))
    print('STUDY_NOTICE_MEDIUM_GRAY_INSTALLED',str(backup))


if __name__ == '__main__':
    main()

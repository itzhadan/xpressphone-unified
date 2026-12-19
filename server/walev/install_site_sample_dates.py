"""Install date and sample-notice changes in the uploaded website source."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile

EXPECTED = '2db0afb922eb426b9388708eb7783e6f9f62749924075021259225de5ceff229'
CHANGES = [(542, 542, ['    c.saveState()\n', '    c.translate(14.875, 0)\n', '    c.scale(0.95, 0.95)\n', '\n']), (548, 548, ['\n', '    # Fixed dates for the labelled test sample, over the original background.\n', '    for x, y, width, value in (\n', '        (66.6, 520.2, 51.5, "30/11/2027"),\n', '        (208.9, 520.2, 51.5, "01/12/2026"),\n', '        (72.5, 599.9, 51.5, "01/12/2026"),\n', '        (348.5, 317.4, 51.5, "01/12/2026"),\n', '    ):\n', '        c.setFillColorRGB(1, 1, 1)\n', '        c.rect(x-1.1, y-1.4, width, 12.0, fill=1, stroke=0)\n', '        c.setFont("HebrewFont", 8)\n', '        c.setFillColorRGB(0.4, 0.4, 0.4)\n', '        c.drawString(x, y, value)\n']), (578, 578, ['    c.setFillColorRGB(1, 1, 1)\n', '    c.restoreState()\n', '    c.setFillColorRGB(1, 1, 1)\n', '    c.rect(10, 806, 575, 25, fill=1, stroke=0)\n', '    c.setFillColorRGB(0.4, 0.4, 0.4)\n', '    c.setFont("HebrewFont", 13)\n', '    c.drawCentredString(298, 814, "דוגמה לבדיקה בלבד"[::-1])\n', '\n'])]


def main():
    path = Path(sys.argv[1]).resolve(strict=True)
    original = path.read_bytes()
    if hashlib.sha256(original).hexdigest() != EXPECTED:
        raise SystemExit("Source version differs; no changes made")
    lines = original.decode().splitlines(keepends=True)
    for start, end, replacement in reversed(CHANGES):
        lines[start:end] = replacement
    result = ''.join(lines).encode()
    compile(result, str(path), 'exec')
    backup = path.with_name(path.name + '.before-dates-' +
                            datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S'))
    shutil.copy2(path, backup)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(result)
    try:
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    print('Sample dates updated. Backup', backup)


if __name__ == '__main__':
    main()

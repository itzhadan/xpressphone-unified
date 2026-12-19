"""Find a wide blue license header even inside a chat screenshot or folded photo.

These are pixel transforms only; never generate or repair document characters.
"""
from PIL import Image, ImageFilter, ImageOps


def header_region(image):
    sample = image.convert('RGB')
    sample.thumbnail((720, 1400))
    w, h = sample.size
    if w < 100 or h < 100:
        return None
    hsv = sample.convert('HSV').load()
    rows = [[] for _ in range(h)]
    # Exclude green WhatsApp bubbles; retain darker blue/cyan printed headers.
    for y in range(h):
        rows[y] = [x for x in range(w) if 100 <= hsv[x,y][0] <= 160
                   and hsv[x,y][1] >= 65 and hsv[x,y][2] >= 45]
    height = max(8, round(w * .055))
    candidates = []
    for top in range(0, h-height+1, max(2, height//6)):
        columns = {}
        count = 0
        for row in rows[top:top+height]:
            for x in row:
                columns[x] = columns.get(x,0)+1
                count += 1
        if not columns:
            continue
        left, right = min(columns), max(columns)
        span = right-left+1
        if span < w*.4 or len(columns) < span*.65 or count < span*2:
            continue
        candidates.append((count,top,left,right))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    score,top,left,right = candidates[0]
    width = right-left+1
    # Distinct similarly strong bands can be separate licenses. Do not select one.
    if any(s > score*.85 and abs(t-top)>width*.65 for s,t,l,r in candidates[1:]):
        return None
    scale_x, scale_y = image.width/w, image.height/h
    box = (max(0,round((left-width*.04)*scale_x)),
           max(0,round((top-width*.17)*scale_y)),
           min(image.width,round((right+width*.04)*scale_x)),
           min(image.height,round((top+width*.53)*scale_y)))
    if box[2]-box[0] < 80 or box[3]-box[1] < 80:
        return None
    return image.crop(box)


def flatten_shadow(image):
    gray = ImageOps.grayscale(image)
    background = gray.filter(ImageFilter.GaussianBlur(max(12,gray.width*.035)))
    corrected = Image.new('L',gray.size)
    corrected.putdata([min(255,round(value*210/max(1,light)))
                       for value,light in zip(gray.getdata(),background.getdata())])
    return ImageOps.autocontrast(corrected, cutoff=.4).convert('RGB')


def read_folded_plate(image, directory, data):
    """Recover a plate only below a readable vehicle-number heading."""
    import os
    import re
    import subprocess
    from pathlib import Path

    header = header_region(image)
    if header is None:
        return None

    def read_cell(view, box, psm):
        crop = view.crop(tuple(round(fraction * size)
                               for fraction, size in zip(box, view.size * 2)))
        path = Path(directory) / 'folded-cell.png'
        crop.save(path)
        args = ['tesseract', str(path), 'stdout', '-l', 'heb+eng', '--psm', psm]
        if data.is_dir():
            args += ['--tessdata-dir', str(data)]
        try:
            result = subprocess.run(args, capture_output=True, check=True, timeout=5,
                                    env={**os.environ, 'OMP_THREAD_LIMIT': '1', 'OMP_NUM_THREADS': '1'})
        except (OSError, subprocess.SubprocessError):
            return ''
        return result.stdout.decode('utf-8', errors='replace')

    color = header.resize((1600, round(header.height * 1600 / header.width)), Image.Resampling.LANCZOS)
    label = read_cell(color, (.65, .24, .99, .30), '6')
    if not re.search(r'מספר\s+(?:ה)?רכב', label):
        return None
    plate_box = (.70, .30, .98, .35)
    pattern = r'(?<![\w-])\d{7,8}(?![\w-])'
    first = re.findall(pattern, read_cell(color, plate_box, '6'))
    if len(first) != 1:
        return None
    second = re.findall(pattern, read_cell(flatten_shadow(color), plate_box, '7'))
    return first[0] if first == second else None

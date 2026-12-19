"""Bounded local photo recovery. Transform pixels, never synthesize text."""
from collections import Counter
import math
import subprocess
import time
from PIL import Image, ImageEnhance


def header_tilt(image):
    """Estimate a shallow cyan table-header slope; reject weak/non-wide lines."""
    sample = image.copy()
    sample.thumbnail((480, 720))
    w, h = sample.size
    pixels = sample.convert('HSV').load()
    points = [(x, y) for y in range(max(1, int(h * .48))) for x in range(w)
              if 80 <= pixels[x, y][0] <= 145 and pixels[x, y][1] >= 45
              and pixels[x, y][2] >= 65]
    if len(points) < w:
        return None
    best = None
    for half_degrees in range(-24, 25):
        angle = half_degrees / 2
        slope = math.tan(math.radians(angle))
        counts = Counter(round((y - slope * x) / 3) for x, y in points)
        intercept, score = counts.most_common(1)[0]
        inliers = [(x, y) for x, y in points if abs(y - slope*x - intercept*3) <= 3]
        if not inliers or max(x for x, y in inliers) - min(x for x, y in inliers) < w*.60:
            continue
        if score < w*.65:
            continue
        if best is None or score > best[0]:
            best = (score, angle)
    return best[1] if best else None


def photo_variants(image):
    """Try ordinary rotations first, then measured deskew and faded-colour recovery."""
    views = [(angle, image.rotate(angle, expand=True, fillcolor='white'))
             for angle in (0, 90, 270, 180)]
    for angle, view in views:
        if angle:
            yield 'rotate-' + str(angle), view
    ranked = []
    for angle, view in views:
        tilt = header_tilt(view)
        if tilt is not None:
            ranked.append((angle, view, tilt))
    for angle, view, tilt in ranked:
        aligned = view.rotate(tilt, expand=True, resample=Image.Resampling.BICUBIC,
                              fillcolor='white') if abs(tilt) >= .5 else view
        if abs(tilt) >= .5:
            yield 'deskew-' + str(angle), aligned
        yield 'faded-colour-' + str(angle), ImageEnhance.Color(aligned).enhance(3)


def recover_form(image, directory, data, first, reader, seconds=35):
    """Do not mix fields from differently identified vehicles or overwrite conflicts."""
    if all(first.get(k) for k in ('license_number','chassis_number','policy_holder_name')):
        return first
    deadline = time.monotonic() + seconds
    best = dict(first)
    conflicts = set()
    for _, variant in photo_variants(image):
        if time.monotonic() >= deadline:
            break
        try:
            candidate = reader(variant, directory, data)
        except (OSError, subprocess.SubprocessError):
            continue
        if not candidate.get('license_number'):
            continue
        if best.get('license_number') and best['license_number'] != candidate['license_number']:
            continue
        if best.get('chassis_number') and candidate.get('chassis_number') and best['chassis_number'] != candidate['chassis_number']:
            continue
        if not best:
            best = dict(candidate)
        else:
            for key, value in candidate.items():
                if key in conflicts:
                    continue
                if best.get(key) and best[key] != value:
                    best.pop(key, None)
                    conflicts.add(key)
                elif value:
                    best[key] = value
        if all(best.get(k) for k in ('license_number','chassis_number','policy_holder_name')):
            break
    return best

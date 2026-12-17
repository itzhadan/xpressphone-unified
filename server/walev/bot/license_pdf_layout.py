"""Read labelled embedded PDF text, independent of fixed page coordinates."""
import re

VIN = re.compile(r'[A-HJ-NPR-Z0-9]{17}')
HEB = re.compile(r'[א-ת]')


def chassis(value):
    value = ''.join(value.upper().split())
    # Printed separators are allowed; missing or masked characters are not.
    if not re.fullmatch(r'[A-HJ-NPR-Z0-9]+(?:\*[A-HJ-NPR-Z0-9]+)*', value):
        return None
    value = value.replace('*', '')
    return value if VIN.fullmatch(value) else None


def identity(value):
    value = re.sub(r'[\s-]', '', value)
    if not re.fullmatch(r'\d{7,9}', value):
        return None
    value = value.zfill(9)
    products = [int(c) * (1 + i % 2) for i, c in enumerate(value)]
    return value if sum(n if n < 10 else n - 9 for n in products) % 10 == 0 else None


def parse_page(page, namespace):
    width, height = float(page.get('width')), float(page.get('height'))
    if width <= 0 or height <= 0:
        return {}
    words = []
    for node in page.findall('.//x:word', namespace):
        text = re.sub(r'[\u200e\u200f\u202a-\u202e]', '', node.text or '').strip()
        if text:
            words.append((*[float(node.get(k)) for k in ('xMin', 'yMin', 'xMax', 'yMax')], text))
    if len(words) > 10000:
        return {}
    # Direction is determined by captions, never by a person's name.
    labels = {'רישיון', 'רכב', 'בעלים', 'מען', 'שלדה', 'שילדה', 'לכביש', 'מספר', 'זהות', 'תוצר', 'נפח', 'משקל', 'כולל', 'סוג', 'דגם', 'כינוי', 'מסחרי'}
    logical = sum(w[4] in labels for w in words)
    visual = sum(w[4][::-1] in labels for w in words)
    reverse = visual > logical
    if reverse:
        words = [(*w[:4], w[4][::-1] if HEB.search(w[4]) else w[4]) for w in words]
    if not any(w[4] in ('רישיון', 'רשיון') for w in words) or not any(w[4] == 'רכב' for w in words):
        return {}

    def middle(w):
        return (w[1] + w[3]) / 2

    def left(label, limit=.5, stops=()):
        h = max(1, label[3] - label[1])
        candidates = [w for w in words if w[2] <= label[0] + h * .2
                      and label[0] - w[0] < width * limit
                      and abs(middle(w) - middle(label)) < h * .65]
        result, edge = [], label[0]
        for w in sorted(candidates, key=lambda w: w[0], reverse=True):
            if w[4] in stops or edge - w[2] > h * 4:
                break
            result.append(w)
            edge = w[0]
        return result

    def unique(values):
        values = {v for v in values if v}
        return next(iter(values)) if len(values) == 1 else None

    coupon_plates = {m[1] for w in words if (m := re.fullmatch(r'(\d{7,8})-\d{2}-\d', w[4]))}
    if len(coupon_plates) != 1:
        return {}
    plate = next(iter(coupon_plates))
    anchors = []
    for value in words:
        if value[4] != plate or value[1] > height * .3:
            continue
        h = value[3] - value[1]
        above = [w for w in words if 0 < value[1] - w[1] < h * 2.5
                 and abs((w[0]+w[2])/2 - (value[0]+value[2])/2) < width * .16]
        if any('רכב' in w[4] for w in above) and any('מספר' in w[4] for w in above):
            anchors.append(value)
    if len(anchors) != 1:
        return {}
    anchor = anchors[0]
    top = anchor[1]
    upper = [w for w in words if top < w[1] < top + height * .26]
    vins = []
    ids = []
    for label in upper:
        if label[4] in ('שלדה', 'שילדה'):
            row = left(label, .6, ('מספר', 'זהות', 'מען'))
            vins.append(chassis(''.join(w[4] for w in reversed(row))))
        if label[4] == 'זהות':
            row = left(label, .3, ('מספר',))
            ids.extend(identity(w[4]) for w in row)
    vin, ident = unique(vins), unique(ids)
    # A plate alone cannot unlock personal fields.
    if not vin or not ident:
        return {}
    result = {'license_number': plate, 'chassis_number': vin, 'id_number': ident}
    candidates = {}

    def add(key, value):
        if value:
            candidates.setdefault(key, []).append(value)

    for label in upper:
        if label[4] == 'בעלים':
            row = left(label, .45, ('זהות', 'מספר'))
            name = ' '.join(w[4] for w in row)
            # Require the same printed owner on the coupon.
            lower = [w for w in words if w[1] > top + height * .45]
            if 2 <= len(row) <= 6 and re.fullmatch(r"[א-ת\s\-׳״'\"]{3,100}", name):
                for first in lower:
                    if first[4] != row[0][4]:
                        continue
                    repeated = [first] + left(first, .4, ('הרכב', 'בעל'))
                    if ' '.join(w[4] for w in repeated) == name:
                        add('policy_holder_name', name)
        if label[4] in ('מען', 'כתובת'):
            address = ' '.join(w[4] for w in left(label, .75, ('זהות', 'מספר', 'בעלים')))
            postal = re.search(r'(\d{5}(?:\d{2})?)$', address)
            if HEB.search(address) and len(address) <= 100 and postal and any(w[4] == postal[1] and w[1] > top + height * .45 for w in words):
                add('policy_holder_address', address)
        for caption, key, pattern in [('נפח', 'engine_capacity', r'\d{2,5}'),
                                      ('כולל', 'vehicle_weight', r'\d{3,6}'),
                                      ('לכביש', 'registration_date', r'(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}')]:
            if label[4] == caption:
                row = left(label, .3)
                if row and re.fullmatch(pattern, row[0][4]):
                    add(key, row[0][4])
    categories = [w for w in words if re.fullmatch(r'[LMNTO][1-9][A-Z]?', w[4])
                  and abs(middle(w)-middle(anchor)) < (anchor[3]-anchor[1])*.8 and w[0] < anchor[0]]
    if len(categories) == 1:
        category = categories[0]
        add('vehicle_type_category', category[4])
        row = left(category, .25, ('בתוקף', 'עד'))
        kind = ' '.join(w[4] for w in row)
        if kind and all(HEB.search(w[4]) for w in row):
            add('vehicle_type', kind)
    makers, models = [], []
    for label in words:
        if label[1] < top + height * .25:
            continue
        if label[4] == 'תוצר':
            maker = ' '.join(w[4] for w in left(label, .3, ('דגם', 'מרכב')))
            if HEB.search(maker):
                makers.append(maker)
        if label[4] in ('מסחרי', 'מסחר'):
            row = left(label, .4, ('גימור', 'רמת', 'קבוצת'))
            # Some extractors split the caption כינוי מסחרי.
            row = [w for w in row if w[4] != 'כינוי']
            model = ' '.join(w[4] for w in sorted(row, key=lambda w: w[0]))
            if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9\s./-]{0,30}', model):
                models.append(model)
    maker, model = unique(makers), unique(models)
    if maker and model:
        add('manufacturer_model', maker + ' ' + model)
    for key, values in candidates.items():
        value = unique(values)
        if value:
            result[key] = value
    return result

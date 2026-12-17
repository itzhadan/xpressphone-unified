"""Read text from supported digital vehicle-license PDFs locally with Poppler."""
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import copy
import logging
from pathlib import Path
from license_pdf_layout import chassis, parse_page

NS = {'x': 'http://www.w3.org/1999/xhtml'}
HEBREW = re.compile(r'[\u05d0-\u05ea]')


def _parse_fixed_words(xml):
    root = ET.fromstring(xml)
    page = root.find('.//x:page', NS)
    if page is None:
        return {}
    width, height = float(page.get('width')), float(page.get('height'))
    if not (590 <= width <= 600 and 835 <= height <= 850):
        return {}
    words = []
    for node in page.findall('.//x:word', NS):
        text = re.sub(r'[\u200e\u200f\u202a-\u202e]', '', node.text or '').strip()
        if text:
            words.append((float(node.get('xMin')), float(node.get('yMin')),
                          float(node.get('xMax')), float(node.get('yMax')), text))

    def cell(box, rtl=False, reverse_hebrew=False):
        x0,y0,x1,y1 = box
        selected = [w for w in words if x0 <= (w[0]+w[2])/2 <= x1 and y0 <= (w[1]+w[3])/2 <= y1]
        selected.sort(key=lambda w: (-w[0] if rtl else w[0]))
        return ' '.join(w[4][::-1] if reverse_hebrew and HEBREW.search(w[4]) else w[4] for w in selected)

    # Recognize this layout before reading owner data. A single free-standing
    # number in an unrelated PDF is not a vehicle-license identity.
    plate = cell((475,60,550,74))
    vin = chassis(cell((145,120,285,136)))
    if not re.fullmatch(r'\d{7,8}', plate) or not vin:
        return {}
    coupons = [w[4] for w in words if 640 < w[1] < 700 and re.fullmatch(r'\d{7,8}-\d{2}-\d', w[4])]
    if not coupons or any(value.rsplit('-',2)[0] != plate for value in coupons):
        return {}
    date = cell((385,121,440,136))
    if not re.fullmatch(r'(0?[1-9]|1[0-2])/(19|20)\d{2}', date):
        return {}
    result = {'license_number':plate, 'chassis_number':vin, 'registration_date':date}

    # Poppler's bbox output may preserve visual Hebrew glyph order. Determine
    # direction from the printed registration-date caption, not owner guesses.
    caption = cell((438,121,525,136))
    reverse = 'שיבכל' in caption and 'דעומ' in caption
    logical = 'לכביש' in caption and 'מועד' in caption
    if reverse or logical:
        name = cell((325,73,552,86),rtl=True,reverse_hebrew=reverse)
        repeated_name = cell((300,670,400,686),rtl=True,reverse_hebrew=reverse)
        if name == repeated_name and 2 <= len(name.split()) <= 6 and re.fullmatch(r'[\u05d0-\u05ea\s\-׳״\'\"]{3,100}', name):
            result['policy_holder_name'] = name
        address = cell((260,85,552,98),rtl=True,reverse_hebrew=reverse)
        postal = cell((255,697,300,713))
        if HEBREW.search(address) and re.fullmatch(r'\d{5}(?:\d{2})?',postal) and address.endswith(' '+postal) and len(address)<=100:
            result['policy_holder_address'] = address
        maker = cell((470,325,530,341),rtl=True,reverse_hebrew=reverse)
        model = cell((470,342,525,358))
        if HEBREW.search(maker) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9\s./-]{0,30}',model):
            result['manufacturer_model'] = maker+' '+model
        kind = cell((320,60,385,75),rtl=True,reverse_hebrew=reverse)
        if HEBREW.search(kind) and len(kind)<=50:
            result['vehicle_type'] = kind
    ident = re.sub(r'[\s-]','',cell((170,73,250,89)))
    if re.fullmatch(r'\d{7,9}',ident):
        ident=ident.zfill(9)
        products=[int(c)*(1+i%2) for i,c in enumerate(ident)]
        if sum(n if n<10 else n-9 for n in products)%10 == 0:
            result['id_number'] = ident
    engine = cell((390,145,430,161))
    weight = cell((500,181,542,195))
    category = cell((385,60,410,75))
    if re.fullmatch(r'\d{2,5}',engine):
        result['engine_capacity'] = engine
    if re.fullmatch(r'\d{2,6}',weight):
        result['vehicle_weight'] = weight
    if re.fullmatch(r'[LMN][1-9][A-Z]?',category):
        result['vehicle_type_category'] = category
    return result


def parse_license_words(xml):
    """Use printed captions, with the established grid as a checked fallback."""
    root = ET.fromstring(xml)
    pages = root.findall('.//x:page', NS)
    if len(pages) > 3:
        return {}
    results = []
    for page in pages:
        semantic = parse_page(page, NS)
        width, height = float(page.get('width')), float(page.get('height'))
        fixed = {}
        if width > 0 and height > 0 and .69 <= width / height <= .72:
            normal = copy.deepcopy(page)
            normal.set('width', '595')
            normal.set('height', '842')
            for node in normal.findall('.//x:word', NS):
                for attr in ('xMin', 'xMax'):
                    node.set(attr, str(float(node.get(attr)) * 595 / width))
                for attr in ('yMin', 'yMax'):
                    node.set(attr, str(float(node.get(attr)) * 842 / height))
            wrapper = ET.Element('{%s}html' % NS['x'])
            wrapper.append(normal)
            fixed = _parse_fixed_words(ET.tostring(wrapper))
        if semantic and fixed:
            if any(semantic.get(k) != fixed.get(k) for k in ('license_number', 'chassis_number', 'id_number') if semantic.get(k) and fixed.get(k)):
                return {}
            combined = dict(fixed)
            for key, value in semantic.items():
                if combined.get(key) and combined[key] != value:
                    combined.pop(key, None)
                else:
                    combined[key] = value
            results.append(combined)
        elif semantic or fixed:
            results.append(semantic or fixed)
    if not results:
        return {}
    if len({r['license_number'] for r in results}) != 1:
        return {}
    # Repeated pages must agree. Conflicting values remain for manual review.
    keys = set().union(*(r.keys() for r in results))
    fields = {}
    for key in keys:
        values = {r[key] for r in results if r.get(key)}
        if len(values) == 1:
            fields[key] = values.pop()
        elif key in ('chassis_number', 'id_number'):
            return {}
    logging.warning('LICENSE_PDF_TEXT fields=%s', ','.join(sorted(fields)))
    return fields


def read_pdf_license(raw):
    """Return supported embedded-text fields, or {} to use the existing OCR."""
    try:
        with tempfile.TemporaryDirectory(prefix='vehicle-text-',ignore_cleanup_errors=True) as directory:
            path = Path(directory)/'input.pdf'
            path.write_bytes(raw)
            response = subprocess.run(['pdftotext','-f','1','-l','3','-bbox-layout',str(path),'-'],
                                      capture_output=True,check=True,timeout=20)
            if len(response.stdout)>2_000_000:
                return {}
            return parse_license_words(response.stdout)
    except (OSError,subprocess.SubprocessError,ET.ParseError,ValueError,TypeError):
        return {}

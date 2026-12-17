"""Local OCR followed by explicitly enabled server-side backup readers."""
import base64
import io
import csv
import time
import os
from pathlib import Path
import re
import subprocess
import tempfile
import logging

CORE_FIELDS = ('license_number', 'chassis_number', 'policy_holder_name', 'id_number')

def _spatial_recovery(image, directory, data, form):
    """Retry sampled text at different resolutions, retaining verified fields."""
    from license_sparse import read_sparse
    deadline = time.monotonic() + 60
    rejected = set()
    for scale in (1, .85, .75):
        if all(form.get(key) for key in CORE_FIELDS):
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        view = image if scale == 1 else image.resize(
            (round(image.width * scale), round(image.height * scale)))
        try:
            sparse = read_sparse(view, directory, data, first=form,
                                 seconds=min(25, remaining))
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            logging.warning('LICENSE_LOCAL_STAGE stage=spatial scale=%s error=%s',
                            scale, type(exc).__name__)
            continue
        logging.warning('LICENSE_LOCAL_STAGE stage=spatial scale=%s fields=%s',
                        scale, ','.join(sorted(k for k in sparse if k in LABELS)))
        if not sparse.get('license_number'):
            continue
        if any(form.get(k) and sparse.get(k) and form[k] != sparse[k]
               for k in ('license_number', 'chassis_number', 'id_number')):
            continue
        for key, value in sparse.items():
            if key in rejected:
                continue
            if key in form and form[key] != value:
                form.pop(key, None)
                rejected.add(key)
            else:
                form[key] = value
    return form

LABELS = {
 'license_number': ['מספר רישוי', 'מספר הרכב', 'מספר רכב'],
 'policy_holder_name': ['שם הבעלים', 'בעל הרכב', 'שם בעל הרכב'],
 'id_number': ['מספר זהות', 'תעודת זהות', 'ת.ז.'],
 'policy_holder_address': ['כתובת הבעלים', 'מען הבעלים', 'כתובת', 'מען'],
 'chassis_number': ['מספר שלדה', 'מספר שילדה'],
 'vehicle_type': ['סוג הרכב', 'סוג רכב'],
 'manufacturer_model': ['יצרן ודגם', 'תוצר ודגם'],
 'engine_capacity': ['נפח מנוע'], 'vehicle_weight': ['משקל כולל', 'משקל הרכב'],
 'registration_date': ['תאריך רישום ראשון', 'מועד עלייה לכביש', 'תאריך עליה לכביש', 'תאריך עלייה לכביש'],
 'vehicle_type_category': ['סיווג הרכב', 'קטגוריית רכב'],
}

def clean(value):
    return re.sub(r'\s+', ' ', re.sub(r'[\u200e\u200f\u202a-\u202e]', '', value)).strip(' :|-')[:100]

def extract_fields(text):
    """Only explicitly labelled values; multiple conflicting values are omitted."""
    lines = [clean(x) for x in text.splitlines() if clean(x)]
    found = {}
    for key, labels in LABELS.items():
        values = set()
        for line in lines:
            for label in labels:
                match = re.search(re.escape(label) + r'\s*[:\-]?\s*(.+)$', line)
                if not match:
                    continue
                value = clean(match.group(1))
                # Multi-column lines are ambiguous, so require manual completion.
                if any(other in value for aliases in LABELS.values() for other in aliases):
                    continue
                if key == 'license_number':
                    value = re.sub(r'[ -]', '', value)
                    if not re.fullmatch(r'\d{7,8}', value): continue
                elif key == 'id_number':
                    value = re.sub(r'[ -]', '', value)
                    if not re.fullmatch(r'\d{9}', value): continue
                    total = sum((n if n < 10 else n-9) for n in (int(c)*(1+i%2) for i,c in enumerate(value)))
                    if total % 10: continue
                elif key == 'chassis_number':
                    value = value.upper().replace(' ', '')
                    if not re.fullmatch(r'[A-HJ-NPR-Z0-9]{17}', value): continue
                elif key in ('engine_capacity', 'vehicle_weight'):
                    value = re.sub(r'[,\s]', '', value)
                    if not re.fullmatch(r'\d{2,6}', value): continue
                elif key == 'registration_date':
                    if not re.fullmatch(r'\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}[./-]\d{4}', value): continue
                if value: values.add(value)
        if len(values) == 1: found[key] = values.pop()
    return found

def read_license(encoded):
    # Validate before either reader so invalid/oversized input cannot be sent.
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > 5*1024*1024:
        raise ValueError('Image too large')
    try:
        local = _read_local_license(encoded)
    except Exception as exc:
        logging.warning('LICENSE_LOCAL_FAILURE type=%s', type(exc).__name__)
        local = {}
    trusted={k:local[k] for k in local.get('_verified_local_fields',[]) if k in ('policy_holder_address','manufacturer_model') and local.get(k)}
    identity={k:local.get(k) for k in CORE_FIELDS if k!='policy_holder_name'}
    if len(trusted)==2 and all(local.get(k) for k in LABELS if k!='vehicle_weight'):
        local.pop('_verified_local_fields',None)
        return local
    try:
        from license_vision import augment
        local = augment(encoded, local)
    except Exception as exc:
        # Never expose provider bodies, keys or extracted data in diagnostics.
        logging.warning('LICENSE_VISION_FAILURE type=%s', type(exc).__name__)
    try:
        from license_backup import augment as backup
        local = backup(encoded, local)
    except Exception as exc:
        logging.warning('LICENSE_BACKUP_FAILURE type=%s', type(exc).__name__)
    try:
        from license_google import augment as google
        local = google(encoded, local)
    except Exception as exc:
        logging.warning('LICENSE_GOOGLE_FAILURE type=%s', type(exc).__name__)
    if identity.get('license_number') and local.get('license_number')==identity['license_number'] and not any(identity.get(k) and local.get(k) and identity[k]!=local[k] for k in identity):
        retained=[k for k,v in trusted.items() if local.get(k)!=v]
        local.update(trusted)
        if retained:logging.warning('LICENSE_VERIFIED_RETAINED fields=%s',','.join(sorted(retained)))
    local.pop('_verified_local_fields',None)
    return local


def _merge_pdf_fields(digital, scanned):
    """Embedded validated text survives raster failure and is never mixed across vehicles."""
    if not digital:
        return scanned
    if not scanned.get('license_number') or any(digital.get(k) and scanned.get(k) and digital[k]!=scanned[k]
            for k in ('license_number','chassis_number','id_number')):
        return dict(digital)
    result={**scanned,**digital}
    trusted={k for k in scanned.get('_verified_local_fields',[]) if k in ('policy_holder_address','manufacturer_model')}
    trusted.update(k for k in ('policy_holder_address','manufacturer_model') if digital.get(k))
    if trusted:result['_verified_local_fields']=sorted(trusted)
    return result


def _read_local_license(encoded):
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > 5*1024*1024: raise ValueError('Image too large')
    digital={}
    if raw.startswith(b'%PDF-'):
        from license_pdf import read_pdf_license
        digital=read_pdf_license(raw)
        if digital and all(digital.get(k) for k in LABELS if k!='vehicle_weight'):
            return {**digital,'_verified_local_fields':['policy_holder_address','manufacturer_model']}
        try:
            with tempfile.TemporaryDirectory(prefix='vehicle-pdf-',ignore_cleanup_errors=True) as directory:
                pdf=Path(directory)/'license.pdf';pdf.write_bytes(raw)
                output=Path(directory)/'page'
                subprocess.run(['pdftoppm','-f','1','-singlefile','-scale-to','2800','-png',str(pdf),str(output)],
                               capture_output=True,check=True,timeout=30)
                raw=output.with_suffix('.png').read_bytes()
        except (OSError,subprocess.SubprocessError,ValueError) as exc:
            if not digital:raise
            logging.warning('LICENSE_PDF_RASTER_FAILURE type=%s retained=%s',type(exc).__name__,','.join(sorted(digital)))
            return digital
    try:
        scanned=_read_raster_license(raw)
    except (OSError,subprocess.SubprocessError,ValueError) as exc:
        if not digital:raise
        logging.warning('LICENSE_PDF_RASTER_FAILURE type=%s retained=%s',type(exc).__name__,','.join(sorted(digital)))
        return digital
    return _merge_pdf_fields(digital,scanned)


def _read_raster_license(raw):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 20_000_000
    with Image.open(io.BytesIO(raw)) as original:
        if original.width*original.height > 20_000_000: raise ValueError('Image too large')
        source_image = ImageOps.exif_transpose(original).convert('RGB')
        image = source_image.copy()
        image.thumbnail((2800, 2800))
        if max(image.size) < 1200:
            ratio = min(2, 1600/max(image.size))
            image = image.resize((int(image.width*ratio),int(image.height*ratio)))
        with tempfile.TemporaryDirectory(prefix='vehicle-license-', ignore_cleanup_errors=True) as directory:
            from israeli_license import read_form
            data = Path(__file__).with_name('tessdata')
            logging.warning('LICENSE_LOCAL_INPUT bytes=%s width=%s height=%s',
                            len(raw), image.width, image.height)
            try:
                form = read_form(image,directory,data)
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                # A failed primary engine must not prevent the independent
                # spatial engine from trying the same validated image.
                logging.warning('LICENSE_LOCAL_STAGE stage=primary error=%s',type(exc).__name__)
                form = {}
            if not all(form.get(k) for k in ('license_number','chassis_number','policy_holder_name','id_number')):
                # Spatial word detection handles rotated/faded photos without
                # depending on a single fixed table crop. It remains local.
                form = _spatial_recovery(image,directory,data,form)
            from license_details import FIELDS as DETAIL_FIELDS
            if not all(form.get(k) for k in CORE_FIELDS+DETAIL_FIELDS):
                from license_neural import read_neural
                form = read_neural(source_image,directory,data,form)
            if not all(form.get(k) for k in ('license_number','chassis_number','policy_holder_name')):
                from license_preprocess import recover_form
                try:
                    form = recover_form(image,directory,data,form,read_form)
                except (OSError, subprocess.SubprocessError, ValueError) as exc:
                    logging.warning('LICENSE_LOCAL_STAGE stage=photo error=%s',type(exc).__name__)
            if form.get('license_number'):
                return form
            file = Path(directory)/'input.png'
            image.save(file)
            args = ['tesseract',str(file),'stdout','-l','heb+eng','--psm','6','-c','tessedit_create_tsv=1']
            data = Path(__file__).with_name('tessdata')
            if data.is_dir(): args += ['--tessdata-dir',str(data)]
            result = subprocess.run(args, capture_output=True, timeout=60, check=True, env={**os.environ, 'OMP_THREAD_LIMIT':'1', 'OMP_NUM_THREADS':'1'})
            rows=list(csv.DictReader(io.StringIO(result.stdout.decode('utf-8',errors='replace')), delimiter='\t'))
            lines={}
            deadline=time.monotonic()+60
            for row in rows:
                value=(row.get('text') or '').strip()
                if row.get('level')!='5' or not value: continue
                key=tuple(row[x] for x in ('block_num','par_num','line_num'))
                if float(row['conf']) < 70:
                    lines.setdefault(key,[]).append(None)
                    continue
                if re.fullmatch(r'[0-9-]{7,11}',value):
                    # Read long numeric identifiers twice using a separate English
                    # digit-only crop; otherwise leave the field for review.
                    x,y,w,h=(int(row[k]) for k in ('left','top','width','height'))
                    crop=image.crop((max(0,x-10),max(0,y-10),min(image.width,x+w+10),min(image.height,y+h+10)))
                    crop=crop.resize((crop.width*3,crop.height*3))
                    number=Path(directory)/'number.png';crop.save(number)
                    reads=[]
                    for psm in ('7','8'):
                        if time.monotonic()>deadline: break
                        digit_args=['tesseract',str(number),'stdout','-l','eng','--psm',psm,'-c','tessedit_char_whitelist=0123456789']
                        if data.is_dir(): digit_args += ['--tessdata-dir',str(data)]
                        response=subprocess.run(digit_args,capture_output=True,timeout=30,check=True,env={**os.environ, 'OMP_THREAD_LIMIT':'1', 'OMP_NUM_THREADS':'1'})
                        reads.append(response.stdout.decode().strip())
                    value=reads[0] if len(reads)==2 and reads[0]==reads[1] and re.fullmatch(r'\d{7,9}',reads[0]) else None
                lines.setdefault(key,[]).append(value)
            text='\n'.join(' '.join(words) for words in lines.values() if words and None not in words)
            generic=extract_fields(text)
            if not generic.get('license_number'):
                from license_photo import read_folded_plate
                plate = read_folded_plate(image, directory, data)
                if plate:
                    # Other unanchored fields may belong to a different document.
                    return {'license_number': plate}
    # Unanchored OCR text must not populate personal or model fields.
    return {k:v for k,v in generic.items() if k in ('license_number','chassis_number','id_number','engine_capacity','vehicle_weight','registration_date')}

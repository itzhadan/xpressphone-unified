"""Google readers share field validation and vehicle identity checks."""
import base64
import json
import logging
import os
from pathlib import Path

KEYS = ('license_number','policy_holder_name','id_number','policy_holder_address',
        'chassis_number','vehicle_type','manufacturer_model','engine_capacity',
        'vehicle_weight','registration_date','vehicle_type_category')

def settings():
    try:
        data=json.loads((Path(__file__).resolve().parent/'bot_secrets.json').read_text())
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}

def normalize(fields):
    from license_vision import normalized
    if not isinstance(fields,dict):
        return {}
    return {k:v for k in KEYS if (v:=normalized(k,fields.get(k)))}

def merge(local,extra):
    from license_neural import merge as checked_merge
    return checked_merge(local,normalize(extra))

def augment(encoded,local):
    if all(local.get(k) for k in KEYS):
        return local
    # Both readers receive the same bounded, correctly identified PNG, including
    # PDF raster fallback. No provider receives invalid/oversized input.
    from license_vision import image_bytes
    png=image_bytes(base64.b64decode(encoded,validate=True))
    content=base64.b64encode(png).decode()
    for module in ('license_docai','license_gemini'):
        if all(local.get(k) for k in KEYS):
            break
        try:
            reader=__import__(module,fromlist=['read'])
            extra=reader.read(content)
            local=merge(local,extra)
            logging.warning('LICENSE_GOOGLE_STAGE reader=%s fields=%s',module,','.join(sorted(extra)))
        except Exception as exc:
            # Bodies may contain document data or credentials; never log them.
            logging.warning('LICENSE_GOOGLE_STAGE reader=%s error=%s status=%s',
                            module,type(exc).__name__,getattr(exc,'code','none'))
    return local

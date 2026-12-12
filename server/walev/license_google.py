"""Google readers share field validation and vehicle identity checks."""
import base64
import json
import io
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

def merge(local,extra,prefer_agreed=False):
    from license_neural import merge as checked_merge
    extra=normalize(extra)
    result=checked_merge(local,extra)
    same=extra.get('license_number') and not any(local.get(k) and extra.get(k) and normalize({k:local[k]}).get(k)!=extra[k] for k in ('license_number','chassis_number','id_number'))
    if same:
        for key in ('policy_holder_address','manufacturer_model'):
            if key in local.get('_verified_local_fields',[]) and local.get(key):
                result[key]=local[key]
            elif prefer_agreed and extra.get(key):
                # Two agreeing Gemini reads can complete weak legacy crop data.
                # Independently verified local values above always retain priority.
                result[key]=extra[key]
    return result

def prepare(png):
    """Orient and isolate a detected license; retain original for other layouts."""
    from PIL import Image
    from israeli_license import stripe_crop
    with Image.open(io.BytesIO(png)) as source:
        image=source.convert('RGB')
    for angle in (0,90,270,180):
        view=image.rotate(angle,expand=True) if angle else image
        form=stripe_crop(view)
        if form is not None and form.height>form.width and form.width>=400:
            form.thumbnail((2400,3200))
            output=io.BytesIO();form.save(output,format='PNG')
            return output.getvalue()
    from license_frame import prepare as frame_prepare
    return frame_prepare(png)

def augment(encoded,local):
    if all(local.get(k) for k in KEYS):
        return local
    # Both readers receive the same bounded, correctly identified PNG, including
    # PDF raster fallback. No provider receives invalid/oversized input.
    from license_vision import image_bytes
    png=prepare(image_bytes(base64.b64decode(encoded,validate=True)))
    content=base64.b64encode(png).decode()
    for module in ('license_docai','license_gemini'):
        if all(local.get(k) for k in KEYS):
            break
        try:
            reader=__import__(module,fromlist=['read'])
            extra=reader.read(content)
            local=merge(local,extra,prefer_agreed=module=='license_gemini')
            logging.warning('LICENSE_GOOGLE_STAGE reader=%s fields=%s',module,','.join(sorted(extra)))
        except Exception as exc:
            # Bodies may contain document data or credentials; never log them.
            logging.warning('LICENSE_GOOGLE_STAGE reader=%s error=%s status=%s',
                            module,type(exc).__name__,getattr(exc,'code','none'))
    return local

"""Locate printed license cells using neural word boxes, then reread crops."""
import re
import logging
import subprocess
from PIL import ImageOps

FIELDS=('policy_holder_address','manufacturer_model','engine_capacity',
        'vehicle_weight','registration_date','vehicle_type_category','vehicle_type')

def _centre(word):
    x,y,r,b=word['bbox'];return (x+r)/2,(y+b)/2

def _left(words,label,limit,stops=()):
    x,y,r,b=label['bbox'];h=b-y;mid=(y+b)/2
    items=[w for w in words if 0<x-w['bbox'][0]<limit
           and abs(_centre(w)[1]-mid)<h*.8]
    selected=[];edge=x
    for word in sorted(items,key=lambda w:w['bbox'][0],reverse=True):
        gap_limit=max(h*5,limit*.15) if not selected else h*3
        if word['text'] in stops or edge-word['bbox'][2]>gap_limit:
            break
        selected.append(word);edge=word['bbox'][0]
    return selected

def _bounds(words):
    return (min(w['bbox'][0] for w in words)-5,min(w['bbox'][1] for w in words)-5,
            max(w['bbox'][2] for w in words)+5,max(w['bbox'][3] for w in words)+5)

def cells(words,width,plate):
    """Yield field/crop/expected pattern; never infer a missing printed value."""
    top=plate['bbox'][1]
    for label in words:
        text=label['text'];x,y,r,b=label['bbox'];h=b-y
        if text in ('מען','כתובת') and top<y<top+width*.12:
            row=_left(words,label,width*.4,('זהות','מספר','בעלים'))
            if len(row)>=3:
                yield 'policy_holder_address',_bounds(row),None,None
        numeric={
            'נפח':('engine_capacity',r'\d{2,5}'),
            'משקל כולל':('vehicle_weight',r'\d{3,6}'),
            'לכביש':('registration_date',r'\d{1,2}[/-]\d{4}')}
        if text in numeric and top<y<top+width*.4:
            key,pattern=numeric[text]
            matches=[w for w in words if re.fullmatch(pattern,w['text'])
                     and 0<x-w['bbox'][2]<width*.3
                     and abs(_centre(w)[1]-(y+b)/2)<h]
            if matches:
                value=max(matches,key=lambda w:w['bbox'][2])
                yield key,tuple(value['bbox']),pattern,value['text']
        if text=='תוצר' and y>top+width*.25:
            row=_left(words,label,width*.3,('דגם','מרכב','מנוע'))
            if row:
                yield '_make',_bounds(row),None,None
        if text in ('כינוי מסחר','כינוי מסחרי') and y>top+width*.25:
            row=_left(words,label,width*.3,('רמת','רמת גימור','קבוצת','קבוצת רישוי'))
            if row:
                yield '_model',_bounds(row),None,None
    categories=[w for w in words if re.fullmatch(r'[MLNTO][1-9]e?',w['text'])
                and abs(w['bbox'][1]-top)<width*.05 and w['bbox'][0]<plate['bbox'][0]]
    if len(categories)==1:
        value=categories[0]
        yield 'vehicle_type_category',tuple(value['bbox']),r'[MLNTO][1-9]e?',value['text']
        row=_left(words,value,width*.25,('בתוקף','עד','מספר'))
        if 1<=len(row)<=4 and all(re.fullmatch(r"[א-ת׳״'-]+",w['text']) for w in row):
            yield 'vehicle_type',_bounds(row),None,' '.join(w['text'] for w in row)

def clean_crop(text):
    # Table strokes outside the value are not letters. Do not repair, expand,
    # remove punctuation within, or otherwise change the printed value.
    return ' '.join(text.split()).strip(' |~=')

def coupon_address(image,words,plate,directory,data,header,deadline=None):
    """Prefer a repeated address only with same printed plate, street and postal."""
    from license_sparse import _ocr
    coupons=[w for w in words if re.fullmatch(re.escape(plate['text'])+r'-\d{2}-\d',w['text'])]
    if not header:return None
    for label in words:
        if label['text']!='בעל הרכב' or label['bbox'][1]<plate['bbox'][1]+image.width*.6:
            continue
        x,y,r,b=label['bbox']
        if not any(abs(w['bbox'][1]-y)<image.width*.12 for w in coupons):continue
        items=[w for w in words if x-image.width*.35<w['bbox'][0]<r
               and b<w['bbox'][1]<b+image.width*.12]
        rows=[]
        for word in sorted(items,key=lambda w:_centre(w)[1]):
            mid=_centre(word)[1]
            if not rows or abs(mid-rows[-1][0])>max(7,(word['bbox'][3]-word['bbox'][1])*.5):
                rows.append((mid,[word]))
            else:rows[-1][1].append(word)
        if len(rows)!=3:continue  # owner, street, city/postal; do not guess a layout
        box=_bounds(rows[1][1]+rows[2][1]);crop=ImageOps.autocontrast(image.crop(box).convert('L'))
        reads=[_ocr(crop.resize((crop.width*s,crop.height*s)),directory,data,psm='6',deadline=deadline) for s in (2,3)]
        values=[clean_crop(v) for v in reads]
        lines=[clean_crop(line) for line in reads[0].splitlines() if clean_crop(line)]
        if len(lines)!=2 or not values[0] or values[0]!=values[1]:continue
        postal=re.search(r'(\d{5}(?:\d{2})?)$',values[0])
        if postal and header.startswith(lines[0]) and header.endswith(postal[1]):
            return values[0]
    return None


def model_below_make(image,words,plate,directory,data,deadline=None):
    """Recover split/garbled model captions by rereading their printed image."""
    from license_sparse import _ocr
    for label in words:
        if label['text']!='תוצר' or label['bbox'][1]<plate['bbox'][1]+image.width*.25:continue
        x,y,r,b=label['bbox'];h=b-y
        box=(max(0,x-h*5),b+4,min(image.width,r+h*2),b+round(h*3.5))
        crop=ImageOps.autocontrast(image.crop(box).convert('L'))
        captions=[re.sub(r'[^א-ת ]','',clean_crop(_ocr(crop.resize((crop.width*s,crop.height*s)),directory,data,psm='11',deadline=deadline))).strip() for s in (3,4)]
        if captions!=['כינוי מסחרי','כינוי מסחרי']:continue
        row=_left(words,{'bbox':box},image.width*.2,('רמת','רמת גימור','קבוצת','קבוצת רישוי'))
        if not row:continue
        crop=ImageOps.autocontrast(image.crop(_bounds(row)).convert('L'))
        reads=[clean_crop(_ocr(crop.resize((crop.width*s,crop.height*s)),directory,data,psm='7',deadline=deadline)) for s in (2,3)]
        if reads[0]==reads[1] and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ./-]{1,50}',reads[0]):return reads[0]
    return None

def read_details(image,words,plate,directory,data,deadline=None,confirmed=None):
    from license_sparse import _ocr,_repeat
    found={}
    verified=[]
    rejected=set()
    priority={'policy_holder_address':0,'_make':1,'_model':2,'engine_capacity':3,
              'registration_date':4,'vehicle_type_category':5,'vehicle_weight':6,'vehicle_type':7}
    for key,box,pattern,expected in sorted(cells(words,image.width,plate),key=lambda v:priority[v[0]]):
        try:
            if pattern:
                value=_repeat(image,box,directory,data,re.compile(pattern),'eng',deadline=deadline)
                if value!=expected and (confirmed or {}).get(key)!=expected:
                    logging.warning('LICENSE_DETAIL_STAGE field=%s result=numeric_disagreement',key)
                    continue
                value=expected
            else:
                crop=ImageOps.autocontrast(image.crop(box).convert('L'))
                value=None
                for psm in ('7','13'):
                    reads=[clean_crop(_ocr(crop.resize((crop.width*scale,crop.height*scale)),
                                        directory,data,psm=psm,deadline=deadline)) for scale in (2,3)]
                    if reads[0] and reads[0]==reads[1] and len(reads[0])<=100:
                        value=reads[0];break
                if not value:
                    logging.warning('LICENSE_DETAIL_STAGE field=%s result=text_disagreement',key)
                    continue
            if key=='policy_holder_address' and (not re.search('[א-ת]',value) or not re.search(r'\d',value)):
                continue
            if key=='vehicle_type' and value!=expected:
                continue
            if key in rejected:
                continue
            if key in found and found[key]!=value:
                found.pop(key,None);rejected.add(key)
            else:
                found[key]=value
        except (OSError,subprocess.SubprocessError,ValueError):
            continue
    try:
        repeated=coupon_address(image,words,plate,directory,data,found.get('policy_holder_address'),deadline)
        if repeated:
            found['policy_holder_address']=repeated
            verified.append('policy_holder_address')
            logging.warning('LICENSE_DETAIL_STAGE field=policy_holder_address result=coupon_verified')
        if found.get('_make') and not found.get('_model'):
            model=model_below_make(image,words,plate,directory,data,deadline)
            if model:
                found['_model']=model
                logging.warning('LICENSE_DETAIL_STAGE field=manufacturer_model result=caption_reread_verified')
    except (OSError,subprocess.SubprocessError,ValueError):
        pass
    make=found.pop('_make',None);model=found.pop('_model',None)
    if make and model:
        found['manufacturer_model']=make+' '+model
        verified.append('manufacturer_model')
    if verified:found['_verified_local_fields']=verified
    return found

"""Locate printed license cells using neural word boxes, then reread crops."""
import re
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
        if word['text'] in stops or edge-word['bbox'][2]>h*3:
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

def read_details(image,words,plate,directory,data,deadline=None,confirmed=None):
    from license_sparse import _ocr,_repeat
    found={}
    rejected=set()
    priority={'policy_holder_address':0,'_make':1,'_model':2,'engine_capacity':3,
              'registration_date':4,'vehicle_type_category':5,'vehicle_weight':6,'vehicle_type':7}
    for key,box,pattern,expected in sorted(cells(words,image.width,plate),key=lambda v:priority[v[0]]):
        try:
            if pattern:
                value=_repeat(image,box,directory,data,re.compile(pattern),'eng',deadline=deadline)
                if value!=expected and (confirmed or {}).get(key)!=expected:
                    continue
                value=expected
            else:
                crop=ImageOps.autocontrast(image.crop(box).convert('L'))
                value=None
                for psm in ('7','13'):
                    reads=[' '.join(_ocr(crop.resize((crop.width*scale,crop.height*scale)),
                                        directory,data,psm=psm,deadline=deadline).split()) for scale in (1,2)]
                    if reads[0] and reads[0]==reads[1] and len(reads[0])<=100:
                        value=reads[0];break
                if not value:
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
    make=found.pop('_make',None);model=found.pop('_model',None)
    if make and model:
        found['manufacturer_model']=make+' '+model
    return found

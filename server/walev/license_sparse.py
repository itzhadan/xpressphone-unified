"""Recover identifiers from sparse photographed text without fixed cell positions.

Only a recognized license title plus a repeatedly read plate anchors
personal fields. Disagreements are omitted, never repaired by guessing digits.
"""
import csv
import io
import os
from pathlib import Path
import re
import subprocess
import time
from PIL import ImageOps

BIDI = re.compile(r'[\u200e\u200f\u202a-\u202e]')
VIN = re.compile(r'[A-HJ-NPR-Z0-9]{17}')

def _ocr(image, directory, data, psm='11', language='heb+eng', tsv=False, deadline=None, whitelist=None):
    file=Path(directory)/'sparse-photo.png'
    image.save(file)
    # The isolated runtime is optional and affects this reader only. Keep the
    # system OCR and existing readers untouched when the runtime is installed.
    runtime=Path(__file__).with_name('ocr_runtime')/'bin'/'tesseract'
    binary=str(runtime) if runtime.is_file() else 'tesseract'
    args=[binary,str(file),'stdout','-l',language,'--psm',psm]
    if data.is_dir():args+=['--tessdata-dir',str(data)]
    if whitelist:args+=['-c','tessedit_char_whitelist='+whitelist]
    # A custom tessdata folder may contain only trained models, without the
    # optional configs/tsv file. Set the output flag directly in both cases.
    if tsv:args+=['-c','tessedit_create_tsv=1']
    remaining=8 if deadline is None else min(8,deadline-time.monotonic())
    if remaining<=0:raise subprocess.TimeoutExpired('tesseract',0)
    result=subprocess.run(args,capture_output=True,check=True,timeout=remaining,
                          env={**os.environ,'OMP_THREAD_LIMIT':'1','OMP_NUM_THREADS':'1'})
    return BIDI.sub('',result.stdout.decode('utf8',errors='replace'))

def _words(image, directory, data, deadline=None):
    text=_ocr(image,directory,data,tsv=True,deadline=deadline)
    result=[]
    for row in csv.DictReader(io.StringIO(text),delimiter='\t',quoting=csv.QUOTE_NONE):
        if row.get('level')!='5' or not row.get('text','').strip():continue
        if float(row['conf'])<25:continue
        result.append(dict(conf=float(row['conf']),text=row['text'].strip(),x=int(row['left']),y=int(row['top']),
                           w=int(row['width']),h=int(row['height'])))
    return result

def _repeat(image, box, directory, data, expression, language='heb+eng', padding=5, deadline=None):
    left,top,right,bottom=box
    if right<=left or bottom<=top:return None
    crop=ImageOps.autocontrast(image.crop((max(0,left-padding),max(0,top-padding),
                                          min(image.width,right+padding),min(image.height,bottom+padding))).convert('L'))
    reads=[]
    for scale in (1,2):
        view=crop.resize((crop.width*scale,crop.height*scale))
        text=_ocr(view,directory,data,psm='7',language=language,deadline=deadline)
        reads.append(set(expression.findall(text.upper())))
    if len(reads[0])==1 and reads[0]==reads[1]:return next(iter(reads[0]))
    # Tight word bounds plus white margins exclude neighboring table rules.
    # Confirm at two scales; do not replace ambiguous glyphs such as 3/S.
    crop=ImageOps.autocontrast(image.crop((max(0,left-1),max(0,top-1),
                                          min(image.width,right+1),min(image.height,bottom+1))).convert('L'))
    crop=ImageOps.expand(crop,border=10,fill=255)
    reads=[]
    for scale in (2,3):
        text=_ocr(crop.resize((crop.width*scale,crop.height*scale)),directory,data,psm='7',language=language,deadline=deadline)
        reads.append(set(expression.findall(text.upper())))
    return next(iter(reads[0])) if len(reads[0])==1 and reads[0]==reads[1] else None

def _box(word):
    return word['x'],word['y'],word['x']+word['w'],word['y']+word['h']

def _valid_id(value):
    value=value.replace('-','').zfill(9)
    if not re.fullmatch(r'\d{9}',value):return None
    products=[int(c)*(1+i%2) for i,c in enumerate(value)]
    return value if sum(n if n<10 else n-9 for n in products)%10==0 else None

def read_sparse(image,directory,data,first=None,seconds=25):
    deadline=time.monotonic()+seconds
    best={}
    for angle in (0,90,270,180):
        if time.monotonic()>=deadline:break
        view=image.rotate(angle,expand=True,fillcolor='white') if angle else image
        grey=ImageOps.autocontrast(view.convert('L'))
        try:
            words=_words(grey,directory,data,deadline=deadline)
            titles=[w for w in words if w['conf']>=55 and re.fullmatch(r'ר[ישוי]+ון',w['text'])]
            pairs=[(a,b) for a in titles for b in words if b['text']=='רכב'
                   and abs(a['y']-b['y'])<max(a['h'],b['h'])*1.5
                   and 0<a['x']-b['x']<a['w']*3]
            if not pairs:continue
            title,_=max(pairs,key=lambda pair:pair[0]['w']*pair[0]['h'])
            plates=[w for w in words if re.fullmatch(r'\d{7,8}',w['text'])
                    and title['y']+title['h']<w['y']<title['y']+view.width*.14
                    and w['x']>title['x']]
            verified_plates={v for w in plates if (v:=_repeat(grey,_box(w),directory,data,re.compile(r'(?<!\d)\d{7,8}(?!\d)'),'eng',deadline=deadline))==w['text']}
            # A sparse pass can miss a value even when its printed column
            # caption is clear. Read only the cell immediately below it.
            if not verified_plates:
                labels=[w for w in words if w['text']=='רכב' and
                        title['y']+title['h']<w['y']<title['y']+view.width*.1 and w['x']>title['x']]
                for label in labels:
                    box=(label['x']-label['w'],label['y']+label['h'],
                         label['x']+4*label['w'],label['y']+3*label['h'])
                    value=_repeat(grey,box,directory,data,re.compile(r'(?<!\d)\d{7,8}(?!\d)'),'eng',padding=0,deadline=deadline)
                    if value:verified_plates.add(value)
            existing=(first or {}).get('license_number')
            if existing and verified_plates and verified_plates!={existing}:continue
            if len(verified_plates)!=1:continue
            fields={'license_number':verified_plates.pop()}
            best=fields
            vins=[w for w in words if VIN.fullmatch(w['text'].upper()) and title['y']<w['y']<title['y']+view.width*.35]
            verified_vins={v for w in vins if (v:=_repeat(grey,_box(w),directory,data,VIN,deadline=deadline))==w['text'].upper()}
            existing_vin=(first or {}).get('chassis_number')
            if len(verified_vins)==1 and (not existing_vin or verified_vins=={existing_vin}):
                fields['chassis_number']=verified_vins.pop()
            ids=[w for w in words if re.fullmatch(r'\d{7,8}-?\d',w['text']) and _valid_id(w['text'])
                 and title['y']<w['y']<title['y']+view.width*.2 and w['x']<title['x']]
            verified_ids={_valid_id(v) for w in ids if (v:=_repeat(grey,_box(w),directory,data,re.compile(r'(?<!\d)\d{7,8}-?\d(?!\d)'),'eng',deadline=deadline)) and _valid_id(v)}
            if len(verified_ids)==1:fields['id_number']=verified_ids.pop()
            owners=[w for w in words if w['text']=='בעלים' and title['y']<w['y']<title['y']+view.width*.2]
            names=set()
            for label in owners:
                line=[w for w in words if 0<label['x']-w['x']<view.width*.25
                      and abs((w['y']+w['h']/2)-(label['y']+label['h']/2))<label['h']*.75
                      and re.fullmatch(r'[א-ת׳״\'-]{2,}',w['text'])]
                # Follow the contiguous words immediately left of the caption;
                # a slanted neighboring category row must not enter the name.
                cluster=[];edge=label['x']
                for word in sorted(line,key=lambda w:w['x'],reverse=True):
                    if edge-(word['x']+word['w'])>max(label['h'],word['h'])*3:break
                    cluster.append(word);edge=word['x']
                line=cluster
                if not 2<=len(line)<=5:continue
                bounds=(min(w['x'] for w in line),min(w['y'] for w in line),
                        max(w['x']+w['w'] for w in line),max(w['y']+w['h'] for w in line))
                crop=grey.crop((bounds[0]-5,bounds[1]-5,bounds[2]+5,bounds[3]+5))
                reads=[]
                for scale in (1,2):
                    text=_ocr(crop.resize((crop.width*scale,crop.height*scale)),directory,data,psm='7',deadline=deadline)
                    reads.append(' '.join(text.split()))
                if reads[0]==reads[1] and re.fullmatch(r"[א-ת׳״'-]{2,}(?: [א-ת׳״'-]{2,}){1,4}",reads[0]):names.add(reads[0])
            if len(names)==1:fields['policy_holder_name']=names.pop()
            return fields
        except (OSError,subprocess.SubprocessError,ValueError):
            if best:return best
            continue
    return best

"""Optional local ONNX reader; no document is transmitted to a provider."""
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import time

CORE = ('license_number', 'chassis_number', 'id_number', 'policy_holder_name')
from license_details import FIELDS as DETAILS

def caption(text):
    """Collapse duplicated glyphs only in known captions, never field values."""
    value=text
    for _ in range(3):
        reduced=re.sub(r'(.{1,2})\1+',r'\1',value)
        if reduced==value:break
        value=reduced
    return value

def _plate_cells(words):
    numbers = [w for w in words if re.fullmatch(r'\d{6,8}', w['text'])]
    for label in words:
        if caption(label['text']) != 'רכב':
            continue
        x,y,right,bottom = label['bbox']
        h = bottom-y
        captions = [w for w in words if caption(w['text'])=='מספר'
                    and 0<w['bbox'][0]-x<h*8 and abs(w['bbox'][1]-y)<h]
        if not captions:
            continue
        for value in numbers:
            a,b,c,d = value['bbox']
            if y+h*.5<b<y+h*2 and x-h<a<right+h*6:
                yield value

def _names(words, top, width):
    for label in words:
        if label['text']!='בעלים' or not top<label['bbox'][1]<top+width*.15:
            continue
        x,y,right,bottom=label['bbox']; h=bottom-y
        cluster=[]; edge=x
        candidates=[w for w in words if re.fullmatch(r"[א-ת׳״'-]{2,}",w['text'])
                    and 0<x-w['bbox'][0]<width*.25
                    and abs((w['bbox'][1]+w['bbox'][3])/2-(y+bottom)/2)<h*.8]
        for word in sorted(candidates,key=lambda w:w['bbox'][0],reverse=True):
            if edge-word['bbox'][2]>h*3:
                break
            cluster.append(word); edge=word['bbox'][0]
        if not 2<=len(cluster)<=5:
            continue
        box=(min(w['bbox'][0] for w in cluster)-8,min(w['bbox'][1] for w in cluster)-8,
             max(w['bbox'][2] for w in cluster)+8,max(w['bbox'][3] for w in cluster)+8)
        yield ' '.join(w['text'] for w in cluster),box

def verified_fields(image, words, directory, data, confirmed_names=(), deadline=None, confirmed_values=None, reference=None):
    """Neural captions locate cells; separate Tesseract reads confirm values."""
    from license_sparse import _repeat, _ocr, _valid_id, VIN
    def confirm(word, pattern, language='eng'):
        try:
            return _repeat(image,word['bbox'],directory,data,pattern,language,deadline=deadline)
        except (OSError,subprocess.SubprocessError,ValueError):
            return None
    plates = {}
    for word in _plate_cells(words):
        value = confirm(word,re.compile(r'(?<!\d)\d{7,8}(?!\d)'))
        if len(word['text'])==6:
            # Detector boxes can clip the final digit. Re-read actual pixels in
            # the header cell twice; never append or infer a missing digit.
            a,b,c,d=word['bbox'];h=d-b
            box=(max(0,a-h*.3),max(0,b-h*.12),min(image.width,c+h*.72),min(image.height,d+h*.12))
            crop=image.crop(box).convert('L')
            reads=[]
            for scale in (2,3):
                try:
                    text=_ocr(crop.resize((crop.width*scale,crop.height*scale)),directory,data,psm='7',language='eng',deadline=deadline,whitelist='0123456789').strip()
                except (OSError,subprocess.SubprocessError,ValueError):text=''
                reads.append(text)
            value=reads[0] if reads[0]==reads[1] and re.fullmatch(r'\d{7,8}',reads[0]) else None

        if value == word['text'] or (value and len(word['text'])==6 and value.startswith(word['text'])):
            plates[value] = {**word,'text':value}
    if len(plates)!=1:
        logging.warning('LICENSE_NEURAL_ANCHOR result=unverified_or_ambiguous count=%s',len(plates))
        return {}
    plate, anchor = next(iter(plates.items()))
    fields = {'license_number':plate}
    top=anchor['bbox'][1]
    for key, pattern in (('chassis_number',VIN),
                         ('id_number',re.compile(r'(?<!\d)\d{7,8}-?\d(?!\d)'))):
        values=set()
        for word in words:
            text=word['text'].upper().replace(' ','')
            if not top<word['bbox'][1]<top+image.width*.45 or not pattern.fullmatch(text):
                continue
            if key=='id_number' and not _valid_id(text):
                continue
            value=confirm(word,pattern)
            if value==text:
                values.add(_valid_id(value) if key=='id_number' else value)
        if len(values)==1:
            fields[key]=values.pop()
    # A verified local VIN can anchor the same image only when both the plate
    # and checksum-validated owner ID independently agree with this reader.
    reference=reference or {}
    if (not fields.get('chassis_number') and fields.get('license_number')==reference.get('license_number')
            and fields.get('id_number') and fields['id_number']==reference.get('id_number')
            and VIN.fullmatch(reference.get('chassis_number',''))):
        fields['chassis_number']=reference['chassis_number']
    # Personal data requires both verified identifiers as well as the plate.
    if not all(fields.get(k) for k in ('chassis_number','id_number')):
        return fields
    names=set()
    for name,box in _names(words,top,image.width):
        if name in confirmed_names:
            names.add(name)
            continue
        crop=image.crop(box)
        # Prefer engine agreement. Otherwise require the word-model name to
        # agree with two additional cropped recognition passes in the worker.
        try:
            read=' '.join(_ocr(crop,directory,data,psm='7',deadline=deadline).split())
        except (OSError,subprocess.SubprocessError,ValueError):
            continue
        if read==name:
            names.add(name)
    if len(names)==1:
        fields['policy_holder_name']=names.pop()
    from license_details import read_details
    fields.update(read_details(image,words,anchor,directory,data,deadline=deadline,confirmed=confirmed_values))
    return fields

def merge(local, extra):
    if not extra.get('license_number'):
        return local
    if any(local.get(k) and extra.get(k) and local[k]!=extra[k]
           for k in ('license_number','chassis_number','id_number')):
        return local
    result=dict(local)
    for key in CORE+DETAILS:
        if not extra.get(key):
            continue
        if result.get(key) and result[key]!=extra[key]:
            if key=='manufacturer_model':
                old=set(re.findall(r'[א-תA-Z0-9]+',result[key].upper()))
                new=set(re.findall(r'[א-תA-Z0-9]+',extra[key].upper()))
                if old and old<=new:
                    result[key]=extra[key]
                    continue
                if new and new<=old:
                    continue
            if key=='vehicle_type' and extra[key].startswith(result[key]+' '):
                result[key]=extra[key]
                continue
            if key=='vehicle_type' and result[key].startswith(extra[key]+' '):
                continue
            result.pop(key,None)
        else:
            result[key]=extra[key]
    return result

def read_neural(image, directory, data, local, runtime=None, models=None):
    root=Path(__file__).resolve().parent
    runtime=Path(runtime) if runtime else root/'neural_runtime'/'bin'/'python'
    models=Path(models) if models else root/'neural_models'
    if not runtime.is_file() or not (models/'charset_v2f.txt').is_file():
        return local
    file=Path(directory)/'neural-input.png'; image.save(file)
    deadline=time.monotonic()+240
    try:
        run=subprocess.run([str(runtime),str(Path(__file__).resolve()),'--worker',str(file),str(models)],
                           capture_output=True,check=True,timeout=180,
                           env={**os.environ,'OMP_NUM_THREADS':'1','OMP_THREAD_LIMIT':'1',
                                'HF_HUB_OFFLINE':'1','HF_HUB_DISABLE_TELEMETRY':'1'})
        if len(run.stdout)>512*1024:
            raise ValueError('Reader output too large')
        result=json.loads(run.stdout)
        angle=result['angle']
        if angle not in (0,90,180,270) or not isinstance(result['words'],list):
            raise ValueError('Invalid reader output')
        view=image.rotate(angle,expand=True) if angle else image
        if len(result['words'])>3000:
            raise ValueError('Too many words')
        names=result.get('confirmed_names',[])
        if not isinstance(names,list) or len(names)>10 or any(not isinstance(v,str) or len(v)>100 for v in names):
            raise ValueError('Invalid name confirmations')
        values=result.get('confirmed_values',{})
        if not isinstance(values,dict) or any(k not in DETAILS or not isinstance(v,str) or len(v)>100 for k,v in values.items()):
            raise ValueError('Invalid value confirmations')
        for word in result['words']:
            if not isinstance(word['text'],str) or len(word['text'])>200:
                raise ValueError('Invalid word')
            a,b,c,d=word['bbox']
            if not 0<=a<c<=view.width or not 0<=b<d<=view.height:
                raise ValueError('Invalid word bounds')
        extra=verified_fields(view,result['words'],directory,data,names,deadline=deadline,confirmed_values=values,reference=local)
        logging.warning('LICENSE_LOCAL_STAGE stage=neural fields=%s',','.join(sorted(extra)))
        merged=merge(local,extra)
        # These flags originate in this process after coupon/crop verification,
        # never in model output. Preserve the directly verified printed values.
        verified=[k for k in extra.get('_verified_local_fields',[]) if k in ('policy_holder_address','manufacturer_model') and extra.get(k)]
        if verified and merged.get('license_number')==extra.get('license_number') and not any(local.get(k) and extra.get(k) and local[k]!=extra[k] for k in ('license_number','chassis_number','id_number')):
            for key in verified:merged[key]=extra[key]
            merged['_verified_local_fields']=verified
        return merged
    except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError,IndexError) as exc:
        logging.warning('LICENSE_LOCAL_STAGE stage=neural error=%s',type(exc).__name__)
        return local

def _worker(file, models):
    # Limit every model session, rather than spawning one thread per host core.
    import onnxruntime as ort
    original=ort.InferenceSession
    def session(*args,**kwargs):
        options=ort.SessionOptions(); options.intra_op_num_threads=1; options.inter_op_num_threads=1
        kwargs['sess_options']=options
        return original(*args,**kwargs)
    ort.InferenceSession=session
    from paddleocr_hebrew import HebrewOCR
    from PIL import Image
    import numpy as np
    ocr=HebrewOCR.word(models)
    image=Image.open(file).convert('RGB')
    angles=(90,270,0,180) if image.width>image.height else (0,180,90,270)
    for angle in angles:
        view=image.rotate(angle,expand=True) if angle else image
        result=ocr.read_array(np.asarray(view)[:,:,::-1].copy())
        words=result['words']
        cells=list(_plate_cells(words))
        if cells:
            confirmed=[]
            top=min(w['bbox'][1] for w in cells)
            for name,box in _names(words,top,view.width):
                crop=view.crop(box)
                crops=[np.asarray(crop)[:,:,::-1].copy(),
                       np.asarray(crop.resize((round(crop.width*1.25),round(crop.height*1.25))))[:,:,::-1].copy()]
                reads=[' '.join(t.split()) for t in ocr.rec.rec_crops(crops,mode='cascade')]
                if reads==[name,name]:
                    confirmed.append(name)
            from license_details import cells as detail_cells
            values={}
            for key,box,pattern,expected in detail_cells(words,view.width,cells[0]):
                if key!='vehicle_weight':
                    continue
                crop=view.crop(box)
                crops=[np.asarray(crop.resize((crop.width*s,crop.height*s)))[:,:,::-1].copy() for s in (1,2)]
                reads=[' '.join(t.split()) for t in ocr.rec.rec_crops(crops,mode='cascade')]
                if reads==[expected,expected]:
                    values[key]=expected
            return {'angle':angle,'words':words,'confirmed_names':confirmed,'confirmed_values':values}
    return {'angle':0,'words':[]}

if __name__=='__main__':
    if len(sys.argv)!=4 or sys.argv[1]!='--worker':
        raise SystemExit(2)
    json.dump(_worker(sys.argv[2],sys.argv[3]),sys.stdout,ensure_ascii=False)

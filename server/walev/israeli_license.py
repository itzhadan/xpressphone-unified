"""Read the labelled cells of the standard Israeli vehicle-license layout locally."""
import re
import os
import subprocess
from pathlib import Path
from PIL import Image, ImageOps


def stripe_crop(image):
    sample=image.copy();sample.thumbnail((750,1200));w,h=sample.size
    hsv=list(sample.convert('HSV').getdata())
    best=None
    for y in range(min(h,round(h*.4))):
        start=None;last=None
        for x in range(w):
            hue,sat,val=hsv[y*w+x]
            if 80<=hue<=145 and sat>90 and val>80:
                if start is None:start=x
                last=x
            elif start is not None and x-last>2:
                if last-start>w*.45 and (best is None or last-start>best[0]):best=(last-start,start,last,y)
                start=None
        if start is not None and last-start>w*.45 and (best is None or last-start>best[0]):best=(last-start,start,last,y)
    if best is None:return None
    span,left,right,y=best
    bottom=y+1
    for row in range(y+1,min(h,y+round(span*.055))):
        count=sum(80<=a<=145 and b>90 and c>80 for a,b,c in hsv[row*w+left:row*w+right+1])
        if count>span*.3:bottom=row+1
        elif row-bottom>2:break
    width=span/.96
    x0=max(0,left-width*.04);x1=min(w,x0+width)
    y0=max(0,bottom-width*.12);y1=min(h,y0+width*1.78)
    sx,sy=image.width/w,image.height/h
    return image.crop((round(x0*sx),round(y0*sy),round(x1*sx),round(y1*sy)))


def paper_crop(image):
    sample=image.copy();sample.thumbnail((650,1000))
    # Phone status bars and app icons can have the same cyan as the form.
    # Restrict colour detection to the largest light document band first.
    pixels=list(sample.convert('HSV').getdata())
    w,h=sample.size
    rows=[]
    for y in range(h):
        row=pixels[y*w+int(w*.2):y*w+int(w*.95)]
        rows.append(sum(v>160 and sat<95 for hue,sat,v in row)>len(row)*.55)
    bands=[]; begin=None;last=None
    for y,light in enumerate(rows):
        if light:
            if begin is None:begin=y
            last=y
        elif begin is not None and y-last>12:
            bands.append((begin,last+1));begin=None
    if begin is not None:bands.append((begin,last+1))
    band=max(bands,key=lambda b:b[1]-b[0],default=(0,h))
    if band[1]-band[0]<h*.35:band=(0,h)
    mask=Image.new('L',sample.size)
    mask.putdata([255 if band[0]<=i//w<band[1] and 80<=hue<=145 and sat>65 and val>95 else 0
                  for i,(hue,sat,val) in enumerate(pixels)])
    box=mask.getbbox()
    if box:
        x,y,right,bottom=box
        if right-x>100 and 1.25<(bottom-y)/(right-x)<2.7:
            sx,sy=image.width/sample.width,image.height/sample.height
            return image.crop((int(x*sx),int(y*sy),int(right*sx),int(bottom*sy)))
    return image


def _read_form(image, directory, data, align=False, offset=0):
    precise=stripe_crop(image) if align else None
    image=precise if precise is not None else (paper_crop(image) if align else legacy_crop(image))
    # Align to the wide cyan column-heading stripe, independent of screenshot margins.
    probe=image.copy();probe.thumbnail((650,1000));pw,ph=probe.size
    hsv=list(probe.convert('HSV').getdata())
    stripe=[y for y in range(min(ph,int(pw*.22)))
            if sum(80<=h<=145 and sat>90 and val>80 for h,sat,val in hsv[y*pw:(y+1)*pw])>pw*.65]
    if stripe and align:
        bottom=(max(stripe)+1)*image.width/pw
        shift=round(image.width*.12-bottom)
        if shift>0:image=ImageOps.expand(image,border=(0,shift,0,0),fill='white')
        elif shift<0:image=image.crop((0,-shift,image.width,image.height))
    # This geometry is enabled only after recognizing the form's printed title.
    native_image=image.copy()
    image=image.resize((1860,round(image.height*1860/image.width)))
    if offset:
        delta=round(image.width*offset)
        image=ImageOps.expand(image,border=(0,delta,0,0),fill='white') if delta>0 else image.crop((0,-delta,image.width,image.height))
    width=image.width
    serial=0
    def cell(box,lang='heb',psm='7',digits=False,scale=1):
        nonlocal serial
        serial+=1
        left,top,right,bottom=(round(v*width) for v in box)
        if right>image.width or bottom>image.height or top<0:return ''
        crop=ImageOps.autocontrast(ImageOps.grayscale(image.crop((left,top,right,bottom))))
        # Keep existing table-cell margins; artificial padding changes digit segmentation.
        if not digits:crop=ImageOps.expand(crop,border=12,fill='white')
        if scale!=1:crop=crop.resize((crop.width*scale,crop.height*scale))
        file=Path(directory)/('cell-'+str(serial)+'.png');crop.save(file)
        args=['tesseract',str(file),'stdout','-l',lang,'--psm',psm]
        if data.is_dir():args+=['--tessdata-dir',str(data)]
        if digits:args+=['-c','tessedit_char_whitelist=0123456789-/.']
        try:
            r=subprocess.run(args,capture_output=True,check=True,timeout=8,env={**os.environ, 'OMP_THREAD_LIMIT':'1', 'OMP_NUM_THREADS':'1'})
        except subprocess.SubprocessError:
            # A failed optional cell must not erase successfully read fields.
            return ''
        return re.sub(r'\s+',' ',r.stdout.decode('utf-8',errors='replace')).strip()
    title_pattern = r'ר[ישוי]+ון\s+(?:ה)?רכב'
    header=cell((.18,0,.98,.10))
    if not re.search(title_pattern,header):
        header=cell((.18,0,.98,.10),psm='6')
    if not re.search(title_pattern,header):return {}
    found={}
    def number(key,box,pattern):
        reads=[cell(box,'eng','7',True,scale) for scale in (1,2)]
        # A table edge can appear as terminal punctuation; this is not a digit.
        # Do not truncate extra digits or alter internal decimal/date separators.
        values=[re.sub(r'[ -]','',x.strip(' .,:;|')) for x in reads]
        if values[0]==values[1] and re.fullmatch(pattern,values[0]):found[key]=values[0]
    number('license_number',(.68,.111,.98,.149),r'\d{7,8}')
    if precise is not None and 'license_number' not in found:
        plate = read_native_identifier(
            precise, directory, data, (.68, .12, .94, .148), r'\d{7,8}', 'plate',
        )
        if plate and verify_coupon_plate(precise, directory, data, plate):
            found['license_number'] = plate
    number('id_number',(.05,.140,.29,.176),r'\d{7,9}')
    if 'id_number' in found:
        ident=found['id_number'].zfill(9)
        products=[int(c)*(1+i%2) for i,c in enumerate(ident)]
        if sum(n if n<10 else n-9 for n in products)%10:del found['id_number']
        else:found['id_number']=ident
    if 'id_number' not in found:
        alternate=read_native_identifier(native_image,directory,data,(.05,.140,.29,.176),r'\d{7,8}-?\d','identity')
        if alternate:
            ident=alternate.replace('-','').zfill(9)
            products=[int(c)*(1+i%2) for i,c in enumerate(ident)]
            if sum(n if n<10 else n-9 for n in products)%10==0:
                found['id_number']=ident
    vin=cell((.012,.248,.44,.285),'eng')
    candidates=set(re.findall(r'(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])',vin.upper()))
    vin_second=cell((.012,.248,.44,.285),'eng',scale=2).upper()
    second_candidates=set(re.findall(r'(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])',vin_second))
    vin_reads=[candidates,second_candidates]
    if len(candidates)!=1 or candidates!=second_candidates:
        # A rescaled crop may add a glyph inside a valid VIN. Try a different
        # segmentation of the same cell; never fix or truncate identifier digits.
        for mode in ('6','8'):
            retry=cell((.012,.248,.44,.285),'eng',psm=mode).upper()
            vin_reads.append(set(re.findall(r'(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])',retry)))
            agreed={value for reading in vin_reads for value in reading
                    if sum(reading=={value} for reading in vin_reads)>=2}
            if len(agreed)==1:
                found['chassis_number']=agreed.pop()
                break
    else:
        found['chassis_number']=next(iter(candidates))
    if 'chassis_number' not in found:
        alternate=read_native_identifier(native_image,directory,data,(.012,.248,.44,.285),r'[A-HJ-NPR-Z0-9]{17}','vin')
        if alternate:
            found['chassis_number']=alternate
    number('engine_capacity',(.57,.304,.70,.34),r'\d{2,5}')
    date_reads=[cell((.55,.253,.67,.279),'eng',digits=True,scale=scale).strip(' .,:;|') for scale in (1,2)]
    if date_reads[0]==date_reads[1] and re.fullmatch(r'(0?[1-9]|1[0-2])[/.-](19|20)\d{2}',date_reads[0]):
        found['registration_date']=date_reads[0]
    name=cell((.66,.148,.92,.172))
    name=re.sub(r'[^\u05d0-\u05ea\s\-\'״׳]',' ',name)
    name=re.sub(r'\s+',' ',name).strip()
    second_name=cell((.66,.148,.92,.172),psm='6')
    second_name=re.sub(r'[^\u05d0-\u05ea\s\-\'״׳]',' ',second_name)
    second_name=re.sub(r'\s+',' ',second_name).strip()
    if name==second_name and 2<=len(name.split())<=5 and all(len(word)>1 for word in name.split()) and len(name)<80:found['policy_holder_name']=name
    address=cell((.20,.174,.92,.201),'heb')
    address=re.sub(r'^[^\u05d0-\u05ea]+','',address)
    postal=re.search(r'^(.+?\b\d{5}(?:\d{2})?\b)',address)
    if postal and len(postal[1])<100:found['policy_holder_address']=postal[1]
    kind=cell((.44,.112,.68,.149))
    for word in ('אופנוע','קטנוע','פרטי','משא','אוטובוס','מונית'):
        if word in kind:found['vehicle_type']=word;break
    category=cell((.53,.119,.61,.149),'eng')
    match=re.search(r'\b[LMN][1-9](?:[A-Z])?\b',category.upper())
    if match:found['vehicle_type_category']=match[0]
    manufacturer=cell((.23,.280,.43,.312))
    manufacturer=re.sub(r'[^\u05d0-\u05eaA-Za-z\s-]',' ',manufacturer).strip()
    model=cell((.60,.750,.90,.785),'eng')
    model=re.sub(r'[|]','',model).strip()
    model_match=re.search(r'\b[A-Z][A-Z0-9-]{1,20}\s+[A-Z0-9-]{2,16}\b',model.upper())
    known_makers=('קימקו','קואנג','ליקמן','יונדאי','טויוטה','מאזדה','קיה','סוזוקי','הונדה','ימאהה','ימהה','ניסאן','מיצובישי','פולקסווגן','סקודה','סיאט','פיאט','פיג','רנו','סיטרואן','מרצדס','במוו','אאודי','פורד','שברולט','סובארו','לקסוס','טסלה')
    for maker in known_makers:
        if maker in manufacturer:
            found['manufacturer_model'] = 'קימקו' if maker in ('קואנג', 'ליקמן') else maker
            if model_match:
                found['manufacturer_model'] += ' ' + model_match[0]
            else:
                # Use the native pixels for small model text. Repeatedly
                # enlarging an already enlarged image can change 5 into S.
                model_code=read_model(native_image,directory,data,offset=offset)
                if model_code:
                    found['manufacturer_model'] += ' ' + model_code
            break
    if precise is not None and found.get('license_number') and found.get('chassis_number') and not found.get('manufacturer_model'):
        maker = read_agreed_cell(precise, directory, data, (.72, .715, .90, .744), 'heb')
        if re.fullmatch(r"[א-ת׳״'-]+(?: [א-ת׳״'-]+){0,3}", maker) and maker.split()[0] in known_makers:
            model = read_agreed_cell(precise, directory, data, (.72, .746, .86, .776), 'eng')
            if not re.fullmatch(r'(?=.*[A-Z])(?=.*[0-9])[A-Z0-9][A-Z0-9 ./-]{1,19}', model):
                model = read_model(precise, directory, data)
            if model:
                found['manufacturer_model'] = maker + ' ' + model
    if precise is not None and found.get('license_number') and found.get('chassis_number'):
        if 'vehicle_type_category' not in found:
            category = read_agreed_cell(precise, directory, data, (.552, .118, .608, .145), 'eng')
            if re.fullmatch(r'[LMN][1-9][A-Z]?', category):
                found['vehicle_type_category'] = category
        if 'registration_date' not in found:
            date = read_agreed_cell(precise, directory, data, (.56, .25, .67, .281), 'eng')
            if re.fullmatch(r'(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}', date):
                found['registration_date'] = date
        if 'engine_capacity' not in found:
            capacity = read_agreed_cell(precise, directory, data, (.57, .304, .68, .335), 'eng')
            if re.fullmatch(r'\d{2,5}', capacity):
                found['engine_capacity'] = capacity
    if found.get('license_number') and not found.get('chassis_number'):
        found['_plate_confirmed']=verify_coupon_plate(native_image,directory,data,found['license_number'])
    return found


def read_native_identifier(image,directory,data,box,pattern,label):
    """Retry original pixels twice, without changing or truncating characters."""
    w=image.width
    crop=image.crop(tuple(round(v*w) for v in box))
    crop=crop.resize((crop.width*2,crop.height*2))
    grey=ImageOps.autocontrast(ImageOps.grayscale(crop))
    readings=[]
    expression=re.compile(r'(?<![A-Z0-9])(?:'+pattern+r')(?![A-Z0-9])')
    for number,variant in enumerate((crop,grey.point(lambda value:0 if value<170 else 255))):
        file=Path(directory)/('native-'+label+'-'+str(number)+'.png')
        variant.save(file)
        args=['tesseract',str(file),'stdout','-l','eng','--psm','7']
        if data.is_dir():args+=['--tessdata-dir',str(data)]
        try:
            result=subprocess.run(args,capture_output=True,check=True,timeout=8,
                                  env={**os.environ,'OMP_THREAD_LIMIT':'1','OMP_NUM_THREADS':'1'})
        except subprocess.SubprocessError:
            return None
        readings.append(set(expression.findall(result.stdout.decode('utf8',errors='replace').upper())))
    if len(readings[0])==1 and readings[0]==readings[1]:
        return next(iter(readings[0]))
    return None


def read_agreed_cell(image, directory, data, box, language):
    """Read an isolated cell from the aligned form at two scales."""
    bounds = tuple(round(value * image.width) for value in box)
    if bounds[3] > image.height:
        return ''
    crop = ImageOps.autocontrast(ImageOps.grayscale(image.crop(bounds)))
    file = Path(directory) / 'lower-vehicle-cell.png'
    args = ['tesseract', str(file), 'stdout', '-l', language, '--psm', '7']
    if data.is_dir():
        args += ['--tessdata-dir', str(data)]
    reads = []
    for scale in (3, 4):
        resized = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.LANCZOS)
        ImageOps.expand(resized, border=15, fill=255).save(file)
        try:
            result = subprocess.run(args, capture_output=True, check=True, timeout=5,
                                    env={**os.environ, 'OMP_THREAD_LIMIT': '1', 'OMP_NUM_THREADS': '1'})
        except (OSError, subprocess.SubprocessError):
            return ''
        reads.append(' '.join(result.stdout.decode('utf8', errors='replace').split()))
    return reads[0] if reads[0] == reads[1] else ''


def read_model(image,directory,data,offset=0):
    """Prefer trade name, then a model code; require two preprocessing reads."""
    for number,box in enumerate(((.60,.750,.90,.785),(.37,.700,.53,.740))):
        w=image.width
        x0,y0,x1,y1=box
        # _read_form moves the rendered page down by offset * width.
        y0-=offset;y1-=offset
        if y0<0 or y1*w>image.height:
            continue
        crop=image.crop(tuple(round(v*w) for v in (x0,y0,x1,y1)))
        crop=crop.resize((crop.width*2,crop.height*2))
        grey=ImageOps.autocontrast(ImageOps.grayscale(crop))
        variants=(crop,grey.point(lambda value:0 if value<170 else 255))
        readings=[]
        for variant_number,variant in enumerate(variants):
            file=Path(directory)/('model-'+str(number)+'-'+str(variant_number)+'.png')
            variant.save(file)
            args=['tesseract',str(file),'stdout','-l','eng','--psm','7']
            if data.is_dir():args+=['--tessdata-dir',str(data)]
            try:
                result=subprocess.run(args,capture_output=True,check=True,timeout=8,
                                      env={**os.environ,'OMP_THREAD_LIMIT':'1','OMP_NUM_THREADS':'1'})
            except subprocess.SubprocessError:
                return None
            raw=result.stdout.decode('utf8',errors='replace').upper()
            if number==0:
                values=set(re.findall(r'\b[A-Z][A-Z0-9-]{1,20}\s+[A-Z0-9-]{2,16}\b',raw))
            else:
                values=set()
            if not values:
                values={token for token in re.findall(r'(?<![A-Z0-9])[A-Z0-9][A-Z0-9./-]{1,20}(?![A-Z0-9])',raw)
                        if re.search(r'[A-Z]',token) and re.search(r'\d',token)}
            readings.append(values)
        if len(readings[0])==1 and readings[0]==readings[1]:
            return next(iter(readings[0]))
    return None


def verify_coupon_plate(image,directory,data,plate):
    """Corroborate a plate with the separate renewal coupon on the same form."""
    w=image.width
    if image.height<w*1.48:
        return False
    crop=image.crop(tuple(round(v*w) for v in (.02,1.38,.43,1.48)))
    crop=crop.resize((crop.width*2,crop.height*2))
    file=Path(directory)/'coupon-plate.png'
    crop.save(file)
    for psm in ('6','11'):
        args=['tesseract',str(file),'stdout','-l','eng','--psm',psm]
        if data.is_dir():args+=['--tessdata-dir',str(data)]
        try:
            result=subprocess.run(args,capture_output=True,check=True,timeout=8,
                                  env={**os.environ,'OMP_THREAD_LIMIT':'1','OMP_NUM_THREADS':'1'})
        except subprocess.SubprocessError:
            return False
        matches=set(re.findall(r'(?<!\d)(\d{7,8})-\d{2}-\d(?!\d)',result.stdout.decode('utf8',errors='replace')))
        if matches!={plate}:
            return False
    return True


def legacy_crop(image):
    sample=image.copy();sample.thumbnail((650,1000))
    mask=Image.new('L',sample.size)
    mask.putdata([255 if 80<=h<=145 and s>65 and v>95 else 0 for h,s,v in sample.convert('HSV').getdata()])
    box=mask.getbbox()
    if box:
        x,y,right,bottom=box
        if right-x>100 and 1.25<(bottom-y)/(right-x)<2.7:
            sx,sy=image.width/sample.width,image.height/sample.height
            return image.crop((int(x*sx),int(y*sy),int(right*sx),int(bottom*sy)))
    return image


def read_weight(image,directory,data):
    # Require the printed gross-weight label on the same line as the number.
    paper=stripe_crop(image)
    if paper is None:return None
    paper=paper.resize((1860,round(paper.height*1860/paper.width)))
    crop=paper.crop((0,round(1860*.32),1860,round(1860*.48)))
    readings=[]
    for scale in (1,2):
        file=Path(directory)/('weight-label-'+str(scale)+'.png')
        crop.resize((crop.width*scale,crop.height*scale)).save(file)
        args=['tesseract',str(file),'stdout','-l','heb+eng','--psm','6']
        if data.is_dir():args+=['--tessdata-dir',str(data)]
        result=subprocess.run(args,capture_output=True,check=True,timeout=45,env={**os.environ,'OMP_THREAD_LIMIT':'1','OMP_NUM_THREADS':'1'})
        values=set()
        for line in result.stdout.decode('utf8',errors='replace').splitlines():
            line=re.sub(r'[\u200e\u200f\u202a-\u202e]','',line)
            # Compression can erase the first glyph of "כולל" or render the
            # printed separator as a dash. Still require the weight caption
            # and matching values in two independent reads.
            match=re.search(r'משקל\s*[כנבגק]?ו?לל\s*[:|=\-–—]?\s*(\d{2,6})(?![\d/])',line)
            if match and 30<=int(match[1])<=80000:values.add(match[1])
        readings.append(values)
    if len(readings[0])==1 and readings[0]==readings[1]:return readings[0].pop()
    return None


def complete_form(fields,image,directory,data):
    try:
        weight=read_weight(image,directory,data)
    except subprocess.SubprocessError:
        weight=None
    if weight:fields['vehicle_weight']=weight
    if image is not None and fields.get('license_number') and fields.get('chassis_number'):
        paper = stripe_crop(image)
        if paper is not None:
            header = read_agreed_cell(paper, directory, data, (.68, .144, .94, .175), 'heb')
            if re.fullmatch(r"[א-ת׳״'-]{2,}(?: [א-ת׳״'-]{2,}){1,4}", header):
                coupon = read_agreed_cell(paper, directory, data, (.33, 1.465, .64, 1.51), 'heb')
                if header == coupon:
                    fields['policy_holder_name'] = header
                    address = read_agreed_cell(paper, directory, data, (.48, .171, .945, .197), 'heb')
                    if (re.fullmatch(r'[א-ת][א-ת0-9 .״׳"/\-]{5,90} \d{5}(?:\d{2})?', address)
                            and re.search(r'\b\d{1,4}\b', address)):
                        fields['policy_holder_address'] = address
    fields=read_owner_coupon(fields,image,directory,data)
    fields.pop('_plate_confirmed',None)
    return fields


def read_owner_coupon(fields,image,directory,data):
    """Use the larger repeated address only when name, street and postal code agree."""
    if not all(fields.get(key) for key in ('license_number','chassis_number','policy_holder_name','policy_holder_address')):
        return fields
    paper=stripe_crop(image)
    if paper is None:
        return fields
    w=paper.width
    crop=paper.crop((round(w*.05),round(w*1.44),round(w*.68),round(w*1.65)))
    crop=ImageOps.autocontrast(ImageOps.grayscale(crop))
    crop=crop.resize((crop.width*4,crop.height*4))
    file=Path(directory)/'owner-coupon.png'
    crop.save(file)
    def normalized(text):
        text=re.sub(r'[\u200e\u200f\u202a-\u202e|]','',text)
        return re.sub(r'\s+',' ',text).strip()
    reads=[]
    try:
        for psm in ('6','11'):
            args=['tesseract',str(file),'stdout','-l','heb','--psm',psm]
            if data.is_dir():args+=['--tessdata-dir',str(data)]
            result=subprocess.run(args,capture_output=True,check=True,timeout=8,
                                  env={**os.environ,'OMP_THREAD_LIMIT':'1','OMP_NUM_THREADS':'1'})
            lines=[normalized(line) for line in result.stdout.decode('utf8',errors='replace').splitlines()]
            try:
                index=lines.index(normalized(fields['policy_holder_name']))
            except ValueError:
                return fields
            after=[line for line in lines[index+1:] if line]
            if len(after)<2:
                return fields
            street,city=after[:2]
            postal=re.search(r'\b(\d{5}(?:\d{2})?)\b$',city)
            original=normalized(fields['policy_holder_address'])
            if not postal or not original.startswith(street+' ') or not original.endswith(postal[1]):
                return fields
            if not re.fullmatch(r'[\u05d0-\u05ea\s\-׳״]+\s+\d{5}(?:\d{2})?',city):
                return fields
            reads.append(street+' '+city)
    except (OSError,subprocess.SubprocessError):
        return fields
    if reads[0]==reads[1] and len(reads[0])<=100:
        fields['policy_holder_address']=reads[0]
    return fields


def read_form(image,directory,data):
    candidates=[]
    anchored_vehicle=None
    for align,offset in ((True,0),(False,0),(True,.01),(True,-.01),(True,.02),(True,-.02)):
        fields=_read_form(image,directory,data,align=align,offset=offset)
        if fields.get('license_number'):
            identity=(fields['license_number'],fields.get('chassis_number'))
            if anchored_vehicle and (identity[0]!=anchored_vehicle[0] or
                                     (identity[1] and anchored_vehicle[1] and identity[1]!=anchored_vehicle[1])):
                continue
            if anchored_vehicle is None and (fields.get('chassis_number') or fields.get('_plate_confirmed')):
                anchored_vehicle=identity
            candidates.append(fields)
            if (fields.get('chassis_number') or fields.get('_plate_confirmed')) and all(fields.get(key) for key in ('policy_holder_name','policy_holder_address','registration_date')):
                return complete_form(fields,image,directory,data)
    if not candidates:return {}
    # Never salvage names/model text from a layout without a verified plate.
    # A shifted crop must not replace the verified plate from the primary layout.
    primary=candidates[0]
    same_vehicle=[f for f in candidates if f.get('license_number')==primary.get('license_number')
                  and f.get('chassis_number')==primary.get('chassis_number')]
    best=max(same_vehicle if primary.get('chassis_number') or primary.get('_plate_confirmed') else candidates,
             key=lambda f:('chassis_number' in f,len(f)))
    if 'chassis_number' not in best and not best.get('_plate_confirmed'):
        return {k:v for k,v in best.items() if k in ('license_number','vehicle_type')}
    # Only merge unambiguous fields from layouts identifying the same vehicle.
    matching=[f for f in candidates if f.get('license_number')==best.get('license_number')
              and f.get('chassis_number')==best.get('chassis_number')]
    for key in ('policy_holder_name','policy_holder_address','registration_date','manufacturer_model'):
        values={f[key] for f in matching if f.get(key)}
        if len(values)==1:best[key]=values.pop()
        elif len(values)>1:best.pop(key,None)
    return complete_form(best,image,directory,data)

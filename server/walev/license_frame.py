"""Conservative blue-frame crop and text-based orientation for Israeli licenses."""
import io
import os
from pathlib import Path
import re
import subprocess
from PIL import Image,ImageOps


def header_score(image):
    header=image.crop((0,0,image.width,round(image.height*.32)))
    header.thumbnail((1100,500));header=ImageOps.autocontrast(header)
    output=io.BytesIO();header.save(output,format='PNG')
    command=['tesseract','stdin','stdout','-l','heb+eng','--psm','6']
    data=Path(__file__).resolve().parent/'tessdata'
    if data.is_dir():command+=['--tessdata-dir',str(data)]
    try:
        result=subprocess.run(command,input=output.getvalue(),capture_output=True,check=True,timeout=8,
                              env={**os.environ,'OMP_THREAD_LIMIT':'1','OMP_NUM_THREADS':'1'})
        text=result.stdout.decode('utf8',errors='replace')
        return sum(bool(re.search(term,text)) for term in ('רכב','בעלים','זהות','שלדה|שילדה','רישיון','נפח'))
    except (OSError,subprocess.SubprocessError):
        return 0


def prepare(png):
    with Image.open(io.BytesIO(png)) as source:image=source.convert('RGB')
    sample=image.copy();sample.thumbnail((500,500));width,height=sample.size
    pixels=list(sample.convert('HSV').getdata())
    mask={i for i,(h,s,v) in enumerate(pixels) if 85<=h<=175 and s>=35 and v>=100}
    candidates=[]
    while mask:
        start=mask.pop();stack=[start];left=right=start%width;top=bottom=start//width;count=0
        while stack:
            i=stack.pop();x=i%width;y=i//width;count+=1
            left=min(left,x);right=max(right,x);top=min(top,y);bottom=max(bottom,y)
            for j in (i-1 if x else -1,i+1 if x<width-1 else -1,i-width,i+width):
                if j in mask:mask.remove(j);stack.append(j)
        w=right-left+1;h=bottom-top+1;area=w*h
        if area<width*height*.25 or not .08<count/area<.65 or not 1.15<max(w,h)/min(w,h)<2.3:
            continue
        candidates.append((count,(left,top,right+1,bottom+1)))
    for _,box in sorted(candidates,reverse=True)[:2]:
        sx=image.width/width;sy=image.height/height
        crop=image.crop(tuple(round(value*(sx if i%2==0 else sy)) for i,value in enumerate(box)))
        angles=(0,180) if crop.height>crop.width else (90,270)
        views=[crop.rotate(angle,expand=True) if angle else crop for angle in angles]
        scores=[header_score(view) for view in views]
        best=max(range(2),key=lambda i:scores[i])
        # Colour alone cannot establish orientation. Ambiguity retains all pixels.
        if scores[best]>=2 and scores[best]>scores[1-best]:
            output=io.BytesIO();views[best].save(output,format='PNG')
            return output.getvalue()
    return png

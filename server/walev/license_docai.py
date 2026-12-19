"""Document AI Form Parser: map explicit labels and text segment anchors."""
import json
from pathlib import Path
import urllib.request
from license_google import normalize

BASE=Path(__file__).resolve().parent
KEY_FILE=BASE/'docai-key.json'
PROJECT_ID='gen-lang-client-0886447682'
PROCESSOR_ID='ccd62c3d59f21976'
LOCATION='us'

def _get_access_token():
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    creds=service_account.Credentials.from_service_account_file(str(KEY_FILE),
            scopes=['https://www.googleapis.com/auth/cloud-platform'])
    creds.refresh(Request())
    return creds.token

def anchor_text(layout,text):
    anchor=layout.get('textAnchor',{})
    if anchor.get('content'):
        return anchor['content'].strip()
    parts=[]
    for segment in anchor.get('textSegments',[]):
        start=int(segment.get('startIndex',0));end=int(segment.get('endIndex',0))
        if not 0<=start<=end<=len(text):
            raise ValueError('Invalid document text anchor')
        parts.append(text[start:end])
    return ''.join(parts).strip()

def parse(document):
    from license_ocr import LABELS,clean
    text=document.get('text',''); found={}
    aliases={clean(label):key for key,labels in LABELS.items() for label in labels}
    aliases.update({'בעלים':'policy_holder_name','מספר זהות':'id_number','נפח':'engine_capacity'})
    for page in document.get('pages',[]):
        for field in page.get('formFields',[]):
            name=field.get('fieldName',{}); value=field.get('fieldValue',{})
            if min(name.get('confidence',0),value.get('confidence',0))<.8:
                continue
            key=aliases.get(clean(anchor_text(name,text)))
            candidate=normalize({key:anchor_text(value,text)}) if key else {}
            if candidate:
                found.setdefault(key,set()).add(candidate[key])
    fields={k:next(iter(v)) for k,v in found.items() if len(v)==1}
    return fields if fields.get('license_number') else {}

def read(encoded):
    if not KEY_FILE.is_file():
        return {}
    token=_get_access_token()
    url=f'https://{LOCATION}-documentai.googleapis.com/v1/projects/{PROJECT_ID}/locations/{LOCATION}/processors/{PROCESSOR_ID}:process'
    req=urllib.request.Request(url,data=json.dumps({'rawDocument':{'content':encoded,'mimeType':'image/png'},'fieldMask':'text,pages.formFields'}).encode(),
          headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method='POST')
    with urllib.request.urlopen(req,timeout=60) as response:
        result=json.loads(response.read(8*1024*1024))
    return parse(result.get('document',{}))

read_with_docai=read

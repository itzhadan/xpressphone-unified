import sys,re,json,base64,io,os,html
from bs4 import BeautifulSoup
from PIL import Image
SRC,OUT=sys.argv[1],sys.argv[2]
def soup(f): return BeautifulSoup(open(os.path.join(SRC,f),encoding='utf8').read(),'lxml')
def price(t):
    m=re.findall(r'[\d,]+',t.replace('₪',' ')); return int(m[0].replace(',','')) if m else None
T=lambda e:e.get_text(' ',strip=True) if e else ''

# ---- repair prices: retired 29.11.2026. The app's price list is live now (/api/xp-list, Total Phone × 3 by SKU);
# prices.html no longer holds a static list, so repairs.json is written empty.
b=soup('prices.html')
services=[]
for f in b.select('.formula-card'):
    title=T(f.select_one('.f-title')); em,name=title.split(' ',1)
    note=f.find_all('div',recursive=False)[-1]
    services.append({'emoji':em,'name':name,'label':T(f.select_one('.f-val')),'price':price(T(f.select_one('.f-val'))),'note':T(note)})
brands=[]
for s in b.select('.brand-section'):
    bid=s.get('data-brand') or 'battery'
    hdr=s.select_one('.brand-header')
    em=T(hdr.select_one('.brand-emoji')) if hdr.select_one('.brand-emoji') else T(hdr).split(' ')[0]
    name=T(hdr.select_one('.brand-name')) if hdr.select_one('.brand-name') else T(hdr).split(' ',1)[1].split(' מחיר')[0]
    rows=[]; series=''
    for el in s.find_all(True):
        c=el.get('class') or []
        if 'series-title' in c: series=T(el)
        elif el.name=='div' and not c and el.find_all(class_='price-row',recursive=False) and bid=='battery':
            pass
        if 'price-row' in c:
            if bid=='battery':
                grp=el.parent.find('div',recursive=False)
                series=T(grp)
            pm=el.select_one('.p-model'); sm=pm.find('small'); typ=T(sm) if sm else ''
            if sm: sm.extract()
            rows.append({'model':T(pm),'type':typ,'series':series,'price':price(T(el.select_one('.p-final'))),'q':(el.get('data-model') or '').lower()})
    brands.append({'id':bid,'emoji':em,'name':name,'rows':rows})
notice=T(b.select_one('.data-notice')) if b.select_one('.data-notice') else ''
notice=notice or ''
json.dump({'services':services,'brands':brands,'notice':notice},open(f'{OUT}/repairs.json','w'),ensure_ascii=False,indent=1)
print('repairs',sum(len(x['rows']) for x in brands))

# ---- gadgets
g=soup('gadgets.html'); gad=[]; cats=[]
for sec in g.select('.gadget-section'):
    st=T(sec.select_one('.sec-title')); cats.append(st)
    for c in sec.select('.gadget-card'):
        gad.append({'cat':st,'icon':T(c.select_one('.card-img')),'name':T(c.select_one('.card-name')),'price':price(T(c.select_one('.card-price')))})
json.dump({'cats':cats,'items':gad},open(f'{OUT}/gadgets.json','w'),ensure_ascii=False,indent=1)
print('gadgets',len(gad),cats)

# ---- new devices
s=soup('shop.html'); dev=[]
for sec in s.select('.sec-title'):
    grid=sec.find_next_sibling(class_='grid')
    if not grid: continue
    for c in grid.select('.card'):
        btn=c.select_one('.btn-add'); m=re.search(r'addItem\((\d+)',btn.get('onclick','')) if btn else None
        img=c.select_one('.card-img'); 
        for x in img.select('span'): x.extract()
        dev.append({'id':'n'+(m.group(1) if m else str(len(dev))),'section':T(sec),'icon':T(img),'name':T(c.select_one('.card-name')),'sub':T(c.select_one('.card-sub')),'warranty':T(c.select_one('.warranty')),'price':price(T(c.select_one('.card-price')))})
seen={d['name'] for d in dev}
for c in s.select('.card'):
    nm=T(c.select_one('.card-name'))
    if nm in seen or not c.select_one('.btn-add'): continue
    m=re.search(r'addItem\((\d+)',c.select_one('.btn-add').get('onclick',''))
    img=c.select_one('.card-img')
    for x in img.select('span'): x.extract()
    dev.append({'id':'n'+(m.group(1) if m else str(len(dev))),'section':'🎧 שעונים, אוזניות וטלפונים','icon':T(img),'name':nm,'sub':T(c.select_one('.card-sub')),'warranty':T(c.select_one('.warranty')),'price':price(T(c.select_one('.card-price')))})
print('new devices',len(dev),set(d['section'] for d in dev))
# ---- used
used=[]
for it in json.load(open(os.path.join(SRC,'shop-data.json'))):
    if it.get('status')=='sold': continue
    img=None
    if it.get('image','').startswith('data:image'):
        raw=base64.b64decode(it['image'].split(',',1)[1]); im=Image.open(io.BytesIO(raw)).convert('RGB'); im.thumbnail((900,900))
        img=f"img/used/{it['id']}.jpg"; im.save(f'{OUT}/../{img}','JPEG',quality=82,optimize=True)
    used.append({'id':'u'+str(it['id']),'name':it['name'].strip().replace('  ',' '),'price':it['price'],'condition':it.get('condition',''),'notes':it.get('notes',''),'status':it.get('status'),'image':img,'added':it.get('added')})
json.dump({'new':dev,'used':used},open(f'{OUT}/shop.json','w'),ensure_ascii=False,indent=1)
print('used',len(used))

# ---- stories
st=soup('stories.html'); stories=[]
for a in st.select('a[href$=".html"]'):
    h=a['href']
    if not (h[0].isdigit() or 'story' in h or 'notes' in h): continue
    art=soup(h)
    for x in art(['script','style','header','nav','footer']): x.decompose()
    hero=art.select_one('.hero'); box=art.select_one('.content-box')
    if not box:
        cont=art.select_one('.container') or art.body
        for x in cont.select('.hero,.back-btn,a.back-btn'): x.extract()
        box=cont
    for x in box.select('a'): x.unwrap()
    for x in box.find_all(True):
        for k in list(x.attrs):
            if k not in ('src','alt'): del x.attrs[k]
    body=''.join(str(c) for c in box.children).strip()
    body=re.sub(r'\n\s*\n+','\n',body)
    tags=[T(t) for t in (hero.select('.tag') if hero else [])]
    date=T(hero.select_one('.story-date')) if hero else ''
    title=T(hero.find('h1')) if hero else T(art.find('h1'))
    summ=T(hero.select_one('.summary')).replace('תקציר:','').strip() if hero else ''
    stories.append({'id':h[:-5],'title':title,'date':date,'tags':tags,'summary':summ or T(a.find('p')),'body':body})
    print(' story',h,len(body))
json.dump(stories,open(f'{OUT}/stories.json','w'),ensure_ascii=False,indent=1)

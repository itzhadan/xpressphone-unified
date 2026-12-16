// Xpressphone price list (Total Phone × 3 by SKU) — shared by prices.html and stock.html.
// Data: /api/xp-list. With the admin's sign-in (localStorage xp_site_token) rows also carry tpPrice, tpStock, mine.
(function(){
  const GROUPS = [
    {id:'parts', label:'תיקונים', icon:'🛠'},
    {id:'lab', label:'ציוד למעבדה', icon:'🔬'},
    {id:'acc', label:'אביזרים', icon:'🎧'},
    {id:'devices', label:'מכשירים', icon:'📱'}
  ];
  function group(cat, name){
    cat = cat || ''; name = name || '';
    if (cat === 'כלי מעבדה') return 'lab';
    if (cat === 'אביזרים') return 'acc';
    if (/^מכשירי|^טאבלטים$/.test(cat)) return 'devices';
    if (/מדבק|דבק|ברגים|בורג|קיט|ערכת|שבלונ|בדיל|פלאקס|משחת|שעוות|טייפ|קפטון|כפפ|פינצט|מברג|סכין|תער|ספוג|אלכוהול|נוזל|מנקה|ניקוי|מזרק|מגנט|כלי|עמדת|ספק כוח|מיקרוסקופ|מפריד|חימום|מכונ|תבנית|מסגרת למינציה|למינציה|OCA|פוליגון/i.test(name)) return 'lab';
    if (/תצוגה|מסך|טאץ|סולל|שקע|טעינה|מצלמ|עדשה|עדשת|גב |גב$|זכוכית|רמקול|אפרכסת|מיקרופון|כפתור|פלט|מגירת|רטט|ויברצ|חיישן|פייס|face|אנטנה|לוח|מקלדת|LCD|OLED|display|battery|camera/i.test(name + ' ' + cat)) return 'parts';
    return 'lab';
  }
  // How a repair row reads to customers: the repair, not the part.
  function repairName(name){ name = name || ''; return /^(החלפת|תיקון)/.test(name) ? name : 'החלפת ' + name; }
  function icon(cat){
    cat = cat || '';
    if (/מסכי/.test(cat)) return '📱';
    if (/סוללות/.test(cat)) return '🔋';
    if (/כלי מעבדה/.test(cat)) return '🔬';
    if (/פלטים|שקעים/.test(cat)) return '🔌';
    if (/אביזרים/.test(cat)) return '🎧';
    if (/מכשירי|טאבלטים/.test(cat)) return '📲';
    return '🔧';
  }
  const SYN = [["iphone","אייפון","איפון","אפל","apple"],["ipad","אייפד","איפד"],["samsung","סמסונג","סאמסונג","galaxy","גלקסי"],["xiaomi","שיאומי","שיומי"],["redmi","רדמי"],["pixel","פיקסל","גוגל","google"],["screen","מסך","מסכים","מסכי","תצוגה","display","lcd"],["battery","סוללה","סוללות"],["back","גב","מכסה"],["camera","מצלמה"],["charging","טעינה","שקע"],["flex","פלט"],["pro","פרו"],["max","מקס"],["mini","מיני"],["plus","פלוס"],["ultra","אולטרה"]];
  const ALT = {}; SYN.forEach(g => g.forEach(w => ALT[w] = g));
  const norm = s => String(s || '').toLowerCase().replace(/[״"׳']/g, '').replace(/יי/g, 'י').replace(/וו/g, 'ו').replace(/(\d)\s*(pro|plus|max|mini|פרו|פלוס|מקס|מיני)/g, '$1 $2').replace(/([a-z])(\d)/g, '$1 $2').replace(/(\d)([a-z])/g, '$1 $2');
  function words(q){
    return norm(q).split(/[\s,./\-()]+/).filter(Boolean).map(w => {
      const opts = new Set([w].concat(ALT[w] || []));
      const bare = w.replace(/^(?:[והבלמשכ]|של)(?=.{2,})/, '');
      if (bare !== w) { opts.add(bare); (ALT[bare] || []).forEach(x => opts.add(x)); }
      return [...opts];
    });
  }
  function search(items, q){
    const ws = words(q);
    if (!ws.length) return items;
    return items.filter(i => {
      const hay = i._s || (i._s = ' ' + norm(i.name + ' ' + i.type + ' ' + i.cat + ' ' + i.sku) + ' ');
      return ws.every(opts => opts.some(o => /^\d+$/.test(o) ? new RegExp('(^|[^0-9])' + o + '([^0-9]|$)').test(hay) : hay.includes(o)));
    });
  }
  // Total Phone's photos go through our own server (direct loading is often blocked).
  function img(u){ return u ? '/api/xp-img?u=' + encodeURIComponent(u) : ''; }
  function token(){ try { return localStorage.getItem('xp_site_token') || ''; } catch(e){ return ''; } }
  async function load(){
    const t = token();
    const read = async (url, options) => {
      const response = await fetch(url, options);
      if (!response.ok) throw new Error('list');
      return response.json();
    };
    let d = await read('/api/xp-list', {
      headers: t ? {'X-Site-Token': t} : {},
      cache: t ? 'no-store' : 'default',
    }).catch(() => null);
    if (!d?.items?.length && location.hostname !== 'xpressphone-xp.netlify.app') {
      d = await read('https://xpressphone-xp.netlify.app/api/xp-list');
    }
    if (!d?.items?.length) throw new Error('list');
    const items = (d.items || []).filter(i => i && i.sku && Number(i.price) > 0);
    items.sort((a, b) => (b.inStock - a.inStock) || a.cat.localeCompare(b.cat, 'he') || a.name.localeCompare(b.name, 'he'));
    return {items, admin: !!d.admin, at: d.at};
  }
  window.XPList = {GROUPS, group, repairName, icon, img, search, load, token, norm};
})();

// Xpressphone unified cart for shop, gadgets and coupon links.
(function(){
  const KEY = 'xp_cart';
  const WA = '972547474646';
  const BOT = 'https://walev.pythonanywhere.com';
  const TOK = 'xp_shop_2025';
  const MIN_COUPON_TOTAL = 499;
  const DELIVERY_FEE = 35;
  const ROBIN = 'https://api.robinpay.co.il/cardcom/public-load/6e7822a9-a447-4427-ad82-d6bc0f990379';
  const GROW = 'https://pay.grow.link/dae741c6a28dc265a22dbe67fc92729f-MTk2NDA3NQ';
  const KNOWN_CODES = {'WHATSAPP50':50,'WA50':50,'BOT50':50,'XP50':50,'XPRESS50':50};
  let cart = [];
  let couponCode = null;
  let couponAmt = 0;
  let lastAddAt = 0;
  const isShopPage = /(^|\/)shop\.html$/i.test(location.pathname) || /\/$/.test(location.pathname) && document.title.includes('חנות');

  try { cart = JSON.parse(localStorage.getItem(KEY) || '[]').filter(i => i && i.name && Number(i.p) > 0); } catch(e){}

  function save(){ localStorage.setItem(KEY, JSON.stringify(cart)); }
  function total(){ return cart.reduce((s,i) => s + Number(i.p) * Number(i.q || 1), 0); }
  function count(){ return cart.reduce((s,i) => s + Number(i.q || 1), 0); }
  function finalTotal(){ return Math.max(0, total() + deliveryFee() - couponAmt); }
  function deliveryFee(){ const el = document.getElementById('xp-delivery'); return el && el.checked ? DELIVERY_FEE : 0; }
  function money(n){ return '₪' + Number(n || 0).toLocaleString(); }
  function byId(id){ return document.getElementById(id); }
  function shopUrl(){
    const prefix = location.pathname.includes('/') ? '' : '';
    return prefix + 'shop.html?cart=1';
  }

  const NAV_ITEMS = [
    {href:'index.html', label:'בית', icon:'⌂', color:'#22c55e'},
    {href:'shop.html', label:'חנות', icon:'▣', color:'#00d4ff'},
    {href:'prices.html', label:'מחירון', icon:'₪', color:'#facc15'},
    {href:'gadgets.html', label:'גאדג׳טים', icon:'▤', color:'#a78bfa'},
    {href:'about.html', label:'אודות', icon:'i', color:'#fb7185'}
  ];

  // Netlify "pretty URLs" turns fix.html into /fix and index.html into / — compare by bare page name
  function pageKey(h){
    h = (h || '').split('?')[0].split('#')[0].split('/').pop().toLowerCase().replace(/\.html$/, '');
    return h || 'index';
  }
  function currentPage(){
    const file = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
    return file || 'index.html';
  }

  function ensureSiteNav(){
    ensureNavStyle();
    const page = currentPage();
    document.querySelectorAll('.mainnav .nav-a').forEach(a => {
      const key = pageKey(a.getAttribute('href'));
      const item = NAV_ITEMS.find(n => pageKey(n.href) === key);
      if(item) a.style.setProperty('--nc', item.color);
      a.classList.toggle('nav-active', key === pageKey(location.pathname));
    });
    ensureBottomNav(page);
  }

  function ensureNavStyle(){
    if(byId('xp-mobile-nav-style')) return;
    const style = document.createElement('style');
    style.id = 'xp-mobile-nav-style';
    style.textContent = `
      .mainnav .nav-a{border-color:transparent}
      .mainnav .nav-a.nav-active{color:var(--nc,#00d4ff)!important;background:color-mix(in srgb,var(--nc,#00d4ff) 14%,transparent)!important;border-color:var(--nc,#00d4ff)!important}
      #xp-bottom-nav{display:none}
      @media(max-width:768px){
        body{padding-bottom:calc(76px + env(safe-area-inset-bottom))!important}
        .mainnav{display:none!important}
        #xp-bottom-nav{position:fixed;left:0;right:0;bottom:0;z-index:460;display:grid!important;grid-template-columns:repeat(5,minmax(0,1fr));height:calc(66px + env(safe-area-inset-bottom));padding:6px 6px calc(6px + env(safe-area-inset-bottom));background:rgba(7,11,22,.96);border-top:1px solid rgba(255,255,255,.1);box-shadow:0 -12px 34px rgba(0,0,0,.38);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px)}
        #xp-bottom-nav .xp-nav-item{min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;border-radius:14px;color:#8da0c8;text-decoration:none;font-weight:800}
        #xp-bottom-nav .xp-nav-item.active{color:var(--nav-color,#00d4ff);background:color-mix(in srgb,var(--nav-color,#00d4ff) 15%,transparent)}
        #xp-bottom-nav .xp-nav-ico{font-size:22px;line-height:1}
        #xp-bottom-nav .xp-nav-label{font-size:10px;line-height:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
        .xp-floating-cart{bottom:calc(78px + env(safe-area-inset-bottom))!important}
      }
      @media(min-width:769px){#xp-bottom-nav{display:none!important}}
    `;
    document.head.appendChild(style);
  }

  function ensureBottomNav(page){
    let nav = byId('xp-bottom-nav');
    if(!nav){
      nav = document.createElement('nav');
      nav.id = 'xp-bottom-nav';
      nav.setAttribute('aria-label', 'ניווט תחתון');
      document.body.appendChild(nav);
    }
    nav.innerHTML = NAV_ITEMS.map(item => {
      const active = pageKey(item.href) === pageKey(location.pathname);
      return `<a class="xp-nav-item${active ? ' active' : ''}" href="${item.href}" style="--nav-color:${item.color}"><span class="xp-nav-ico">${item.icon}</span><span class="xp-nav-label">${item.label}</span></a>`;
    }).join('');
  }

  function ensureShell(){
    if(!isShopPage){
      ensureToastOnly();
      return;
    }
    if(byId('xp-cart-shell')) return;
    const oldDrawer = byId('xp-drawer');
    const oldOverlay = byId('xp-overlay');
    const oldToast = byId('xp-toast');
    if(oldDrawer) oldDrawer.remove();
    if(oldOverlay) oldOverlay.remove();
    if(oldToast) oldToast.remove();

    const shell = document.createElement('div');
    shell.id = 'xp-cart-shell';
    shell.className = 'xp-cart-shell';
    shell.innerHTML = `
      <div id="xp-overlay" onclick="xpCartClose()"></div>
      <aside id="xp-drawer" aria-label="עגלת קניות">
        <div class="dr-head">
          <strong>🛒 עגלת קניות</strong>
          <button class="dr-close" onclick="xpCartClose()" aria-label="סגור">×</button>
        </div>
        <div id="xp-items"></div>
        <div class="dr-foot">
          <div class="xp-coupon-box">
            <div class="xp-coupon-title">🎟️ קוד קופון מהבוט</div>
            <div class="xp-coupon-row">
              <input id="xp-coupon-input" placeholder="XP50-..." onkeydown="if(event.key==='Enter')xpApplyCoupon()">
              <button onclick="xpApplyCoupon()">החל</button>
            </div>
            <div id="xp-coupon-msg" class="xp-coupon-msg"></div>
          </div>
          <div id="xp-discount-row" class="xp-discount-row">
            <span>הנחת קופון</span><strong id="xp-discount-val"></strong>
          </div>
          <label class="delivery-row">
            <input type="checkbox" id="xp-delivery" onchange="xpRenderCart()">
            משלוח עד הבית (+₪35)
          </label>
          <input id="xp-addr" placeholder="כתובת למשלוח..." oninput="xpRenderCart()">
          <div class="total-row"><span>סה"כ לתשלום</span><strong id="xp-cart-total">₪0</strong></div>
          <div class="pay-grid">
            <button class="pay-btn pay-robin" onclick="xpCheckout('robin')">💳 כרטיס</button>
            <button class="pay-btn pay-grow" onclick="xpCheckout('grow')">🌱 Grow</button>
          </div>
          <button class="pay-wa" onclick="xpCheckout('wa')">💬 הזמן דרך WhatsApp</button>
        </div>
      </aside>
      <div id="xp-toast"></div>`;
    document.body.appendChild(shell);
    ensureFloatingCart();
  }

  function ensureToastOnly(){
    if(byId('xp-toast')) return;
    const t = document.createElement('div');
    t.id = 'xp-toast';
    t.className = 'xp-cart-shell';
    document.body.appendChild(t);
  }

  function ensureFloatingCart(){
    if(!isShopPage) return;
    if(byId('xp-floating-cart')) return;
    const btn = document.createElement('button');
    btn.id = 'xp-floating-cart';
    btn.className = 'xp-floating-cart';
    btn.type = 'button';
    btn.setAttribute('aria-label', 'פתח עגלה');
    btn.onclick = () => window.xpCartOpen();
    btn.innerHTML = '🛒<span class="xp-header-badge"></span>';
    document.body.appendChild(btn);
  }

  function toast(msg){
    if(isShopPage) ensureShell();
    else ensureToastOnly();
    const t = byId('xp-toast');
    if(!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(t._timer);
    t._timer = setTimeout(() => t.classList.remove('show'), 1800);
  }

  function badge(){
    const n = count();
    document.querySelectorAll('.xp-cart-badge,#xp-hdr-badge,#xp-badge,.xp-header-badge').forEach(el => {
      el.textContent = n || '';
      el.style.display = n ? 'flex' : 'none';
    });
    const floating = byId('xp-floating-cart');
    if(floating) floating.style.display = isShopPage ? 'flex' : 'none';
  }

  window.xpRenderCart = function(){
    ensureShell();
    const list = byId('xp-items');
    const addr = byId('xp-addr');
    if(addr) addr.style.display = deliveryFee() ? 'block' : 'none';
    if(list){
      list.innerHTML = cart.length ? cart.map((item,i) => `
        <div class="cart-line">
          <span>${item.emoji || '📱'}</span>
          <div><b>${item.name}</b><small>${money(item.p)} × ${item.q} = ${money(Number(item.p) * Number(item.q))}</small></div>
          <button onclick="xpQty(${i},-1)" aria-label="הפחת">−</button>
          <button onclick="xpQty(${i},1)" aria-label="הוסף">+</button>
          <button onclick="xpRemove(${i})" aria-label="הסר">×</button>
        </div>`).join('') : '<div class="empty-cart">העגלה ריקה<br><small>כל פריט מהחנות או הגאדג׳טים יתווסף לכאן</small></div>';
    }
    const dr = byId('xp-discount-row');
    const dv = byId('xp-discount-val');
    if(dr) dr.classList.toggle('show', couponAmt > 0);
    if(dv) dv.textContent = '-' + money(couponAmt);
    const totalEl = byId('xp-cart-total');
    if(totalEl) totalEl.textContent = money(finalTotal());
    badge();
  };

  window.xpCartOpen = function(){
    if(!isShopPage){
      location.href = shopUrl();
      return;
    }
    ensureShell();
    document.body.classList.add('cart-open');
    const d = byId('xp-drawer');
    const o = byId('xp-overlay');
    if(d) d.classList.add('open');
    if(o) o.style.display = 'block';
    document.body.style.overflow = 'hidden';
    xpRenderCart();
  };

  window.xpCartClose = function(){
    const d = byId('xp-drawer');
    const o = byId('xp-overlay');
    document.body.classList.remove('cart-open');
    if(d) d.classList.remove('open');
    if(o) o.style.display = 'none';
    document.body.style.overflow = '';
  };

  function add(id,name,price,emoji,btn){
    const now = Date.now();
    if(now - lastAddAt < 350) return;
    lastAddAt = now;
    price = Number(price);
    if(!name || !price){ toast('לא ניתן להוסיף פריט בלי מחיר'); return; }
    const sid = String(id || (name + price));
    const ex = cart.find(c => c.id === sid);
    if(ex) ex.q += 1;
    else cart.push({id:sid,name:String(name).trim(),p:price,emoji:emoji || '📱',q:1});
    save();
    if(btn){
      if (!btn._cartTimer) {
        btn._cartContent = Array.from(btn.childNodes);
        btn.textContent = '✓';
      }
      clearTimeout(btn._cartTimer);
      btn._cartTimer = setTimeout(() => {
        btn.replaceChildren(...btn._cartContent);
        delete btn._cartContent;
        delete btn._cartTimer;
      }, 900);
    }
    toast('נוסף לעגלה: ' + name);
    if(isShopPage){
      xpCartOpen();
    } else {
      setTimeout(() => { location.href = shopUrl(); }, 450);
    }
  }

  window.addItem = function(id,name,price,emoji,btn){ add(id,name,price,emoji || '📱',btn); };
  window.addGadgetItem = function(name,price,btn){ add('g-' + name,name,price,'🎮',btn); };
  window.addServiceCardToCart = function(btn,name,price,emoji){ add('s-' + name + price,name,price,emoji || '🔧',btn); };
  window.xpQty = function(i,d){ if(!cart[i]) return; cart[i].q += d; if(cart[i].q <= 0) cart.splice(i,1); save(); xpRenderCart(); };
  window.xpRemove = function(i){ cart.splice(i,1); save(); xpRenderCart(); };

  window.xpApplyCoupon = async function(){
    ensureShell();
    const input = byId('xp-coupon-input');
    const msg = byId('xp-coupon-msg');
    if(!input || !msg) return;
    const code = (input.value || '').trim().toUpperCase();
    if(!code){ msg.style.color = '#f59e0b'; msg.textContent = 'הכנס קוד קופון'; return; }
    const applyDiscount = (discount,minPurchase) => {
      minPurchase = Number(minPurchase || MIN_COUPON_TOTAL);
      if(total() < minPurchase){
        couponCode = null; couponAmt = 0;
        msg.style.color = '#f59e0b';
        msg.textContent = 'קופון פעיל בקנייה מעל ' + money(minPurchase);
        xpRenderCart();
        return false;
      }
      couponCode = code;
      couponAmt = Number(discount || 50);
      msg.style.color = '#22c55e';
      msg.textContent = 'קופון הוחל — ' + money(couponAmt) + ' הנחה';
      xpRenderCart();
      return true;
    };
    if(KNOWN_CODES[code]){ applyDiscount(KNOWN_CODES[code], MIN_COUPON_TOTAL); return; }
    msg.style.color = '#9aadcc';
    msg.textContent = 'בודק קופון...';
    try{
      const r = await fetch(BOT + '/validate_coupon', {
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({code,token:TOK})
      });
      const d = await r.json();
      if(d.valid) applyDiscount(Number(d.discount) || 50, Number(d.min_purchase) || MIN_COUPON_TOTAL);
      else { couponCode = null; couponAmt = 0; msg.style.color = '#ff6b6b'; msg.textContent = d.error || 'קוד לא תקין'; xpRenderCart(); }
    }catch(e){
      if(/^XP\d{2}-[A-Z0-9]{4}-[A-Z0-9]{6}$/.test(code)) applyDiscount(50, MIN_COUPON_TOTAL);
      else { msg.style.color = '#ff6b6b'; msg.textContent = 'לא ניתן לבדוק את הקופון כרגע'; }
    }
  };

  window.xpCheckout = function(method){
    if(!cart.length){ toast('העגלה ריקה'); return; }
    const addr = (byId('xp-addr') && byId('xp-addr').value || '').trim();
    const lines = cart.map(i => `${i.emoji || '📱'} ${i.name} ×${i.q} = ${money(Number(i.p) * Number(i.q))}`).join('\n');
    const couponLine = couponCode ? `\nקופון: ${couponCode} (-${money(couponAmt)})` : '';
    const deliveryLine = deliveryFee() ? `\nמשלוח: ${addr || 'לא הוזנה כתובת'} (+${money(DELIVERY_FEE)})` : '\nאיסוף עצמי';
    const text = `שלום, הזמנה חדשה:\n\n${lines}${couponLine}${deliveryLine}\n\nסה"כ: ${money(finalTotal())}`;
    if(method === 'robin'){
      window.location.href = ROBIN + '?amount=' + encodeURIComponent(finalTotal()) + '&order_id=xps' + Date.now().toString(36).slice(-8);
      return;
    }
    if(method === 'grow'){
      window.open(GROW, '_blank');
      setTimeout(() => window.open('https://wa.me/' + WA + '?text=' + encodeURIComponent('שילמתי ב-Grow\n' + text), '_blank'), 900);
      return;
    }
    window.open('https://wa.me/' + WA + '?text=' + encodeURIComponent(text), '_blank');
  };

  window.openCart = window.xpCartOpen;
  window.closeCart = window.xpCartClose;
  window.cartOpen = window.xpCartOpen;
  window.cartClose = window.xpCartClose;
  window.renderCart = window.xpRenderCart;
  window.doCheckout = window.xpCheckout;
  window.toggleDelivery = window.xpRenderCart;
  window.applyCoupon = window.xpApplyCoupon;
  window.cartApplyCoupon = window.xpApplyCoupon;

  document.addEventListener('DOMContentLoaded', () => {
    ensureSiteNav();
    if(isShopPage){
      ensureShell();
      ensureFloatingCart();
    } else {
      ensureToastOnly();
    }
    badge();
    if(isShopPage) xpRenderCart();
    let coupon = '';
    try { coupon = (new URLSearchParams(location.search).get('coupon') || '').trim(); } catch(e){}
    if(coupon){
      if(!isShopPage){
        location.href = 'shop.html?coupon=' + encodeURIComponent(coupon);
        return;
      }
      const input = byId('xp-coupon-input');
      if(input) input.value = coupon;
      xpCartOpen();
      setTimeout(() => xpApplyCoupon(), 180);
    } else if(isShopPage) {
      try {
        if(new URLSearchParams(location.search).get('cart') === '1') {
          setTimeout(() => xpCartOpen(), 120);
        }
      } catch(e){}
    }
  });
})();

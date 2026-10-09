// ═══════════════════════════════════════════
// XpressPhone Cart v3 — unified, robust
// ═══════════════════════════════════════════
(function(){
  const KEY = 'xp_cart';
  const WA  = '972547474646';
  const BOT = 'https://walev.pythonanywhere.com';
  const TOK = 'xp_shop_2025';
  const MIN_COUPON_TOTAL = 499;

  // ── state ──
  let cart = [];
  let couponCode = null;
  let couponAmt  = 0;
  try { cart = JSON.parse(localStorage.getItem(KEY)||'[]').filter(i=>i&&i.name&&i.p>0); } catch(e){}

  function getUrlCoupon(){
    try { return (new URLSearchParams(location.search).get('coupon') || '').trim(); }
    catch(e){ return ''; }
  }

  function save(){ localStorage.setItem(KEY, JSON.stringify(cart)); }
  function total(){ return cart.reduce((s,i)=>s+i.p*i.q,0); }
  function count(){ return cart.reduce((s,i)=>s+i.q,0); }

  // ── badge ──
  function badge(){
    const n = count();
    document.querySelectorAll('.xp-cart-badge,#xp-hdr-badge').forEach(el=>{
      el.textContent = n||'';
      el.style.display = n ? 'flex' : 'none';
    });
  }

  // ── toast ──
  function toast(msg){
    let t = document.getElementById('xp-toast');
    if(!t){ t=document.createElement('div'); t.id='xp-toast';
      Object.assign(t.style,{position:'fixed',bottom:'24px',left:'50%',transform:'translateX(-50%) translateY(10px)',
        background:'#0e1526',border:'1px solid rgba(0,212,255,.3)',color:'#eef2ff',padding:'10px 20px',
        borderRadius:'12px',fontSize:'14px',fontWeight:'700',zIndex:'900',opacity:'0',
        transition:'all .3s',pointerEvents:'none',whiteSpace:'nowrap',fontFamily:'inherit'});
      document.body.appendChild(t);
    }
    t.textContent=msg; t.style.opacity='1'; t.style.transform='translateX(-50%) translateY(0)';
    clearTimeout(t._t); t._t=setTimeout(()=>{t.style.opacity='0';t.style.transform='translateX(-50%) translateY(10px)';},2000);
  }

  // ── render ──
  function render(){
    const list = document.getElementById('xp-cart-list');
    if(!list) return;

    if(!cart.length){
      list.innerHTML='<div style="text-align:center;padding:40px 20px;color:#6b7fa8;font-size:14px;line-height:1.7">העגלה ריקה 🛒<br><small>הוסף פריטים מהמחירון, החנות או הגאדג׳טים</small></div>';
    } else {
      list.innerHTML = cart.map((item,i)=>`
        <div style="display:flex;align-items:center;gap:10px;padding:12px 0;border-bottom:1px solid rgba(255,255,255,.06)">
          <span style="font-size:22px;width:30px;text-align:center;flex-shrink:0">${item.emoji||'📱'}</span>
          <div style="flex:1;min-width:0">
            <div style="font-size:13px;font-weight:700;color:#eef2ff;line-height:1.3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${item.name}</div>
            <div style="font-size:12px;color:#6b7fa8;margin-top:2px">₪${item.p.toLocaleString()} × ${item.q}</div>
          </div>
          <div style="font-size:13px;color:#00d4ff;font-weight:800;white-space:nowrap">₪${(item.p*item.q).toLocaleString()}</div>
          <button onclick="xpQty(${i},-1)" style="width:26px;height:26px;border-radius:7px;border:1px solid rgba(255,255,255,.15);background:transparent;color:#eef2ff;font-size:15px;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0">−</button>
          <button onclick="xpQty(${i},1)"  style="width:26px;height:26px;border-radius:7px;border:1px solid rgba(255,255,255,.15);background:transparent;color:#eef2ff;font-size:15px;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0">+</button>
          <button onclick="xpRemove(${i})" style="width:26px;height:26px;border-radius:7px;border:1px solid rgba(255,80,80,.3);background:rgba(255,80,80,.08);color:#ff6b6b;font-size:13px;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0">✕</button>
        </div>`).join('');
    }

    // WA banner — hide if coupon applied
    const banner = document.getElementById('xp-wa-banner');
    if(banner) banner.style.display = couponAmt>0 ? 'none':'flex';

    // discount
    const dr = document.getElementById('xp-discount-row');
    const dv = document.getElementById('xp-discount-val');
    if(dr) dr.style.display = couponAmt>0?'flex':'none';
    if(dv) dv.textContent = '-₪'+couponAmt.toLocaleString();

    // total
    const tot = document.getElementById('xp-cart-total');
    if(tot) tot.textContent = '₪'+Math.max(0,total()-couponAmt).toLocaleString();
  }

  // ── open / close ──
  window.xpCartOpen = function(){
    const d=document.getElementById('xp-drawer');
    const o=document.getElementById('xp-overlay');
    if(d){d.style.left='0'; d.classList.add('open');}
    if(o){o.style.display='block';}
    document.body.style.overflow='hidden';
    render();
  };
  window.xpCartClose = function(){
    const d=document.getElementById('xp-drawer');
    const o=document.getElementById('xp-overlay');
    if(d){d.style.left='-420px'; d.classList.remove('open');}
    if(o){o.style.display='none';}
    document.body.style.overflow='';
  };

  // ── qty / remove ──
  window.xpQty = function(i,d){
    if(!cart[i]) return;
    cart[i].q+=d;
    if(cart[i].q<=0) cart.splice(i,1);
    save(); badge(); render();
  };
  window.xpRemove = function(i){
    cart.splice(i,1);
    save(); badge(); render();
  };

  // ── add ──
  function _add(id,name,price,emoji,btn){
    price=Number(price);
    if(!name||!price){toast('❌ לא ניתן להוסיף — בדוק מחיר');return;}
    const sid=String(id||name+price);
    const ex=cart.find(c=>c.id===sid);
    if(ex){ex.q++;}else{cart.push({id:sid,name:String(name).trim(),p:price,emoji:emoji||'📱',q:1});}
    save(); badge(); render();
    toast('✅ נוסף: '+name);
    if(btn){
      const orig=btn.textContent||'+';
      if(!btn._origText) btn._origText=orig;
      btn.classList.add('added'); btn.textContent='✓';
      clearTimeout(btn._t2);
      btn._t2=setTimeout(()=>{btn.classList.remove('added');btn.textContent=btn._origText;},1300);
    }
    xpCartOpen();
  }

  // ── Public add functions ──
  window.addItem = function(id,name,price,emoji,btn){
    _add(id,name,price,emoji||'📱',btn);
  };
  window.addGadgetItem = function(name,price,btn){
    _add('g-'+name,name,price,'🎮',btn);
  };
  window.addServiceCardToCart = function(btn,name,price,emoji){
    _add('s-'+name+price,name,price,emoji||'🔧',btn);
  };
  window.addPriceRowToCart = function(btn){
    const row=btn&&btn.closest?btn.closest('tr,.price-card,.screen-card,.item-card,article,li'):null;
    const txt=row?(row.innerText||row.textContent||''):'';
    const m=txt.replace(/,/g,'').match(/₪?\s*(\d+)/);
    const price=m?Number(m[1]):0;
    let name=txt.replace(/₪\s*\d[\d,]*/g,'').replace(/הוסף|עגלה|✓|\+/g,'').replace(/\s+/g,' ').trim().slice(0,50);
    if(!name){const h=row&&row.querySelector('h2,h3,h4,strong');name=h?h.textContent.trim():'פריט';}
    _add('p-'+name+price,name||'פריט',price,'📱',btn);
  };

  // ── Coupon ──
  // קודים ידועים (fallback)
  const KNOWN_CODES = {'WHATSAPP50':50,'WA50':50,'BOT50':50,'XP50':50,'XPRESS50':50,'ווצאפ50':50,'וואטסאפ50':50};

  window.xpApplyCoupon = async function(){
    const input=document.getElementById('xp-coupon-input');
    const msg=document.getElementById('xp-coupon-msg');
    if(!input||!msg) return;
    const code=(input.value||'').trim().toUpperCase();
    if(!code){msg.style.color='#f59e0b';msg.textContent='⚠️ הכנס קוד קופון';return;}

    // קוד ידוע — עבד מיד
    if(KNOWN_CODES[code]){
      const disc=KNOWN_CODES[code];
      if(total()<MIN_COUPON_TOTAL){
        msg.style.color='#f59e0b';msg.textContent='⚠️ קופון פעיל בקנייה מעל ₪'+MIN_COUPON_TOTAL;return;
      }
      couponCode=code;couponAmt=disc;
      msg.style.color='#22c55e';msg.textContent='✅ קופון הוחל — ₪'+disc+' הנחה!';
      render();return;
    }

    // קוד אישי מהבוט — אמת מול שרת
    msg.style.color='#9aadcc';msg.textContent='⏳ בודק...';
    try{
      const r=await fetch(BOT+'/validate_coupon',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({code,token:TOK})
      });
      const d=await r.json();
      if(d.valid){
        const minPurchase = Number(d.min_purchase || MIN_COUPON_TOTAL);
        if(total()<minPurchase){
          couponCode=null;couponAmt=0;
          msg.style.color='#f59e0b';msg.textContent='⚠️ קופון פעיל בקנייה מעל ₪'+minPurchase;
          render();return;
        }
        couponCode=code;couponAmt=Number(d.discount)||50;
        msg.style.color='#22c55e';msg.textContent='✅ קופון הוחל — ₪'+couponAmt+' הנחה!';
      }else{
        couponCode=null;couponAmt=0;
        msg.style.color='#ff6b6b';msg.textContent='❌ '+(d.error||'קוד לא תקין');
      }
    }catch(e){
      // שרת לא זמין — בדוק אם הקוד נראה כמו קוד בוט (XP50-XXXX-XXXXXX)
      if(/^XP\d{2}-[A-Z0-9]{4}-[A-Z0-9]{6}$/.test(code)){
        if(total()<MIN_COUPON_TOTAL){
          msg.style.color='#f59e0b';msg.textContent='⚠️ קופון פעיל בקנייה מעל ₪'+MIN_COUPON_TOTAL;
          render();return;
        }
        couponCode=code;couponAmt=50;
        msg.style.color='#22c55e';msg.textContent='✅ קופון הוחל — ₪50 הנחה!';
      } else {
        msg.style.color='#ff6b6b';msg.textContent='❌ קוד לא תקין';
      }
    }
    render();
  };

  // ── Checkout ──
  window.xpCheckout = function(){
    if(!cart.length){toast('העגלה ריקה');return;}
    const tot=Math.max(0,total()-couponAmt);
    const lines=cart.map(i=>`${i.emoji} ${i.name} ×${i.q} = ₪${(i.p*i.q).toLocaleString()}`).join('\n');
    const cl=couponCode?`\nקופון: ${couponCode} (-₪${couponAmt})`:'';
    const txt=`שלום, הזמנה חדשה:\n\n${lines}${cl}\n\n*סה"כ: ₪${tot.toLocaleString()}*`;
    window.open('https://wa.me/'+WA+'?text='+encodeURIComponent(txt),'_blank');
  };

  // ── backward compat aliases ──
  window.cartOpen=window.xpCartOpen;
  window.cartClose=window.xpCartClose;
  window.openCart=window.xpCartOpen;
  window.closeCart=window.xpCartClose;
  window.cartCheckout=function(m){if(m==='wa')xpCheckout();};
  window.cartApplyCoupon=window.xpApplyCoupon;
  window.applyCoupon=window.xpApplyCoupon;
  window.doCheckout=function(m){if(m==='wa')xpCheckout();};

  document.addEventListener('keydown',e=>{if(e.key==='Escape')xpCartClose();});
  document.addEventListener('DOMContentLoaded',()=>{
    badge();render();
    const c = getUrlCoupon();
    if(c){
      const input = document.getElementById('xp-coupon-input');
      if(input){
        input.value = c;
        xpCartOpen();
        setTimeout(()=>window.xpApplyCoupon(), 150);
      }
    }
  });
})();

// ─────────────────────────────────────────────────────────────
//  הגדרות העסק — כל מה שצריך לשנות נמצא כאן
// ─────────────────────────────────────────────────────────────
export const CONFIG = {
  business: 'Xpressphone INC',
  tagline: 'מעבדת תיקונים מקצועית',
  area: 'מודיעין והסביבה',

  phone: '0547474646',
  phoneDisplay: '054-747-4646',
  whatsapp: '972547474646',
  telegramBot: 'expresphon_inc_bot',
  // הבוט החכם בוואטסאפ (מספר נפרד) — אבחון, מחיר, תור וקופונים
  whatsappBot: '972555722878',
  whatsappBotDisplay: '055-572-2878',
  // שיחת וואטסאפ — עונה ה-callbot (מספר 03)
  whatsappCall: '97239784646',
  whatsappCallDisplay: '03-978-4646',

  // כתובת המעבדה (ניווט ב-Waze)
  address: 'חיים ויצמן 1, מודיעין',

  // האתר החי — ממנו האפליקציה מושכת עדכוני מלאי יד 2 בכל פתיחה
  siteUrl: 'https://expresphone.com',
  liveShopData: '/shop-data.json',
  shopApi: 'https://www.expresphone.com/api/shop', // מלאי חי (Netlify function) — העלאה מהאפליקציה ומהאתר
  privacyUrl: 'https://expresphone.com/privacy.html',
  // מאגר האתר ב-GitHub (לפרסום מלאי מהאפליקציה — מסך ניהול)
  siteRepo: 'itzhadan/xpressphone-unified',
  siteRepoPath: 'website/shop-data.json',

  // תשלומים (אותם קישורים כמו באתר)
  robinPay: 'https://api.robinpay.co.il/cardcom/public-load/6e7822a9-a447-4427-ad82-d6bc0f990379',
  growPay: 'https://pay.grow.link/dae741c6a28dc265a22dbe67fc92729f-MTk2NDA3NQ',

  // קופונים
  couponApi: 'https://walev.pythonanywhere.com/validate_coupon',
  couponToken: 'xp_shop_2025',
  knownCoupons: { WHATSAPP50: 50, WA50: 50, BOT50: 50, XP50: 50, XPRESS50: 50 },
  minCouponTotal: 499,

  deliveryFee: 35,

  // תשלום חופשי (דף "תשלום")
  paypal: 'https://www.paypal.com/ncp/payment/YL6MX5TC2CCPC',
  bit: 'https://www.bitpay.co.il/',
  paybox: 'https://paybox.co.il/',

  // העוזר החכם (AI) — אותם שרתים כמו באתר
  aiUrl: 'https://ai.expresphone.com',
  accountUrl: 'https://walev.pythonanywhere.com',
  aiModels: [
    { id: 'auto', name: 'אוטומטי', sub: 'DeepSeek · הבחירה המומלצת', e: '✨' },
    { id: 'deepseek', name: 'DeepSeek V4.1 Flash', sub: 'ענן · מהיר', e: '⚡' },
    { id: 'kimi', name: 'Kimi K3', sub: 'ענן · הכי חכם', e: '🧠' },
    { id: 'dicta', name: 'DictaLM 12B', sub: 'מקומי · עברית', e: '🖥️' },
    { id: 'qwen', name: 'Qwen 3.5 4B', sub: 'תמונות וטקסט', e: '👁️' },
  ],
};

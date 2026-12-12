// Xpressphone's common repairs (fixed prices, not from Total Phone). The ONE place to change them:
// the price-list page (prices.html), the site/app AI and the WhatsApp bot (/api/tp-prices) and the Callbot (/api/xp-list) all read this.
// price = lowest price (for the cart); priceText = what customers see.
export const SERVICES = [
  { sku: "SRV-CORROSION", name: "ניקוי קורוזיה / לחות", emoji: "💧", price: 249, priceText: "₪249",
    note: "ללא אחריות · אם נדרשת החלפת חלק — 50% הנחה על הניקוי", img: "iphone-water-repair.jpeg",
    words: ["קורוזיה", "לחות", "נזקי מים", "נזק מים", "נפל למים", "נרטב", "רטוב", "water", "corrosion"] },
  { sku: "SRV-CHARGING-PORT", name: "החלפת שקע טעינה", emoji: "🔌", price: 250, priceText: "₪250 – ₪450",
    note: "לפי דגם · כולל חלק ועבודה", img: "iphone-finished.jpeg",
    words: ["שקע טעינה", "שקע", "לא נטען", "לא טוען", "charging port"] },
  { sku: "SRV-SENSOR", name: "החלפת חיישן", emoji: "📡", price: 289, priceText: "₪289 – ₪489",
    note: "חיישן קרבה / Face ID / אחר · לפי דגם", img: "iphone-board-repair.jpeg",
    words: ["חיישן", "פייס איידי", "face id", "faceid", "חיישן קרבה", "sensor"] },
  { sku: "SRV-SPEAKER", name: "החלפת מסרק / רמקול", emoji: "🔊", price: 389, priceText: "₪389",
    note: "כולל חלק ועבודה", img: "iphone-wireless-coil.jpeg",
    words: ["מסרק", "רמקול", "לא שומעים", "speaker"] },
  { sku: "SRV-DATA-TRANSFER", name: "העברת נתונים", emoji: "📲", price: 299, priceText: "₪299 / ₪399",
    note: "ללא היסטוריית WhatsApp ₪299 · עם היסטוריית WhatsApp ₪399", img: "iphone-data-transfer.jpeg",
    words: ["העברת נתונים", "העברת מידע", "העברת וואטסאפ", "העברת ווטסאפ", "גיבוי", "שחזור", "נתונים", "data transfer"] },
];

// Same shape as a price-list row (sku, name, type, cat, price, inStock), so every reader can show it as is.
export const serviceRow = s => ({ sku: s.sku, name: s.name, type: `${s.priceText} · ${s.note}`, cat: "תיקונים נפוצים", img: "/" + s.img, price: s.price, priceText: s.priceText, note: s.note, emoji: s.emoji, words: s.words, inStock: true, service: true });
export const servicesFor = q => {
  const t = String(q || "").toLowerCase();
  return SERVICES.filter(s => s.words.some(w => t.includes(w.toLowerCase()))).map(serviceRow);
};

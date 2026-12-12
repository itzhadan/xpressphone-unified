# הנקמות שלי · revenge.expresphone.com

אתר הנקמות עם BONI AI.

## מבנה
- `site/` – האתר (קובץ אחד `index.html` + אייקון ו-manifest למסך הבית).
  פרוס ב-Netlify בפרויקט `singular-douhua-54cbee`, דומיין `revenge.expresphone.com` (CNAME ב-Cloudflare, DNS only).
  פריסה: Netlify → Deploys → גרירת zip של התיקייה `site/`.
- `worker/worker.js` – שרת החשבונות והסנכרון: Cloudflare Worker `nekamot-api`
  (`https://nekamot-api.itzhadan.workers.dev`), מאגר KV `nekamot` מחובר בשם `DB`.
  נתיבים: `/signup`, `/login`, `/data` (GET/PUT), `/pin`, `/logout`. קודים נשמרים ב-PBKDF2, 5 ניסיונות שגויים = נעילה ל-15 דקות.

## BONI AI
פונה ל-`https://ai.expresphone.com/api/ai` עם `client: "revenge-web"` (ערוץ עם מתג ב-Control AI).
כשהערוץ כבוי או שהשרת לא עונה – ממליץ מהארסנל המובנה באתר.

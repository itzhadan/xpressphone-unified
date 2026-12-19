# בוט Walev — קוד התיקונים ונוהל העבודה

זהו המיקום שסוכם לקוד הבוט: `itzhadan/xpressphone-unified/server/walev`.
שינויים עתידיים במודולים האלה יבוצעו כאן, ייבדקו ויישמרו ב־commit שיועלה למאגר.
הוראות העבודה לסוכנים מופיעות ב־`AGENTS.md`.

## מה נשמר כאן

| קובץ | תפקיד |
| --- | --- |
| `policy_flow.py` | הרשאה, קריאת רישיון, השלמת פרטים, סיכום ואישור לפני הפקת דוגמת PDF |
| `policy_admin.py` | הוספת מורשים, החלפת קוד וביטול הרשאה, עם בדיקת אדמין בכל פעולה |
| `configure_policy_user.py` | חלופת מסוף להגדרת קוד בלי להציגו |
| `license_ocr.py` | בחירת קריאה ישירה מ־PDF דיגיטלי או זיהוי מקומי מתמונה |
| `license_pdf.py` | חילוץ טקסט ממבנה ה־PDF הנתמך ואימות התאמה בין הטופס לספח |
| `license_vision.py` | גיבוי תמונות אופציונלי ל־OpenAI לאחר הסכמה מפורשת |
| `configure_policy_vision.py` | הגדרת המפתח ישירות בשרת בהקלדה מוסתרת |
| `israeli_license.py` | זיהוי מתמונה, אימות קריאות ספרתיות וחילוץ פרטי הרכב |
| `license_preprocess.py` | ניסיונות סיבוב, יישור והדגשת צבע דהוי בתוך השרת |
| `test_*.py` | בדיקות עם נתונים סינתטיים, בלי פרטי לקוחות |

גרסת הבסיס שוחזרה מהקבצים והתיקונים שנכתבו בשיחה הזו. הגיבובים המקוריים של
`policy_flow.py` ו־`israeli_license.py` הושוו לחבילת התיקון שהותקנה,
ונבדקה גם התאמת גרסת המקור של `license_ocr.py` לפני הוספת קורא ה־PDF.
תיקוני הקריאה החדשים, תוצאות הבדיקות והמגבלות מתועדים ב־`OCR_VALIDATION.md`.

לפני האישור להפקה מוצגת השוואה לערכי הקריאה המקוריים שנשמרו בשיחה: התאמה
לקריאה האוטומטית, שינוי של המשתמש, או פרט שלא נקרא ולכן לא אומת. ערכי
הסכום ושאר הגדרות הטופס מסומנים כהגדרות ואינם מוצגים כמידע מאומת ברישיון.
זו אינה בדיקה חזותית עצמאית של המסמך ואינה הוכחה שה־OCR נכון. שיחה ישנה
שכבר הגיעה לאישור תקבל תחילה את ההשוואה ותצטרך לאשר פעם נוספת.

## שיפור תמונות בתוך PythonAnywhere

כאשר חסרים מספר רכב, שלדה או שם, הקורא מנסה גם סיבוב של 90/180/270 מעלות,
יישור לפי שיפוע פס כותרת מזוהה והדגשת צבע דהוי. ניסיונות חדשים מתחילים רק
בחלון של 35 שניות; קריאת OCR שכבר התחילה יכולה להימשך מעבר לחלון זה. אין
יצירת אותיות או השלמת פיקסלים מלאכותית. פרטים מרכבים שונים אינם מתמזגים,
וסתירה בין ערכי אותו שדה נשארת להשלמה ידנית. תקלה בניסיון נוסף משמרת את
הקריאה שכבר התקבלה. התהליך כולו רץ בשרת ואינו דורש מחשב לקוח פועל.

63 בדיקות אוטומטיות עברו. בדיקה מקומית עם Tesseract אמיתי קראה שוב 11 שדות
כולל שם, זהות ושלדה מצילום המסך הקודם לאחר סיבוב של 90 מעלות. צילום הנייר
המסובב עם קיפול עדיין לא נקרא בצורה שימושית. נבדק גם מודל Qwen3-VL מקומי
במחשב: הוא לא סיפק שם אמין והגיע למגבלת הפלט; הוא לא שולב בבוט. לא הותקן
חיבור למחשב אישי, ואין תלות במחשב או נתיבי רשת חדשים לקורא מקומי.

## גיבוי OpenAI לצילומים קשים

המשתמש אישר בשיחה לשלוח רישיונות ל־OpenAI לצורך הקריאה. השירות כבוי כברירת
מחדל, ומופעל רק כשמוגדרים `POLICY_VISION_ENABLED=true` ומפתח `OPENAI_API_KEY`
בסביבת השרת או ב־`bot_secrets.json`. אין להעביר מפתח בשיחה או לשמור אותו ב־Git.
הרץ בשרת `venv/bin/python configure_policy_vision.py` והקלד את המפתח בהנחיה
המוסתרת. סקריפט ההגדרה משמר את שאר ההגדרות ושומר את הקובץ בהרשאות 0600.

אחרי קריאה מקומית חלקית או כושלת, נשלחת תמונת המסמך ל־Responses API של
OpenAI עם `store=false`, פלט במבנה קבוע וללא כלי חיפוש. ב־PDF נשלחת תמונה
של העמוד הראשון בלבד. יש עלות API; אין כאן הבטחה לאפס שמירה בצד הספק.
מודל ברירת המחדל הוא `gpt-4.1`, ניתן להגדרה ב־`POLICY_VISION_MODEL`.
נדרשת הסכמה בין שתי קריאות לכל ערך ונדרש מספר רכב משותף. סתירה בזהות הרכב
עוצרת את המיזוג; ערך אחר שסותר קריאה מקומית נשאר להשלמה. אין הסקה של סכומי
ביטוח. השוואת האישור ממשיכה לציין שהקריאה האוטומטית עלולה לטעות.

56 בדיקות אוטומטיות עברו. קריאות השירות בבדיקות מדומות ולא הועלה מסמך לקוח
לבדיקה חיה בשלב זה, מפני שמפתח OpenAI טרם הוגדר. צילום הנייר המסובב עדיין
אינו מקרה שהוכח כמוצלח; אין לפרסם אותו כמתוקן לפני בדיקת שירות אמיתית.

התיעוד הרשמי ששימש לחיבור:
[תמונות](https://developers.openai.com/api/docs/guides/images-vision?api-mode=responses),
[פלט מובנה](https://developers.openai.com/api/docs/guides/structured-outputs),
[המודל](https://developers.openai.com/api/docs/models/gpt-4.1).

זו שמירת מודולי התיקונים, לא העתק מלא של השרת הפעיל. `app.py` הפעיל,
`policy_renderer.py`, תמונת הרקע, הגופנים ונתוני השפות של Tesseract לא היו
זמינים בתיקיית העבודה לאחר המעבר למחשב החדש ולכן לא נוצרו עבורם תחליפים.
קובץ `website/app.py` שייך לרכיב אחר במאגר ואינו תחליף מאומת לבוט הזה.
הקבצים הקיימים `xp_site.py`, `xp_export.py` ו־`cloudflare/` נשארים במקומם.

## שילוב בשרת הקיים

היעד הקיים ב־PythonAnywhere הוא `/home/walev/walev_whatsapp_bot`.
השילוב שכבר בוצע ב־`app.py` צריך להמשיך להעביר:

- הודעות טקסט למסלול ניהול האדמין לפני מסלול הפוליסה ולפני AI.
- הודעות טקסט למסלול הפוליסה דרך `handle_policy_text`.
- תמונות ו־PDF דרך `handle_policy_media`, עם הורדה מורשית ומוגבלת בגודל.
- הרשאות ניהול באמצעות `is_admin_wa`, שנבדק גם אחרי תחילת השיחה.
- פעולות יצירת המסמך למסלול הקיים של `policy_renderer.render` ושליחת מסמכים.

לוג ההודעה הנכנסת לא אמור לשמור את תוכן ההודעה, כדי שלא לרשום קודי גישה
ופרטי טופס. סודות והרשאות אמיתיות נשארים בהגדרות השרת ובקבצים שאינם ב־Git.

## בדיקות

```bash
python -m pip install -r requirements-policy.txt
python -m unittest discover -s . -p 'test_*.py' -v
```

בדיקות המודולים משתמשות ב־Pillow ובכלי הספרייה הסטנדרטית. בדיקות הטקסט
משתמשות ב־XML סינתטי ומדמות את הרצת Poppler; הן אינן מחייבות גישה למסמך לקוח.
לבדיקה מלאה עם מסמך מורשה צריך גם את Poppler, את Tesseract ואת נתוני heb/eng
על השרת. בשיחה הקודמת נבדקו מקומית תמונת הדוגמה וקובץ ה־PDF שנמסרו, ומסלול
הבוט הגיע לסיכום לאישור. בדיקה מחדש מול WhatsApp חי לא בוצעה בשמירה הזו.

## שינויים ופריסה מעכשיו

1. ערוך את הקבצים במיקום הזה וסקור את ההבדלים ביחס ל־Git.
2. הרץ את הבדיקות הרלוונטיות ובדוק שלא נוספו סודות או פרטי לקוחות.
3. בצע commit ו־push למאגר המאוחד.
4. עדכן את עותק השרת מה־commit שנבדק, עם גיבוי של קבצי הקוד המוחלפים.
5. בצע Reload ב־PythonAnywhere ובדוק את המסלול בווטסאפ.

העלאה ל־Git אינה מעדכנת אוטומטית את PythonAnywhere. החיבור האוטומטי בין
המאגר לשרת עדיין אינו מוגדר. אין צורך לשנות קודי לקוחות כדי לשמור שינוי קוד.


## משלימים את הקורא המקומי — כלי גיבוי (1 בנובמבר 2026)

`license_backup.py` מוסיף גיבוי אופציונלי ל־Groq ול־OCR.space Engine 3.
שניהם כבויים כברירת מחדל. יש להגדיר ספק ומפתח ולהסכים להעברת תמונות
הרישיון, השמות, הזהויות והכתובות לספק לפני ההפעלה. אין לכתוב מפתחות ב־Git.
`configure_policy_backup.py groq` או `configure_policy_backup.py ocrspace`
שומר את המפתח בהקלדה מוסתרת ובהרשאות 0600, תוך שימור שאר ההגדרות.
ניתן להגדיר גם משתני סביבה `POLICY_GROQ_ENABLED`/`GROQ_API_KEY` או
`POLICY_OCRSPACE_ENABLED`/`OCRSPACE_API_KEY`. לאחר הגדרה יש לבצע Reload.

הסדר: הקורא המקומי, מסלול OpenAI הקיים אם הופעל, ואז הגיבוי החדש.
הגיבוי אינו נשלח כשהשם, מספר הרכב, הזהות והשלדה כבר נקראו. הוא מנסה
לחתוך את אזור הפרטים לפי הפס הצבעוני של הרישיון ושולח שתי גרסאות צילום.
רק ערכים תקינים וזהים בשתי הקריאות יכולים להתמזג. נדרש מזהה רכב משותף — מספר רכב או שלדה מלאה — זהה לקריאה המקומית;
ללא מזהה מקומי נדרשים גם מספר רכב וגם שלדה מוסכמים. סתירה במזהה רכב/זהות מונעת את
המיזוג כולו. סתירה בשדה אחר משאירה אותו למילוי ידני. אין הסקה של סכומי
ביטוח ואין אימות עצמאות/אותנטיות: הסכמה בין קריאות יכולה להיות שגויה.

כל בקשה מוגבלת ל־25 שניות, ללא ניסיונות HTTP חוזרים, ללא הפניות לספק
אחר, וללא שמירת טקסט ספק בלוג. OCR.space אינו יוצר PDF חיפוש או קישור
פומבי. חסימת מכסה/תקלה שומרת את הקריאה המקומית. שתי בקשות צורכות שתי
המרות; אין הבטחת שירות או מכסה בלתי מוגבלת. הפקת המסמך נשארת רק לאחר
אישור המשתמש, והמסמך נשאר דוגמת לימוד. הביצוע בשרת, גם לאנדרואיד ולאייפון.

בדיקות חיות באתרי הספקים לפני השילוב: תמונה מלאה ב־Groq הכילה שגיאות
זהות. חיתוך שיפר שם, מספר רכב ושלדה אך הזהות והכתובת נותרו שגויות.
OCR.space זיהה את מזהי הליבה בתמונה הברורה, אך השמיט שדות; בצילום הנייר
הקשה מספר הרכב היה שגוי והשם חסר. אין לטעון שמקרה הנייר הקשה תוקן.
כלי האתר אינו הוכחה להפעלת API בשרת. יש לבדוק במפתח החשבון וב־WhatsApp.

תיעוד: [Groq Vision](https://console.groq.com/docs/vision),
[Groq data](https://console.groq.com/docs/your-data),
[OCR.space API](https://ocr.space/ocrapi),
[OCR.space privacy](https://ocr.space/privacypolicy).

בדיקת ה־API בשרת: חיבור Groq עם User-Agent של היישום הצליח. שתי קריאות
בחיתוכים הראשונים לא סיפקו ערכים מוסכמים; בסבב נוסף השם והשלדה התאימו
למקור בקריאה אחת אך מספר הרכב לא התאים, ולכן לא מוזג שום שם. המיזוג
מגן מפני השגיאה; זה אינו מקרה הצלחה מלא. מכסת הקצב החינמית הוחזרה גם
במהלך הבדיקות. 80 בדיקות סינתטיות עברו. Groq מוגבל בהשלמה לפרטי הליבה
והכתובת; שדות רכב אחרים ממשיכים בקורא המקומי. OCR.space דורש מפתח נפרד
שטרם הוגדר. הפעלה ללקוחות מחייבת אישור מפורש, בנפרד מאישור דוגמאות הבדיקה.

## קיצור תפריט לכל המשתמשים

שליחת `/` פותחת את התפריט הראשי דרך מסלול הביטול הקיים, לפני ניתוב
להפקת מסמך, ניהול או AI. הסקריפט `install_slash_menu.py` מעדכן רק את שתי
רשימות הפקודות ב־`app.py` הפעיל, שומר גיבוי ובודק ניתוב וביטול עם שליחות
מדומות למשתמש רגיל ולאדמין, במצב פעיל ובמצב המתנה. אין כאן עותק של קובץ
האפליקציה שעלול להכיל סודות. ההרשאות לפעולות נשארות כפי שהן.

זו פקודת הודעה: יש **לשלוח** את הלוכסן ב־WhatsApp. הקלדתו בלבד ללא שליחה
אינה מגיעה לשרת ולכן אינה יכולה לפתוח תפריט באמצעות השינוי הזה.

הודעות מסלול ה־PDF כוללות כעת את ההנחיה: ״↩️ לחזרה לתפריט הראשי בכל שלב,
שלחו /״. `policy_menu_hint.py` מוסיף אותה פעם אחת לכל הודעת טקסט במסלול,
כולל הודעות משתמשי PDF בלבד. `install_policy_menu_hint.py` מעדכן נקודתית
את callbacks השליחה ב־policy_flow וב־policy_access הקיים בשרת, בלי להחליף
קוד אחר או לשנות הרשאות. ההנחיה אינה נשלחת כהודעה נפרדת.

## צבע סימון הלימוד

`install_study_notice_gray.py` משנה רק את צבע סימון הלימוד מאדום לאפור
בינוני `#666666`. הכיתוב ״תרגיל כיתתי - אינו אישור ביטוח ואינו בתוקף״,
גודלו 13 נקודות ומיקומו נשמרים. הסקריפט שומר גיבוי של renderer הקיים;
בדיקת PDF סינתטי ורינדור הכותרת אישרו שהסימון קריא.

## קורא עברית נוסף מקומי — Rivok/PaddleOCR

`license_neural.py` מוסיף מנוע ONNX נפרד כשחסרים פרטי זיהוי. הוא פועל
בתהליך מוגבל ל־90 שניות, מתוך `neural_runtime`, ומשתמש במודלים מקומיים
בתיקיית `neural_models`. אין העלאת מסמכים לענן ואין הורדת מודלים בזמן בקשה.
נשמרת הרזולוציה המקורית עבורו. מספר רכב, שלדה וזהות דורשים גם התאמה לקריאה
נפרדת של Tesseract; שם דורש התאמה בין המנועים או בין קריאת המילים לשתי
קריאות נוספות של חיתוך השם. סתירה בזהות הרכב עוצרת את המיזוג. תקלה או
היעדר התקנה משמרים את הפרטים שכבר נקראו. הקריאה אינה אימות של המקור.

התקנה מבודדת מתוך תיקיית הבוט (בלי להחליף את סביבת Flask):

```sh
venv/bin/python -m venv neural_runtime
neural_runtime/bin/python -m pip install --no-cache-dir -r requirements-neural.txt
neural_runtime/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('Rivok/paddleocr-hebrew', revision='215f84285ffd7c117b348ba8aad9396e3d67b122', local_dir='neural_models', allow_patterns=['config.json','charset_v2f.txt','word-det/*','server-svtrv2/*'])"
```

יש לבדוק את משאבי השרת ולטעון מחדש לאחר התקנת המודול. משקלי המודל אינם
נשמרים בגיט. המנוע והמודלים מפורסמים ברישיון Apache-2.0:
[מקור ותיעוד](https://github.com/RivoksLab/paddleocr-hebrew).

`license_details.py` משלים גם כתובת, יצרן ודגם, נפח מנוע, משקל כולל, מועד
עלייה לכביש וקטגוריה מתוך תאים מזוהים. קורא הגיבוי מופעל גם אם ארבעת פרטי
הזיהוי כבר נקראו אך חסרים פרטי רכב. הכתובת מועתקת כפי שהודפסה, בלי להרחיב
קיצורים. הגדרות קבועות של הטופס אינן מוצגות כנתונים שנקראו מהרישיון.

### בדיקת קובצי הפקה לפני פריסה

ליצירת PDF דרושים גם `template.png`, `Rubik-Medium.ttf` ו־`DateFont.ttf`
בתיקיית הבוט. החלפת קוד הקורא אינה מחליפה את הרקע, ואסור להניח שהעלאת
PDF רישיון מספקת את תבנית ההפקה. ב־2026-12-02 נמצא שהרקע חסר והוא שוחזר
מהעותק הקיים `policy_deploy_20261003/template.png`; לא נוצרה תבנית חלופית.
SHA256 של הרקע ששוחזר: `a218a6150dcf8477d3287b91f290354db5f213c9c3393cc76389756d587be1fd`.
נבדקה הפקת דוגמת PDF לאחר השחזור. סימון הדוגמה ותאריכי הדוגמה נשארו בקוד
המצייר הקיים. קובצי מסמכים של לקוחות אינם נשמרים בגיט.

### התאמת טקסט לתאי ה־PDF

המצייר משתמש בגבולות תאים קבועים וברוחב הגופן בפועל. כתובת ושם בעל הפוליסה
מיושרים לימין, והגופן מוקטן לפי הצורך בלי לקצר את הערך. יצרן ודגם נשארים
בתא שלהם. `python-bidi` מסדר עברית מעורבת באנגלית ובספרות בלי להפוך שמות
דגמים ומיקוד. שדה ״סוג הרכב לצורך ביטוחו״ הוסר, כולל הכותרת והמחיצה, והמקום צורף לתא
יצרן ודגם. ערך סוג הרכב בשורה התחתונה נשאר ריק. סימון הדוגמה ותאריכי הדוגמה נשמרים.

## Google fallback (2026-12-06)

The user-added Google readers are repaired and integrated after local OCR and the existing enabled backups. Document AI uses the existing docai-key.json service account and processor. Gemini uses GEMINI_API_KEY in the existing server settings and POLICY_GEMINI_MODEL if configured (default gemini-flash-latest). Credentials stay outside Git. Google authentication dependencies are listed in requirements-policy.txt.

Before Google calls, standard blue-framed licenses are isolated and oriented with an OCR header check, including faded frames. Unknown/ambiguous layouts retain their original pixels. The image/PDF preparation path is shared. Gemini requires two agreeing reads, field validation and plate agreement with existing data. A fuller manufacturer/model value can complete a model-only value. Real contradictions remain for review; recognized fields are retained. No reader guarantees complete accuracy for every image.

## Automatic complete study sample (user request, 2026-12-06)

A media upload with all required source fields present, no unresolved conflicts, and document assets available now generates and sends the clearly marked study sample immediately. The authenticated media worker checks the active request and permission before claiming delivery. Partial OCR, manual completion and corrected values retain the review step. Old callers without a document sender remain compatible and retain review.

Run install_policy_auto_complete.py in the live bot directory to add the existing wa_send_document callback to the media handler. It verifies the exact call site, parses the changed app, preserves a backup, and refuses unknown layouts. It does not change bot credentials or authorization.

Gross weight remains optional when absent from the license. Caption duplication tolerance applies only to known labels; field values retain exact checks. Repeated-coupon address recovery requires plate, street and postal agreement.

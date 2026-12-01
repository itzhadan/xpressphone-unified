# בדיקת תיקון קריאת תמונות — 29 באוקטובר 2026

## מה השתנה

- קריאה חוזרת של מספר שלדה ותעודת זהות בכמה שיטות חיתוך ועיבוד. אין
  תיקון אוטומטי של ספרות או קיצור של מזהה ארוך מדי; נדרשת הסכמה בין קריאות.
- כאשר מספר הרכב מאומת גם בספח, שדות שנקראו נשמרים גם אם השלדה חסרה.
- תקלה בקריאת שדה בודד אינה מוחקת את כל פרטי המסמך.
- זיהוי דגם משורת השם המסחרי או משורת קוד הדגם, לפי מה שמודפס בפועל.
- חיתוך נוסף אינו מחליף רכב שכבר זוהה ברכב אחר.

## בדיקות ותוצאות

42 בדיקות אוטומטיות עברו, עם נתונים סינתטיים בלבד. בנוסף נבדקו מקומית
מסמכים שהמשתמש מסר, באמצעות Tesseract עם נתוני השפה heb/eng. מתאם מקומי
הריץ מנוע חדש לכל קריאה, בדומה להפעלת כלי שורת הפקודה בשרת. זו אינה בדיקה
של שרת PythonAnywhere או של WhatsApp חי.

| דוגמה פרטית (אינה כלולה במאגר) | תוצאה |
| --- | --- |
| צילום המסך האחרון | 11 שדות, כולל שם, זהות, שלדה, כתובת ומשקל |
| אותה תמונה בדחיסת JPEG באיכות 85 | אותם 11 שדות |
| אותה תמונה ב־JPEG באיכות 95 | 10 שדות; המשקל לא אושר |
| חיתוך שולי אותה תמונה | 10 שדות; המשקל לא אושר |
| הגדלת אותה תמונה פי 1.5 | 10 שדות; המשקל לא אושר |
| צילום מסך קודם של רישיון אחר | 10 שדות; משקל אינו מודפס בדוגמה |
| תמונת רסטר של PDF קודם | 6 שדות; אינה תחליף למסלול הטקסט של PDF מקורי |
| שני צילומי שיחת WhatsApp הכוללים תמונות נייר מוטות וקטנות | ללא חילוץ שימושי |

אין בסיס במדגם הזה לטענה ש״כמעט כל רישיון״ נקרא במלואו. הקורא עדיין נשען
על המבנה הצבעוני הנתמך, ולא תומך היטב בצילום נייר מוטה או ברישיון קטן בתוך
צילום שיחה. אין אומדן דיוק מייצג מאוסף מגוון ומתויג. הסכמה בין שתי קריאות
משפרת יציבות אך אינה מוכיחה שהערך נכון; נשאר סיכום לאישור המשתמש לפני הפקה.
אין להשלים ערך שאינו מודפס (למשל סכום ביטוח) מתוך פרטי הרישיון.

## פריסה

הקוד נשמר בענף השינויים ב־Git; עדכון המאגר אינו פריסה. צריך להתקין את
הגרסה שנבדקה בשרת הקיים, לבצע Reload, ולבדוק מסמך מורשה בווטסאפ. כניסת
Flask הפעילה וקבצי יצירת המסמך אינם חלק מהעותק המקומי ולכן לא הוחלפו.

## 2026-12-01 — spatial fallback for phone photographs

`license_sparse.py` adds a local fallback using Tesseract sparse-text segmentation,
word coordinates, ordinary rotations, and repeated isolated-word reads. A recognized
vehicle-license title and an agreed plate anchor the document. Numeric identifiers
must repeat without changing characters; identity numbers also pass the checksum.
Name words must form a contiguous row next to the owners caption and repeat.
One unread field does not discard other confirmed fields. A 25-second deadline
limits new subprocess work; each OCR call also has an eight-second cap.

The fallback supplements plate, VIN, identity number and owner name. Other fields
continue through the existing readers. It does not claim complete extraction,
independent authenticity verification, or accuracy on every photograph. The PDF
review/confirmation and authorization flows remain unchanged. No new external
provider, API key or client-computer dependency was added.

Private local validation on two supplied paper-license photographs (one sideways,
one upright) after size-limited JPEG conversion recovered all four core fields
correctly through `_read_local_license`, approximately three seconds per image.
Photographs and expected personal values are excluded from this repository.
A separate JPEG re-encoding variation still omitted some core fields, showing that
compression/segmentation remains a limitation. This is an improvement, not a claim
that the entire form is read or all difficult images are solved. Server deployment
and WhatsApp validation must be recorded separately.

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

### PythonAnywhere compatibility and isolated runtime

The server's custom `tessdata` directory contains the trained model files but no
`configs/tsv`. Passing the `tsv` configuration name silently fell back to plain text;
set `tessedit_create_tsv=1` directly instead. A regression test covers this case.
The server's Tesseract 4.1.1 also produced different readings than the tested 5.5.4.
An isolated conda-forge Tesseract 5.5.4 runtime was installed at `ocr_runtime/`.
Only `license_sparse.py` selects its `bin/tesseract` when present. Other existing
readers keep their system executable and all existing model files stay unchanged.
The runtime and package cache are deployment dependencies, not repository assets.

With the synchronized fallback and isolated runtime, both private JPEG examples
recovered all four core fields correctly in the PythonAnywhere server, about 14
and 12 seconds through `_read_local_license`. All four values were compared to the
source in a private check; only match booleans were printed. Sixteen staged tests
passed in the server; 97 synthetic tests passed locally. This validates the local
server reader, not a sent WhatsApp conversation, all fields, or every photograph.

Runtime package: https://anaconda.org/conda-forge/tesseract
Installer reference: https://mamba.readthedocs.io/en/stable/installation/micromamba-installation.html

## 2026-12-02 — live worker check and JPEG sampling recovery

The previous release was additionally exercised inside a background thread in
an actual PythonAnywhere WSGI worker. Both private test JPEGs returned the four
core fields (plate, VIN, ID and owner), in 23.2 and 18.6 seconds. The temporary
WSGI diagnostic was removed after the check. This is not a WhatsApp upload test:
the exact bytes downloaded by the failed customer request were not retained.

A separate reproduction with the supplied sideways original, reduced to 2800
pixels and JPEG quality 95, returned no sparse fields. Sampling the same decoded
image at 85% recovered all four expected core fields. The local pipeline now
tries that second resolution within a shared 40-second budget, retaining prior
fields and refusing to combine conflicting vehicle identities. Primary OCR
process errors also no longer prevent the independent spatial reader running.
Metadata-only diagnostics record dimensions, byte count, stage, field names and
exception class, never extracted values, provider bodies or keys.

101 synthetic tests pass. A 1600-pixel JPEG quality-85 variant still missed the
owner at the accepted scales; it must request that missing field. A 150% trial
produced a truncated name and was deliberately not added. No universal reading
or end-to-end WhatsApp success is claimed from these tests.

### Exact WhatsApp upload from 01:41

The actual JPEG was downloaded from the user's WhatsApp conversation into a
private local test file (1,525,228 bytes, matching the live request byte count;
4032×3024 pixels). The production two-resolution pipeline returned no fields
for these exact bytes locally as well. At the correct rotation the sparse
engine misread the document title as a truncated word, so its title-pair gate
rejected the page before extracting otherwise visible fields. The additional
75% sampling pass recovered the plate, VIN, ID and full owner name exactly in
the complete local pipeline (10 seconds). Other exploratory scales produced a
truncated owner, so those scales were not enabled. The shared spatial budget
is now 60 seconds for three passes; it does not relax identity checks.

102 synthetic tests passed. The exact-upload local test is distinct from the
previous WSGI tests on re-encoded photographs. External OCR providers are not
configured in the production bot. This change adds a local reading strategy,
not an independent cloud provider or a guarantee of no recognition errors.

## Local independent neural reader

Rivok/PaddleOCR Hebrew 0.1.2 was installed in an isolated local directory.
The public ONNX snapshot revision is 215f84285ffd7c117b348ba8aad9396e3d67b122.
The full original WhatsApp JPEG returned all four expected identifiers. The
bounded adapter, including independent Tesseract checks of numeric identifiers
and two extra cropped name reads, returned the same four correct values in
8.8 seconds locally. A pre-resized 2800-pixel version failed the neural caption
locator; the adapter therefore receives original pixels, with a regression test
for that requirement. No document was transmitted to Hugging Face or Rivok;
only model files were downloaded. Local checks are distinct from a live
WhatsApp request. Source and model claims: https://github.com/RivoksLab/paddleocr-hebrew

PythonAnywhere installation was verified with the same pinned model revision.
Nine staged adapter tests passed before installation. A server run on the older
re-encoded photograph enlarged to original dimensions returned independently
verified plate, ID and VIN in 85.3 seconds; its name was omitted. This is not the
exact WhatsApp JPEG test. The numerical verification phase now shares an overall
120-second deadline and retains verified fields after later OCR timeouts.
112 synthetic tests pass locally. A new live WhatsApp upload remains unverified.

## Complete license details instead of core-only success

The live WhatsApp forwarding test on 2026-12-02 successfully returned four
identifiers, but five required details were still absent. Filling those by hand
was stopped at the user's request. The neural fallback had been gated only on
missing core identifiers and its merger accepted only four fields. It now runs
when any required license detail is missing and merges verified address,
manufacturer/model, capacity, total weight, first-registration month and category.

`license_details.py` locates explicit printed captions and rereads isolated
cells. Text requires two identical scale readings, with a raw-line segmentation
fallback for narrow rows. Numerical values must match the neural candidate plus
the independent OCR crop readings, or two further neural crop reads of that
same literal candidate. No city-name expansion or digit repair is performed.
Address processing requires verified plate, VIN and ID. Existing authorization,
study-document designation, confirmation and configured template fields remain.

119 synthetic tests passed. The exact original WhatsApp JPEG returned all ten
license values locally in 11.9 seconds; all six additional values were checked
against the printed source. This is separate from a new live WhatsApp test.

## Live result and PDF cell fitting, 2026-12-02

The forwarded hard-photo WhatsApp test reached confirmation with ten source
fields and no manual field completion. The resulting PDF supplied by the user
showed two rendering defects: address overflow and manufacturer/model text
crossing into the adjacent vehicle-type cell. Reversing complete strings also
reversed the Latin model and postcode digits.

The renderer now measures each value against its cell width, aligns RTL text
inside its bounds, and reduces font size to keep the full value on one line.
Bidi ordering preserves Latin runs and numbers. Preprinted vehicle-type values
are cleared inside their cells, preserving captions and borders. A corrected
one-page PDF was rendered and visually checked with the original template and
Rubik glyph metrics extracted from the supplied PDF; customer documents and
extracted font assets remain private and are not committed. 123 tests passed,
including mixed-direction strings and long/narrow cell cases.

At the user's explicit request the insurance vehicle-type column, including its
heading and internal divider, was removed and merged into the manufacturer/model
cell. Its replacement heading is centered above the enlarged cell. The updated
PDF was rendered and checked again, with the address and full manufacturer/model
inside their bounds and the sample designation still clear.

## 2026-12-02 — license vehicle type and slow server inference

The license vehicle type is now source data throughout extraction, review, correction and PDF rendering. It is read from the Hebrew words beside the category, with repeated crop agreement; it is never inferred from M1 alone. The removed insurance-type column remains removed. Prefix-only type readings may be completed by a longer agreeing value; actual conflicting values remain unresolved.

Production metadata showed a neural TimeoutExpired after spatial extraction returned four identifiers. The neural subprocess budget is now 180 seconds, with 240 seconds including verification, rather than 90/120. Failure still preserves confirmed fields. This is a bounded recovery for observed slow inference, not a guarantee of universal OCR accuracy.

Validation: 126 synthetic unit tests; private original-resolution photo adapter extracted eleven source fields including license type. Private documents and results are excluded from Git. Deployment and live verification are recorded separately.

Rechecked on 2026-12-06: all 126 unit tests passed; the private original-resolution photo returned all eleven source fields in 10.2 seconds locally. Server deployment remains unverified until access to the walev account is restored. Google credentials/integration have not been inspected; no customer image was sent to Google in this check.

## 2026-12-06 — repair the user-added Google readers

Reviewed the live Google additions before changing them. Gemini and Document AI both contained indentation errors; the caller swallowed import errors. Document AI also referenced undefined caller variables, and returned Hebrew label keys instead of bot field names.

The repaired Google fallback maps explicit form labels, reads TextAnchor textSegments, checks confidence and validates identifiers. Gemini calls Google's configured API directly and accepts only two agreeing transcriptions. Readers share a bounded PNG preparation path for photos and PDFs. Missing metadata now activates fallback even when the three main identifiers were read. Provider failure is logged as type/status only; confirmed local fields survive. No credentials, API responses or customer examples are committed. Existing project/processor identifiers are preserved.

136 synthetic tests passed. Runtime credentials, provider response and full deployed photo pipeline require separate server verification. Schema reference: https://docs.cloud.google.com/document-ai/docs/reference/rest/v1/Document .

Blue-frame recovery now uses connected colour regions plus an OCR header check to select orientation. Ambiguous crops retain the complete original image. This crop is used for Google only: a private check showed that applying it to the neural coordinate verifier reduced accepted fields, so that change was reverted. Neural input remains original resolution. 139 synthetic tests passed after the frame tests were added.

Live cropped Google check returned eleven source fields. An earlier model-only manufacturer value was omitted on merge against a fuller maker/country/model value. Manufacturer merging now accepts only token-subset completion (or retains the fuller existing value); truly different maker/model tokens remain unresolved. 140 local synthetic tests pass.

Final production verification for code commit 8061b6c: 14 installed source/test checksums matched the release, reload completed, and the web health check returned HTTP 200. The complete older pipeline on the retained resized photo returned nine source fields in 184.4 seconds; after frame recovery and the manufacturer merge repair, Google completion returned all eleven in 33.7 seconds. All eleven matched the separately verified original-resolution reference values exactly. The actual photo, reference values, hashes of customer fields and API responses remain private and outside Git.

140 local synthetic tests passed. On the server, 58 available tests passed with external-provider configuration mocked; the final affected modules then passed 24 targeted tests after the last merge change. This is reader-level live server validation, not a new WhatsApp delivery test. The original-resolution local neural check independently returned eleven matching fields in 10.3 seconds.

## 2026-12-06 — commands are not address values

While a field is missing, standalone approval commands now explain that the current field still needs a value or an explicit skip, without storing or advancing. "דלג ואשר" skips the current field and displays the normal review; it never bypasses confirmation or becomes an address. Regression tests cover compound skip, early approval and a real address.

## 2026-12-06 — repeated caption glyphs and address-coupon recovery

The newly supplied 945x1319 motorcycle image reproduced a missing neural anchor: the word reader duplicated glyphs in both plate captions. Only known caption comparisons now collapse repeated one/two-glyph sequences; plate, VIN and other values are never repaired this way. A wider first-cell padding tolerance recovers short captions without bridging arbitrary gaps between values. Exterior table strokes are stripped only at text boundaries.

A previously verified local VIN may anchor metadata only when the neural reader independently verifies the same plate and checksum-valid owner ID. A mismatched identity does not unlock personal details. The address can be reread from the lower coupon only when its printed plate matches, both crop reads agree, and street plus postal code match the upper address. This avoided storing the imperfect upper city transcription. A split model caption is reread twice from the image before accepting two agreeing model reads. No city, letter, digit, vehicle type or manufacturer is inferred.

Private local adapter replay using the previously extracted fields completed all ten printed source fields in 11.2 seconds, including the address and full manufacturer/model. The original regression photo still returned eleven fields in 10.3 seconds. Gross weight is unprinted in the motorcycle image; the existing optional empty weight does not block automatic study-sample delivery. No document images, reference values or private OCR traces are committed. 152 synthetic tests passed, including identity mismatch, plate digit preservation, coupon linking, model-caption confirmation and optional-weight delivery.

## 2026-12-06 — preserve verified values across provider stages

The actual new upload was logged in app bot.log (not only the web error log). It showed successful coupon address verification followed by a complete Gemini result, while the final draft omitted address/model. The provider merge discarded differing transcriptions.

The local reader now carries an internal marker only for coupon-verified addresses and independently reread maker/model. Those values override weak legacy crops and are retained across subsequent backup stages when vehicle identity remains consistent. The marker is stripped before returning public fields. A two-pass Gemini result may replace weak legacy address/model text, but cannot replace the directly verified local values or cross an identity mismatch. Regression tests reproduce the loss through multiple backup stages.

The separate PDF-only user route also now forwards its existing document-sender callback, so the authorized complete-reading auto-delivery behavior applies there as well. Unauthorized users still cannot enter the flow. 157 synthetic tests passed before deployment.

Production verification for 1422c44: 74 targeted tests passed. Full read_license was run from the original uploaded 945x1319 PNG and an independently encoded quality-85 JPEG (196674 bytes), without seeding extracted fields. Both matched all 10 required source values; no internal verification marker leaked. Only Google backups were permitted in this diagnostic; other external backups were disabled for the test. The original completed in 47.3 seconds and compressed variant in 72.8 seconds. The JPEG simulates messaging compression and is not the exact original WhatsApp payload. Blank unprinted weight stays optional.

Header-cell anchoring (3d12000): a tilted photographed license exposed selection of a postal code two rows below the vehicle-number header. Candidate selection now stays within the immediately following cell. A six-digit clipped detector box can only be completed from two agreeing digit-only OCR readings of expanded source pixels, with the same detected prefix; digits are never inferred. Added synthetic tests for a postal-code distractor, inconsistent crop reads and mismatching prefixes. 152 local license tests and 42 installed server tests passed. An unseeded full production read of the new 900x1600 image returned all 11 source fields, checked against the printed image, in 124.5 seconds. Other external backups were disabled for this Google-approved diagnostic. This result does not guarantee arbitrary photo quality or model repeatability.

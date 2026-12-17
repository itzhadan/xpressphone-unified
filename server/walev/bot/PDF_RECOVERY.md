PDF recovery, 2026-12-17

The production PDF parser rejected printed VIN separators and depended on one fixed A4 grid. It now also reads labelled fields from embedded text, verifies the plate against its printed coupon and requires VIN plus checksum-valid owner ID before accepting personal data. The old grid remains a checked fallback. Page scaling and up to three extracted pages are supported; distinct vehicle identities are rejected. Conflicting values remain unfilled.

Partial embedded text no longer prevents raster recovery. Same-vehicle raster results complete missing values while validated embedded text survives renderer failure. Complete required digital fields bypass cloud calls even when optional weight is blank. No glyph substitution or invented identifiers is used.

The OCR baseline was copied from the running server before these changes; the desktop main branch contained an older OCR reader. Existing running neural/local fallbacks were preserved. Deployment must compare the saved pre-change server hashes, not overwrite against an assumed Git version.

17 local synthetic tests cover legacy and displaced layouts, Hebrew direction, scaled pages, separators versus masking, identity conflicts, partial text recovery, renderer timeout and cloud-independent complete PDFs. Customer PDFs and credentials are excluded. The reported customer PDF has not been supplied as a file, so its exact round trip remains unverified.

The live Google diagnostics independently returned Document AI invalid_grant/account-not-found and Gemini UNAUTHENTICATED/ACCOUNT_STATE_INVALID. Existing backup credentials were also rejected. These require valid user-managed Google credentials; no secret was exported or committed.

Server validation: the 17 PDF tests passed against the staged implementation; 76 existing bot tests then passed against the installed files. Two real, locally generated synthetic PDFs (A4 and double scale) were extracted by actual server Poppler, and each matched all 11 source values. This is not a test of the customer's unavailable original file.

A user-run configure_policy_google.py is provided for credential renewal. Gemini input is hidden and validated by Google before atomic private storage; unrelated settings and a private backup are preserved. Document AI accepts a server-local service-account file, refreshes its token and verifies access to the configured processor before replacement. Provider error bodies and keys are never printed. Credential renewal remains a user action. Two synthetic setup tests cover preserving settings/backups and rejecting unauthorized keys without overwriting.

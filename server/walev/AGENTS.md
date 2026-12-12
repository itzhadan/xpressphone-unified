# Workflow for the Walev WhatsApp bot

The user designated `itzhadan/xpressphone-unified`, directory `server/walev`, as
the canonical location for this bot's code and future changes.

- Read `README.md` before changing these modules. The running Flask entry point
  and document assets are not included in this snapshot; do not invent or
  replace them from a different application in this repository.
- Make future changes here, review the diff and run the relevant tests.
- Record each completed logical change as a Git commit and push it to this
  repository, within the user's current authorization. Respect any later
  request not to commit or push. Never force-push or overwrite unrelated work.
- Prefer this Git workflow to delivering independent ZIP copies. Record any
  local or server copy used for deployment with its commit and file checksums.
- A push is not a deployment. Report separately whether the running server was
  updated, reloaded and checked; do not claim those steps from a Git commit.
- Do not commit credentials, customer access hashes, customer documents, live
  database contents, logs, or private test examples. Keep test fixtures synthetic.
- Keep `license_pdf.py` compatible with the existing `license_ocr.py` caller,
  preserve the image fallback and authorization. The user explicitly authorized
  automatic generation of study samples on 2026-12-06 only when all source fields
  were read without conflicts. Partial/manual/corrected flows retain review.
- Keep the existing document designation as a study example. Reading license
  data does not authenticate the source or issue insurance coverage.

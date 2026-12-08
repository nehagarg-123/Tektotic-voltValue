> **v2 note:** extraction now runs a deterministic rule parser (`app/doc_parser.py`) alongside Gemini and reconciles them per field (`app/extraction.py::reconcile`). `LLM_MODE` controls whether Gemini is used. See the top-level README.

# Phase 2 — PDF extraction

## What is implemented

- `POST /extract` (also available as `/api/extract`) accepts one PDF and optional `kind`, `label`, and `appraisal_id` form fields.
- PyMuPDF extracts selectable text. If fewer than 100 characters are available (typical for scanned/image-only PDFs), the original PDF bytes are sent to Gemini so it can inspect the pages.
- Gemini is instructed to return the shared `BatteryProfile` schema as JSON. Pydantic validates the response, including field bounds and cross-field checks. One corrective retry is attempted after invalid output.
- Successful extraction creates or updates an appraisal, stores the source document, and stores non-empty extracted fields. Missing values remain `null`; field confidence is left unset rather than fabricated.
- The response includes extraction mode and extracted text character count. Users should review extracted values before estimating trade-in value.

## Configure and run

From the project root, copy `.env.example` to `.env` if you have not already, then set `GEMINI_API_KEY` and (optionally) `GEMINI_MODEL`. Never commit `.env` or expose the key in the frontend.

```bash
cd backend
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000/docs`, choose `POST /extract`, upload a PDF, and set `kind` to `diagnostic` or `service_history`. The endpoint returns an `appraisal_id`; pass it as `appraisal_id` on later uploads to attach another document to the same appraisal. The latest successfully extracted profile replaces the appraisal's current profile, while all uploaded documents remain attached.

Example with curl:

```bash
curl -X POST http://localhost:8000/extract \
  -F 'file=@../data/test_docs/VV-001/diagnostic.pdf' \
  -F 'kind=diagnostic' \
  -F 'label=VV-001'
```

Use the actual PDF filename in the case folder; inspect `data/test_docs/` if the filename differs.

## Tests

From `backend/`:

```bash
DATABASE_URL=sqlite:///./test.db python -m pytest
```

The tests mock Gemini and therefore do not consume API quota. They verify schema sanity, PDF upload handling, and appraisal persistence. Live Gemini extraction and the 90% field-accuracy target still need to be measured against the Phase 1 answer files; neither is claimed as passed by these mocked tests.

## Important limitations

- The model must be able to read the PDF format/content; password-protected or malformed PDFs are rejected.
- The endpoint intentionally does not create confidence scores. A future confidence field must be grounded in calibrated extraction evaluation, not invented by the model.
- Upload size is capped at 20 MB. Only PDF is accepted.
- Gemini/provider errors are surfaced as an extraction error; the source PDF is not marked as successfully extracted.

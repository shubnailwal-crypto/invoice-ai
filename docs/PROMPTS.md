# Prompts for Claude Code

Always start a session with: "Read CLAUDE.md and the Status section. Tell me the next unchecked step before you change anything."

## Step 4: Test set
Create samples/ with at least 20 invoices across 6-7 languages. If I don't have real invoices yet, generate synthetic PDFs or PNGs with varied formats (US and EU number formats, different date orders, VAT/GST/IVA labels, freight and handling lines, a few poor scans). For each file, write an expected .json next to it using the Invoice schema fields. Tell me which files are synthetic. Done when every sample has an expected JSON. Update the Status checklist.

## Step 5: Schema and math check
Create api/schemas.py with Pydantic models Invoice and LineItem, using Decimal for money and ISO 4217 currency codes. Write passes_math() so line totals + tax + freight + handling equals the total within 0.01. Write pytest tests for valid and invalid totals. Done when pytest passes. Update Status.

## Step 6: First Textract call
Write worker/textract_client.py with a function that calls AWS Textract AnalyzeExpense on one file from samples/. Read AWS credentials from the environment, not from code. Before any AWS call, stop and ask me to confirm my account, region, and budget alert. Print the raw response to a file in results/. Done when I can see vendor, total, and line items with confidence. Update Status.

## Step 7: Map Textract to schema
Write a mapping function from the Textract response to the Invoice schema. Return a list of fields below confidence 0.8 as needs_review. Add unit tests using a saved Textract response (no live calls). Done when the mapping tests pass. Update Status.

## Step 8: LLM fills the gaps
Write worker/llm_extract.py that sends the OCR text and the missing fields (freight, handling, incoterms) to Ollama at http://localhost:11434 with model qwen2.5:7b. Require JSON output, validate with Pydantic, retry once on failure, then mark the invoice for review. Mock Ollama in unit tests. Done when the tests pass. Update Status.

## Step 9: Evaluation
Write worker/eval.py. It compares results against the expected JSON files and reports accuracy per field and per language, plus the share of invoices that pass passes_math() with no review. Save the report to results/baseline.md. Run with --live only when I ask. Update Status.

## Step 10: Storage and database
Add MinIO upload using the S3 API, compute the SHA-256 hash, and save invoices and line items to PostgreSQL using SQLAlchemy and Alembic migrations. Use NUMERIC for money. Use the .env values from .env.example. Done when an uploaded invoice appears in MinIO and in Postgres. Update Status.

## Step 11: Redis cache
Add a cache layer keyed by file hash plus pipeline version, backed by Redis. Before any Textract or LLM call, check the cache. Log hits and misses. Add tests with a fake Redis. Done when a second upload of the same file makes no OCR or LLM calls. Update Status.

## Step 12: Background jobs
Use RQ with Redis. Uploads should return immediately and the worker should process the file. Add a status endpoint with states queued, processing, done, and needs_review. Done when the upload returns in under a second and the status changes to done. Update Status.

## Step 13: FastAPI endpoints
Build POST /invoices, GET /invoices/{id}, GET /review, POST /invoices/{id}/approve, and GET /stats. Write pytest tests for each one with TestClient. Done when every endpoint works in /docs. Update Status.

## Step 14: Authentication
Set up Amplify Gen 2 for Cognito. Before running any AWS command, stop and ask me. FastAPI should verify the Cognito JWT on each request and return 401 without a valid token. Done when unauthenticated requests get 401. Update Status.

## Step 15: Frontend
Create the Next.js app in web/ with login, upload, the queue, invoice detail with the source image beside the extracted fields, and a stats page. Done when it runs locally with npm run dev. Update Status. Don't deploy yet.

## Step 16: GitHub Actions
Create .github/workflows/ci.yml with ruff, pytest, and the mock-based tests. Don't call paid APIs in CI. Done when a push runs the workflow and it passes. Update Status.

## Step 17: Deploy the API
Write infra/ for Lambda with a container image, or App Runner. Add a deploy job to GitHub Actions that authenticates with OIDC, not long-lived keys. Before any AWS resource is created, stop and ask me. Update Status.

## Step 18: Jenkins (optional)
Write a Jenkinsfile that runs the same checks as the GitHub Actions workflow. Explain how to run Jenkins in Docker. Update Status.

## Step 19: Monitoring
Log per request: cache hit, time, pages sent to Textract, and tokens used. Add a CloudWatch alarm for errors. Update Status.

## Step 20: Improve by language
Read results/baseline.md, find the weakest language, and propose one change with an expected gain. Ask me before implementing. Update Status.
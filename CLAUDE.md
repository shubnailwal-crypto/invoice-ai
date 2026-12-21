# Invoice AI

## Goal
Extract data from multilingual invoices (6-7 languages) and reduce manual review.
Pipeline: upload -> SHA-256 hash -> Redis cache check -> AWS Textract AnalyzeExpense
-> LLM fills gaps (freight, handling, incoterms) -> validate math -> auto-approve
or review queue -> PostgreSQL.

## Stack
- API: FastAPI, Python 3.12, Pydantic v2
- Background jobs: RQ on Redis
- Database: PostgreSQL 16 with pgvector (Docker Compose)
- Cache/queue: Redis 7
- Files: MinIO locally, S3 in AWS
- OCR: AWS Textract (AnalyzeExpense)
- LLM: Ollama with qwen2.5:7b locally; Claude via AWS Bedrock only for hard cases
- Frontend (later): Next.js on AWS Amplify Hosting, auth with Cognito
- CI: GitHub Actions; Jenkins optional for learning

## Rules
1. Money is Decimal, never float. Database columns are NUMERIC.
2. Never commit secrets. Real values go in .env (gitignored). Only .env.example gets variable names, with no values.
3. Unit tests never call paid APIs. Mock Textract, Bedrock, and Ollama. Live evaluation runs only with an explicit --live flag.
4. Cache key = SHA-256 of the file bytes plus a pipeline version. Never cache by meaning.
5. Never trust LLM output without Pydantic validation and passes_math(). Low confidence goes to review.
6. Before installing a new dependency or creating any AWS resource, stop and ask me, and state the expected cost.
7. Finish each step with tests passing and the Status checklist updated.
8. One step per commit, with a clear commit message.

## Commands
- docker compose up -d        (start Postgres, Redis, MinIO)
- docker compose down         (stop services, keep data)
- pytest                      (unit tests)
- ruff check .                (lint)
- uvicorn api.main:app --reload

## Layout
api/        FastAPI app
worker/     OCR and extraction jobs
tests/      pytest
samples/    invoices by language, with expected answers (.json next to each file)
results/    evaluation reports
infra/      later: AWS infrastructure
docs/       PROMPTS.md and notes

## Status
- [x] Steps 1-3: tools, repo, Docker Compose
- [x] Step 4: test set (samples/ with expected JSON)
- [x] Step 5: Pydantic schema and passes_math()
- [ ] Step 6: Textract on one invoice
- [x] Step 7: map Textract output to schema
- [ ] Step 8: LLM fills gaps (Ollama)
- [x] Step 9: evaluation script and baseline
- [ ] Step 10: store files and results
- [x] Step 11: Redis cache by file hash
- [x] Step 12: background jobs
- [ ] Step 13: FastAPI endpoints
- [ ] Step 14: Cognito authentication
- [ ] Step 15: frontend on Amplify
- [ ] Step 16: GitHub Actions CI
- [ ] Step 17: deploy FastAPI to AWS
- [ ] Step 18: Jenkins (optional)
- [ ] Step 19: monitoring
- [ ] Step 20: improve by language
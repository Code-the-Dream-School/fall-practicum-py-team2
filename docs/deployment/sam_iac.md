# Infrastructure as Code with AWS SAM (KAN-47)

Declarative AWS Serverless Application Model (SAM) template (`template.yaml`) defining the Bay Area Bike Share (BKS) serverless pipeline:
* **Ingest Lambda (`bks-ingest-lambda`):** Zip-packaged Python 3.11 function with EventBridge schedule (`rate(4 hours)`) and SQS dead-letter queue (`bks-ingest-dlq`).
* **LLM Enrichment Lambda (`bks-enrich-lambda`):** Zip-packaged Python 3.11 function with idempotent EventBridge batching (`rate(4 hours)`).
* **ML Classifier Lambda (`bks-ml-lambda`):** Container-packaged (`Dockerfile.ml`) Random Forest inference function (`1024 MB`, `120s` timeout, manual invocation).
* **Monitoring & Security:** 7-day CloudWatch log retention groups, CloudWatch error alarm (`bks-ingest-lambda-errors-alarm`), and least-privilege SSM Parameter Store IAM policies.

> **Cost & Safety Default:** Both EventBridge schedules default to `ScheduleState: DISABLED`, and `bks-ml-lambda` has no recurring schedule, so deploying the stack incurs **$0.00** in ongoing compute or LLM API usage until explicitly enabled or invoked manually.

---

## 1. Prerequisites
1. **AWS CLI** configured for `us-east-2` (`aws configure`).
2. **AWS SAM CLI** installed (`sam --version`).
3. **Docker Desktop** running (required for `sam build --use-container` to build Linux `x86_64` Zip packages and the `Dockerfile.ml` container image).
4. **SSM Parameter Store Secrets** already created in `us-east-2`:
   * `/bks/SUPABASE_URL`
   * `/bks/SUPABASE_KEY`
   * `/bks/GEMINI_API_KEY` (or `/bks/OPENAI_API_KEY`)

---

## 2. Validate & Build Locally (No AWS Changes)

```bash
# Validate template syntax and IAM policies
sam validate --lint

# Build Linux-compatible Zip packages and the ML container image
sam build --use-container
```

---

## 3. Deploy a Fresh Stack

To deploy an isolated test stack alongside an existing manual deployment without resource-name conflicts, override `StackPrefix` (and pass `--resolve-image-repos` so SAM creates/manages the ECR repository for `BksMlFunction`):

```bash
sam deploy \
  --stack-name bks-pipeline-sam-test \
  --region us-east-2 \
  --capabilities CAPABILITY_IAM \
  --resolve-s3 \
  --resolve-image-repos \
  --parameter-overrides StackPrefix=bks-sam-test ScheduleState=DISABLED
```

*(For a primary deployment after removing manual resources, use `--stack-name bks-pipeline-sam` and `StackPrefix=bks`.)*

### Verify with Manual Invocations
```bash
# Test Ingest Lambda
aws lambda invoke \
  --function-name bks-sam-test-ingest-lambda \
  --payload '{"source": "manual"}' \
  --region us-east-2 \
  ingest_response.json && cat ingest_response.json

# Test ML Container Lambda
aws lambda invoke \
  --function-name bks-sam-test-ml-lambda \
  --payload '{}' \
  --region us-east-2 \
  ml_response.json && cat ml_response.json
```

---

## 4. Remove / Tear Down the Stack

To cleanly delete all AWS resources created by the SAM stack (Lambda functions, SQS DLQ, IAM roles, EventBridge schedules, CloudWatch log groups, and alarms):

```bash
sam delete --stack-name bks-pipeline-sam-test --region us-east-2 --no-prompts
```

*(Note: Pre-existing SSM Parameter Store secrets under `/bks/*` are managed outside the SAM stack and remain untouched.)*

# Infrastructure as Code with AWS SAM (KAN-47)

Declarative AWS Serverless Application Model (SAM) template (`template.yaml`) defining the Bay Area Bike Share (BKS) Lambda functions, EventBridge schedules, CloudWatch log retention/alarms, and least-privilege SSM Parameter Store IAM policies.

> **Cost & Safety Default:** Both EventBridge schedules default to `ScheduleState: DISABLED` so deploying the stack incurs **$0.00** in ongoing compute or LLM API usage until explicitly enabled or invoked manually.

---

## 1. Prerequisites
1. **AWS CLI** configured for `us-east-2` (`aws configure`).
2. **AWS SAM CLI** installed (`sam --version`).
3. **Docker Desktop** running (required for `sam build --use-container` so Linux `manylinux` wheels for `pandas` and `pydantic` are packaged cleanly for Lambda).
4. **SSM Parameter Store Secrets** already created in `us-east-2`:
   * `/bks/SUPABASE_URL`
   * `/bks/SUPABASE_KEY`
   * `/bks/GEMINI_API_KEY` (or `/bks/OPENAI_API_KEY`)

---

## 2. Validate & Build Locally (No AWS Changes)

```bash
# Validate template syntax and IAM policies
sam validate --lint

# Build Linux-compatible Lambda packages using Docker
sam build --use-container
```

---

## 3. Deploy a Fresh Stack

To deploy an isolated test stack alongside an existing manual deployment without resource-name conflicts, override `StackPrefix`:

```bash
sam deploy \
  --stack-name bks-pipeline-sam-test \
  --region us-east-2 \
  --capabilities CAPABILITY_IAM \
  --resolve-s3 \
  --parameter-overrides StackPrefix=bks-sam-test ScheduleState=DISABLED
```

*(For a primary deployment after removing manual resources, use `--stack-name bks-pipeline-sam` and `StackPrefix=bks`.)*

### Verify with a Manual Invocation
```bash
aws lambda invoke \
  --function-name bks-sam-test-ingest-lambda \
  --payload '{"source": "manual"}' \
  --region us-east-2 \
  response.json && cat response.json
```

---

## 4. Remove / Tear Down the Stack

To cleanly delete all AWS resources created by the SAM stack (Lambda functions, IAM roles, EventBridge schedules, CloudWatch log groups, and alarms):

```bash
sam delete --stack-name bks-pipeline-sam-test --region us-east-2 --no-prompts
```

*(Note: Pre-existing SSM Parameter Store secrets under `/bks/*` are managed outside the SAM stack and remain untouched.)*

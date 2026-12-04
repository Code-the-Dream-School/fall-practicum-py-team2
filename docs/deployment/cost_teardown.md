# AWS Cost Audit & Teardown Guide (KAN-39)

Complete inventory of AWS resources deployed for the Bay Area Bike Share (BKS) pipeline, billing/budget verification, paused vs. active status prior to the final demo (`KAN-41`), and post-demo teardown and recreation steps.

> **Important Pre-Demo Rule:** Do **not** permanently delete demo-required resources until after **`KAN-41` (Final Demo)** has been recorded or presented. Currently, all automated schedules are **Disabled** so ongoing AWS and LLM API costs remain **$0.00**.

---

## Table of Contents
1. [Billing & AWS Budgets Summary](#1-billing--aws-budgets-summary)
2. [AWS Resource Inventory (`us-east-2` / Global)](#2-aws-resource-inventory-us-east-2--global)
3. [Pre-Demo Status vs. Post-Demo Teardown Checklist](#3-pre-demo-status-vs-post-demo-teardown-checklist)
4. [Step-by-Step Teardown Instructions (After `KAN-41`)](#4-step-by-step-teardown-instructions-after-kan-41)
5. [How to Recreate the Deployment Anytime](#5-how-to-recreate-the-deployment-anytime)

---

## 1. Billing & AWS Budgets Summary

* **Audit Date:** November 29, 2026
* **Primary Deployment Region:** `us-east-2` (US East — Ohio)
* **Month-to-Date Spend (Cost Explorer):** **`$0.00`** (all compute, storage, logging, and parameter usage falls within AWS Free Tier limits)
* **Metered Services Breakdown (November 2026):**
  * **AWS Key Management Service (KMS):** `$0.00`
  * **Amazon SNS:** `$0.00`
  * **Amazon CloudWatch:** `$0.00`
  * **Amazon EC2 Container Registry (ECR):** `$0.00`

### AWS Budgets Status
* **Budget Name:** `Monitor Budget for Practicum`
* **Budget Limit:** `$100.00`
* **Current Amount Used:** `$0.00` (`0.00%`)
* **Threshold / Alarm Status:** **`OK`** (no budget alarms triggered)

---

## 2. AWS Resource Inventory (`us-east-2` / Global)

| Service | Resource Name | Region | Current Status | Monthly Cost | Needed for Demo (`KAN-41`)? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **EventBridge Scheduler** | `bks-ingest-schedule` | `us-east-2` | **Disabled** (`rate(4 hours)`) | `$0.00` | Yes (keep disabled until live demo trigger) |
| **EventBridge Scheduler** | `bks-enrich-schedule` | `us-east-2` | **Disabled** (`rate(5 minutes)`) | `$0.00` | Yes (380/380 stations already backfilled) |
| **AWS Lambda** | `bks-ingest-lambda` | `us-east-2` | Idle (`Python 3.11`, `512 MB`, Zip) | `$0.00` | Yes (manual test / live demo) |
| **AWS Lambda** | `bks-enrich-lambda` | `us-east-2` | Idle (`Python 3.11`, Zip) | `$0.00` | Yes (manual test / live demo) |
| **SSM Parameter Store** | `/bks/SUPABASE_URL` | `us-east-2` | Active (`SecureString`, Standard) | `$0.00` | Yes |
| **SSM Parameter Store** | `/bks/SUPABASE_KEY` | `us-east-2` | Active (`SecureString`, Standard) | `$0.00` | Yes |
| **SSM Parameter Store** | `/bks/GEMINI_API_KEY` | `us-east-2` | Active (`SecureString`, Standard) | `$0.00` | Yes |
| **CloudWatch Logs** | `/aws/lambda/bks-ingest-lambda` | `us-east-2` | Active | `$0.00` | Yes (demo verification) |
| **CloudWatch Logs** | `/aws/lambda/bks-enrich-lambda` | `us-east-2` | Active | `$0.00` | Yes (demo verification) |
| **CloudWatch Alarms** | `bks-ingest-lambda-errors-alarm` | `us-east-2` | `Insufficient data` (Actions enabled) | `$0.00` | Yes (`KAN-35` monitoring demo) |
| **Amazon SNS** | `bks-ingest-lambda-alerts` *(alarm topic)* | `us-east-2` | Active | `$0.00` | Yes (paired with CloudWatch alarm) |
| **Amazon ECR** | `ctd-bikeshare-student` (`streamlit-hello-v1`) | `us-east-2` | Unused test image (`182.66 MB`) | `$0.00` | **No** (early test artifact; safe to delete anytime) |
| **IAM Roles** | `bks-ingest-lambda-role`, `bks-enrich-lambda-role`, Scheduler execution roles | Global | Active | `$0.00` | Yes |
| **AWS Budgets** | `Monitor Budget for Practicum` | Global | Active (`OK`) | `$0.00` | Keep active for cost protection |

---

## 3. Pre-Demo Status vs. Post-Demo Teardown Checklist

### Currently Paused / Safe Prior to `KAN-41` Demo
- [x] `bks-ingest-schedule` confirmed **Disabled** (`$0.00` compute/API usage).
- [x] `bks-enrich-schedule` confirmed **Disabled** after completing the 380-station backfill (`$0.00` compute/Gemini API usage).
- [x] Verified no running EC2 instances, App Runner services, NAT Gateways, or RDS databases exist in `us-east-2`.
- [x] Verified `Monitor Budget for Practicum` is in **`OK`** state at `$0.00` (`0.00%`).

### Post-Demo Teardown Checklist (Run Only After `KAN-41` Is Complete)
- [ ] Delete EventBridge schedules (`bks-ingest-schedule`, `bks-enrich-schedule`).
- [ ] Delete Lambda functions (`bks-ingest-lambda`, `bks-enrich-lambda`).
- [ ] Delete ECR repository (`ctd-bikeshare-student`) and container image (`streamlit-hello-v1`).
- [ ] Delete CloudWatch alarm (`bks-ingest-lambda-errors-alarm`) and Lambda log groups (`/aws/lambda/bks-ingest-lambda`, `/aws/lambda/bks-enrich-lambda`).
- [ ] Delete SNS alert topic and subscriptions.
- [ ] Delete SSM Parameter Store secrets (`/bks/SUPABASE_URL`, `/bks/SUPABASE_KEY`, `/bks/GEMINI_API_KEY`).
- [ ] Delete IAM execution roles and inline policies created for Lambda and EventBridge Scheduler.
- [ ] Keep `Monitor Budget for Practicum` enabled until the AWS account closes.

---

## 4. Step-by-Step Teardown Instructions (After `KAN-41`)

1. **EventBridge Scheduler (`us-east-2`):**
   * Open **Amazon EventBridge → Scheduler → Schedules**.
   * Select `bks-ingest-schedule` and `bks-enrich-schedule` → **Delete**.
2. **AWS Lambda (`us-east-2`):**
   * Open **AWS Lambda → Functions**.
   * Select `bks-ingest-lambda` and `bks-enrich-lambda` → **Actions → Delete**.
3. **Amazon ECR (`us-east-2`):**
   * Open **Amazon ECR → Repositories**.
   * Select `ctd-bikeshare-student` → **Delete** (force delete repository and `streamlit-hello-v1` image).
4. **CloudWatch & SNS (`us-east-2`):**
   * Open **CloudWatch → Alarms → All alarms** → select `bks-ingest-lambda-errors-alarm` → **Actions → Delete**.
   * Open **CloudWatch → Logs → Log groups** → select `/aws/lambda/bks-ingest-lambda` and `/aws/lambda/bks-enrich-lambda` → **Actions → Delete log group(s)**.
   * Open **Amazon SNS → Topics** → select the project alert topic → **Delete**.
5. **AWS Systems Manager Parameter Store (`us-east-2`):**
   * Open **Systems Manager → Parameter Store**.
   * Select `/bks/SUPABASE_URL`, `/bks/SUPABASE_KEY`, and `/bks/GEMINI_API_KEY` → **Delete**.
6. **IAM Roles (Global):**
   * Open **IAM → Roles** → search for `bks-` and `Amazon_EventBridge_Scheduler_LAMBDA_` → select and **Delete**.

---

## 5. How to Recreate the Deployment Anytime

All infrastructure and deployment steps are documented in this repository so the entire pipeline can be rebuilt from scratch in under 20 minutes:

* **Ingest Lambda (`KAN-32`):** [`docs/deployment/ingest_lambda.md`](./ingest_lambda.md)
* **Enrichment Lambda (`KAN-34`):** [`docs/deployment/enrich_lambda.md`](./enrich_lambda.md)
* **EventBridge Schedules (`KAN-36`):** [`docs/deployment/eventbridge_schedule.md`](./eventbridge_schedule.md)
* **General Deployment Notes (`KAN-33`):** [`docs/deployment/deployment_notes.md`](./deployment_notes.md)


# KAN-46 - ML Classifier Deployment Using AWS Lambda Container

## 1. Overview

The goal of this task is to deploy our Random Forest model
from Sprint 3 (KAN-28) to AWS Lambda using a Docker container.

The model predicts whether bike availability at each station will:

- Increase
- Decrease
- Remain unchanged

We are using the existing trained model without retraining it.

We chose Docker because our ML dependencies are large.
AWS Lambda supports ZIP packages up to 250 MB uncompressed
and container images up to 10 GB uncompressed.

## 2. System Architecture

```mermaid
flowchart TD
    A[Bike Share API] --> B[Ingestion Lambda]
    B --> C[(Supabase Raw Tables)]
    C --> D[ML Lambda Container]
    E[Parameter Store] --> D
    F[Amazon ECR] --> D
    G[Manual Invocation] --> D
    D --> H[Preparing ML Features]
    H --> I[Loading ML Model]
    I --> J[Generating Predictions]
    J --> K[JSON Response]
    D --> L[CloudWatch Logs]
```

The ML Lambda reads recent station data from Supabase,
prepares the features, loads the model, and returns predictions.

It does not modify the existing database tables.

## 3. Project Files

| File | Purpose |
| --- | --- |
| Dockerfile.ml | Building the Docker image |
| Dockerfile.ml.dockerignore | Excluding unnecessary files |
| requirements-ml.txt | Defining ML dependencies |
| ml_lambda_handler.py | Handling Lambda execution |
| bike_availability_model.joblib | Storing the trained model |
| load_training_data.py | Retrieving station history |
| transform_ml.py | Preparing data and generating predictions |
| train_model.py | Loading the model |

We also added four test files and updated the GitHub Actions
workflow to support ML testing.

## 4. Building the Docker Image

The Dockerfile uses the AWS Lambda Python 3.12 base image.

The main steps are:

- Installing Python dependencies.
- Copying the pipeline source code.
- Copying the Lambda handler.
- Copying the trained model.
- Defining the Lambda entry point.

The Docker ignore file excludes environment files,
Python cache, local datasets, and documentation.

### Build Command

From the project root, run:

```bash
docker buildx build \
    --platform linux/amd64 \
    --provenance=false \
    --load \
    -t bks-ml-lambda:local \
    -f services/pipeline/Dockerfile.ml \
    services/pipeline
```

### Build Results

| Property | Result |
| --- | --- |
| Python version | 3.12 |
| Architecture | Linux AMD64 |
| Local disk usage | 1.33 GB |
| ECR image size | Approximately 327 MB |
| Build time | Approximately 29 minutes |
| Status | Successful |

## 5. ML Model and Predictions

The trained model is stored inside the container at:

```text
/var/task/models/bike_availability_model.joblib
```

The model is loaded using joblib and uses 10 input features.

To reduce data transfer, the Lambda retrieves only the last
20 minutes of station history.

```python
predictions_df = run_complete_gold_to_ml(
    model_path=MODEL_PATH,
    require_fresh=True,
    strict_errors=True,
    history_minutes=20
)
```

The prediction process includes:

1. Loading recent station data.
2. Standardizing timestamps.
3. Removing duplicate reports.
4. Calculating bike availability changes.
5. Preparing ML features.
6. Loading the trained model.
7. Generating predictions.

Only station reports between 0 and 10 minutes old are used
for live predictions.

Predictions are returned as JSON and are not currently
saved to Supabase.

## 6. AWS Deployment and Security

### AWS Configuration

| Configuration | Value |
| --- | --- |
| Region | us-east-2 (Ohio) |
| ECR repository | bks-ml-lambda |
| Image tag | v1 |
| Lambda function | bks-ml-lambda |
| Package type | Container image |
| Architecture | x86_64 |
| Memory | 1024 MB |
| Timeout | 120 seconds |
| Ephemeral storage | 512 MB |
| IAM role | bks-ml-lambda-role |
| Trigger | Manual |
| CloudWatch retention | 7 days |
| Status | Active |

### Security

The Lambda uses the existing SecureString parameters:

- /bks/SUPABASE_URL
- /bks/SUPABASE_KEY

The credentials are retrieved at runtime using boto3.

The IAM role includes:

- AWSLambdaBasicExecutionRole for CloudWatch logging.
- ssm:GetParameter for the two required parameters.

No credentials are hardcoded in the source code.

The IAM simulator returned a denial, but the actual Lambda
successfully retrieved the credentials. No extra permissions
were added.

### Uploading the Image to ECR

Before creating resources, verify the AWS account,
team authorization, and budget.

Connecting to AWS:

```bash
aws login --region us-east-2
aws sts get-caller-identity
```

Creating the ECR repository:

```bash
aws ecr create-repository \
    --repository-name bks-ml-lambda \
    --region us-east-2 \
    --image-tag-mutability IMMUTABLE \
    --image-scanning-configuration scanOnPush=true
```

Authenticating Docker:

```bash
aws ecr get-login-password --region us-east-2 \
    | docker login \
    --username AWS \
    --password-stdin \
    ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com
```

Tagging and uploading the image:

```bash
docker tag bks-ml-lambda:local \
    ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com/bks-ml-lambda:v1

docker push \
    ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com/bks-ml-lambda:v1
```

Replace ACCOUNT_ID with the project AWS account ID.

During deployment, we resolved VPN connectivity and Docker
credential storage issues. Temporary Docker credentials were
removed after the upload.

### Creating the Lambda

After uploading the image and configuring the IAM role,
we created the Lambda using the AWS CLI.

```bash
aws lambda create-function \
    --function-name bks-ml-lambda \
    --package-type Image \
    --code ImageUri=ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com/bks-ml-lambda:v1 \
    --role arn:aws:iam::ACCOUNT_ID:role/bks-ml-lambda-role \
    --architectures x86_64 \
    --memory-size 1024 \
    --timeout 120 \
    --ephemeral-storage Size=512 \
    --region us-east-2
```

The ECR repository, IAM role, and Lambda already exist.
They do not need to be created again.

### Triggering the Lambda

The ML Lambda is triggered manually after a successful
ingestion run to make sure fresh data is available.

```bash
aws lambda invoke \
    --function-name bks-ml-lambda \
    --region us-east-2 \
    --cli-binary-format raw-in-base64-out \
    --payload '{}' \
    response.json \
    --no-cli-pager
```

No automatic EventBridge schedule was added for the ML Lambda.

### Updating the Lambda

For future updates, rebuild the Docker image, use a new
version tag such as v2, and upload it to ECR.

Then update the existing Lambda:

```bash
aws lambda update-function-code \
    --function-name bks-ml-lambda \
    --image-uri ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com/bks-ml-lambda:v2 \
    --region us-east-2
```

Uploading a new image does not automatically update Lambda.

## 7. Testing and Results

### Local Testing

| Test | Result |
| --- | --- |
| Existing pipeline tests | 45 passed |
| New ML tests | 18 passed |
| Total automated tests | 63 passed |
| Docker build | Passed |
| Model loading | Passed |
| Container integration | Passed |
| Dependency check | Passed |
| Environment file exclusion | Passed |

Running the tests using Windows Git Bash:

```bash
PYTHONPATH="services/pipeline/src;services/pipeline" \
python -m pytest services/pipeline/tests -v
```

### Live AWS Testing

The first invocation skipped predictions because the station
data was not fresh enough.

After running the ingestion Lambda, we invoked the ML Lambda
again and successfully generated 375 predictions.

| Prediction | Stations | Percentage |
| --- | --- | --- |
| Unchanged | 252 | 67.2% |
| Decrease | 78 | 20.8% |
| Increase | 45 | 12.0% |
| Total | 375 | 100% |

The ingestion collected 379 stations, while the ML Lambda
retrieved 375. The reason for this difference was not confirmed.

### CloudWatch Results

| Metric | Result |
| --- | --- |
| Records downloaded | 375 |
| Duplicate reports | 0 |
| ML features | 10 |
| Predictions | 375 |
| Execution duration | 3.11 seconds |
| Initialization duration | 6.70 seconds |
| Billed duration | 9.815 seconds |
| Maximum memory used | 336 MB |
| Memory utilization | 32.8% |

Viewing CloudWatch logs using Windows Git Bash:

```bash
MSYS_NO_PATHCONV=1 aws logs tail /aws/lambda/bks-ml-lambda \
    --since 3d \
    --region us-east-2 \
    --no-cli-pager
```

The logs confirmed successful credential retrieval,
Supabase connectivity, model loading, and prediction generation.

## 8. Limitations and Cost Management

### Limitations

The model was trained using a limited dataset.

| Metric | Model | Baseline |
| --- | --- | --- |
| Accuracy | 52.7% | 49.7% |
| Macro F1-score | 43.2% | 22.1% |

Other limitations include:

- Predictions are not saved to Supabase.
- The Lambda is triggered manually.
- Fresh station data is required.
- Live prediction accuracy has not been measured.
- Joblib uses serial processing in the Lambda environment.
- The first initialization timed out but succeeded after retrying.
- The IAM simulator denial was not fully investigated.

These issues did not prevent successful deployment.

### Estimated Costs

| Resource | Estimated Cost |
| --- | --- |
| ECR storage | $0.033 per month |
| Lambda compute per similar invocation | $0.000164 |
| Lambda compute for 1,000 similar invocations | $0.164 |

These are estimates, not actual AWS billing results.
Other charges and free-tier allowances are not included.

To control costs, we are:

- Retrieving only recent station data.
- Using manual invocation.
- Monitoring execution time and memory.
- Keeping CloudWatch logs for seven days.

Configuring log retention:

```bash
MSYS_NO_PATHCONV=1 aws logs put-retention-policy \
    --log-group-name /aws/lambda/bks-ml-lambda \
    --retention-in-days 7 \
    --region us-east-2
```

The retention policy was verified on December 6, 2026.

The existing ingestion and enrichment schedules were not modified.

## 9. Deployment Status

As of December 6, 2026:

- [x] Creating the ML Lambda handler.
- [x] Improving ML data retrieval.
- [x] Building and testing the Docker image.
- [x] Passing all 63 local tests.
- [x] Creating the ECR repository.
- [x] Uploading the Docker image.
- [x] Configuring IAM permissions.
- [x] Deploying the ML Lambda.
- [x] Testing live predictions.
- [x] Verifying CloudWatch logs.
- [x] Configuring seven-day log retention.
- [x] Updating deployment documentation.
- [ ] Finalizing the GitHub pull request.
- [ ] Verifying GitHub Actions.

## Conclusion

We successfully deployed our existing ML model to AWS Lambda
using a Docker container.

The Lambda connected to Supabase, loaded the trained model,
and generated 375 live predictions.

This deployment allows our ML model to run in the cloud
without keeping a local computer running.

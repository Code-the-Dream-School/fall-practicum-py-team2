
# KAN-46 - ML Classifier Deployment Using AWS Lambda Container

## 1. Overview

The goal of this task is to deploy our existing Random Forest model
from Sprint 3 (KAN-28) using an AWS Lambda container image.

The model predicts whether bike availability at a station will:

- Increase
- Decrease
- Remain unchanged

We are reusing the existing trained model without retraining it.

We chose a Docker container because our ML dependencies are large.
AWS Lambda supports ZIP packages up to 250 MB uncompressed and
container images up to 10 GB uncompressed.

## 2. System Architecture

The ML Lambda runs separately from the existing ingestion and
enrichment Lambda functions.

```mermaid
flowchart TD
    A[GBFS Bike Share API] --> B[Ingestion Lambda]
    B --> C[(Supabase Raw Tables)]
    C --> D[ML Lambda Container]
    E[Parameter Store] --> D
    F[Amazon ECR] --> D
    D --> G[Preparing ML Features]
    G --> H[Loading ML Model]
    H --> I[Generating Predictions]
    I --> J[Lambda Response]
    D --> K[CloudWatch Logs]
```

The ML Lambda retrieves recent station data from Supabase,
prepares the ML features, loads the trained model, and returns
predictions.

It does not modify the existing Raw or Gold database tables.

## 3. Project Files

| File | Purpose |
| --- | --- |
| Dockerfile.ml | Building the ML container image |
| Dockerfile.ml.dockerignore | Excluding unnecessary files |
| requirements-ml.txt | Defining ML dependencies |
| ml_lambda_handler.py | Handling Lambda execution |
| bike_availability_model.joblib | Storing the trained model |
| load_training_data.py | Retrieving station history |
| transform_ml.py | Preparing data and generating predictions |
| train_model.py | Loading and using the ML model |

Four test files were also added:

- test_load_training_data.py
- test_transform_ml.py
- test_ml_lambda_handler.py
- test_ml_container.py

The root requirements.txt and GitHub Actions workflow were updated
to support local and CI testing.

## 4. Building the Docker Image

The Dockerfile uses the official AWS Lambda Python 3.12 base image.

It performs the following steps:

- Installing the required Python dependencies.
- Copying the pipeline source code.
- Copying the Lambda handler.
- Copying the trained ML model.
- Defining the Lambda entry point.

The main dependencies include pandas, NumPy, SciPy,
scikit-learn, joblib, Supabase, and boto3.

Dependency versions are defined in requirements-ml.txt.

The Docker ignore file excludes environment files, Python cache,
local datasets, and documentation.

### Build Command

From the project root directory, run:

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

The Docker image was successfully built on December 4, 2026.

| Property | Result |
| --- | --- |
| Image name | bks-ml-lambda:local |
| Operating system | Linux |
| Architecture | AMD64 |
| Python version | 3.12 |
| Local disk usage | 1.33 GB |
| Reported content size | 327 MB |
| Build duration | Approximately 29 minutes |
| Status | Successful |

The local disk usage is not the exact AWS Lambda
uncompressed image size.

## 5. ML Model and Prediction Process

### Loading the Model

The trained model is included in the Docker image at:

```text
/var/task/models/bike_availability_model.joblib
```

The Lambda handler checks whether the model exists before
generating predictions.

The existing load_model() function uses joblib to load
the trained Random Forest model.

The model contains 100 estimators and uses 10 input features.

### Improving Data Retrieval

The original ML pipeline retrieves the complete station history.

To avoid downloading unnecessary records, we added an optional
timestamp filter to load_raw_history().

```python
# Filtering records by timestamp when provided
if since is not None:
    query = query.gte("last_reported", since)
```

The Lambda retrieves the last 20 minutes of station observations.

```python
predictions_df = run_complete_gold_to_ml(
    model_path=MODEL_PATH,
    require_fresh=True,
    strict_errors=True,
    history_minutes=20
)
```

This helps reduce data transfer and unnecessary processing.

The existing training workflow can still retrieve the complete
history without using the optional filter.

### Prediction Workflow

1. Loading recent station observations from Supabase.
2. Standardizing timestamps to UTC.
3. Removing duplicate station reports.
4. Calculating historical bike availability changes.
5. Preparing the 10 required ML features.
6. Loading the trained model.
7. Generating predictions.
8. Keeping the latest fresh prediction for each station.

Only predictions based on station reports between 0 and
10 minutes old are returned.

### Example Response

The following response was generated during local Docker testing
using simulated station data and the actual trained model:

```json
{
    "status": "ok",
    "prediction_count": 1,
    "predictions": [
        {
            "station_id": "101",
            "predicted_change": "Unchanged"
        }
    ]
}
```

Predictions are currently returned in the Lambda response
without being saved to Supabase.

## 6. AWS Security and Deployment

### Parameter Store and IAM

The ML Lambda will reuse the existing SecureString parameters:

- /bks/SUPABASE_URL
- /bks/SUPABASE_KEY

The handler uses boto3 to retrieve and decrypt the credentials
at runtime.

Credentials are not hardcoded or intentionally included
in the Docker image.

The proposed IAM execution role is bks-ml-lambda-role.

The role should include:

- Trusting the lambda.amazonaws.com service.
- AWSLambdaBasicExecutionRole for CloudWatch logging.
- ssm:GetParameter permission for the two required parameters.
- Restricted kms:Decrypt permission if required.

The Parameter Store permissions should be limited to:

```text
arn:aws:ssm:us-east-2:<ACCOUNT_ID>:parameter/bks/SUPABASE_URL
arn:aws:ssm:us-east-2:<ACCOUNT_ID>:parameter/bks/SUPABASE_KEY
```

### Proposed AWS Configuration

| Configuration | Value |
| --- | --- |
| Region | us-east-2 (Ohio) |
| ECR repository | bks-ml-lambda |
| Lambda function | bks-ml-lambda |
| Package type | Container image |
| Architecture | x86_64 |
| Memory | 1024 MB |
| Timeout | 120 seconds |
| Ephemeral storage | 512 MB |
| IAM role | bks-ml-lambda-role |
| Initial trigger | Manual invocation |

These settings are proposed and may change after live testing.

### Uploading the Image to Amazon ECR

Before creating AWS resources, obtain team approval and verify
the AWS account.

```bash
aws sts get-caller-identity
```

Creating the private ECR repository:

```bash
aws ecr create-repository \
    --repository-name bks-ml-lambda \
    --region us-east-2 \
    --image-tag-mutability IMMUTABLE \
    --image-scanning-configuration scanOnPush=true
```

Authenticating Docker with ECR:

```bash
aws ecr get-login-password --region us-east-2 \
    | docker login \
    --username AWS \
    --password-stdin \
    ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com
```

Tagging the image:

```bash
docker tag bks-ml-lambda:local \
    ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com/bks-ml-lambda:v1
```

Uploading the image:

```bash
docker push \
    ACCOUNT_ID.dkr.ecr.us-east-2.amazonaws.com/bks-ml-lambda:v1
```

Replace ACCOUNT_ID with the actual AWS account ID.

### Creating the Lambda Function

Using the AWS Management Console:

1. Opening Lambda in the Ohio region.
2. Selecting Create function and Container image.
3. Entering bks-ml-lambda as the function name.
4. Selecting the uploaded ECR image.
5. Selecting the x86_64 architecture.
6. Selecting the approved IAM execution role.
7. Configuring memory and timeout.
8. Creating and testing the function.

The Lambda service must have permission to retrieve
the image from ECR.

### Triggering the Lambda

The initial deployment will use manual invocation
from the AWS Lambda console.

The function should be tested shortly after a successful
ingestion run to ensure fresh station data is available.

An automatic EventBridge schedule may be considered later
after team approval.

No automatic schedule is required for initial testing.

### Updating the Deployment

For future updates, rebuild the Docker image, assign a new
version tag, upload it to ECR, and update the Lambda function.

Uploading a new image does not automatically update Lambda.

## 7. Testing and Verification

The ML Lambda was tested locally before AWS deployment.

| Test | Result |
| --- | --- |
| Existing pipeline tests | 45 passed |
| New ML tests | 18 passed |
| Total automated tests | 63 passed |
| Docker image build | Passed |
| Lambda handler import | Passed |
| Model loading | Passed |
| Prediction generation | Passed |
| Offline container integration | Passed |
| Dependency compatibility | Passed |
| Environment file check | Passed |
| Local dataset exclusion | Passed |

### Running Automated Tests

Using Windows Git Bash:

```bash
PYTHONPATH="services/pipeline/src;services/pipeline" \
python -m pytest services/pipeline/tests -v
```

Checking Docker dependencies:

```bash
docker run --rm --network none \
    --entrypoint python bks-ml-lambda:local -m pip check
```

Actual result:

```text
No broken requirements found.
```

The offline container test used the actual trained model
with mocked AWS credentials and simulated Supabase data.

Live AWS and Supabase connectivity have not yet been tested.

### Error Handling

The Lambda logs unexpected execution errors and raises them.

```python
except Exception:
    logger.exception("ML Lambda execution failed")
    raise
```

This allows AWS to recognize execution failures.

Missing or outdated station data results in skipped predictions
rather than an execution failure.

## 8. Limitations and Cost Management

The existing ML model was trained using a limited dataset.

| Metric | Model | Baseline |
| --- | --- | --- |
| Accuracy | 52.7% | 49.7% |
| Macro F1-score | 43.2% | 22.1% |

KAN-46 focuses on deploying the existing model, not improving
its accuracy.

The following practices help control AWS costs:

- Retrieving only recent station observations.
- Using manual invocation during initial testing.
- Avoiding unnecessary scheduled executions.
- Monitoring Lambda duration and memory usage.
- Monitoring ECR storage and CloudWatch usage.
- Reviewing unused resources with the team before cleanup.

Actual AWS costs and performance improvements have not
yet been measured.

## 9. Current Deployment Status

As of December 4, 2026:

- [x] Creating the ML Lambda handler.
- [x] Improving ML data retrieval.
- [x] Creating Docker configuration.
- [x] Building the Docker image.
- [x] Testing the trained model inside Docker.
- [x] Passing all 63 local automated tests.
- [x] Verifying dependencies and file exclusions.
- [ ] Obtaining team approval for AWS deployment.
- [ ] Creating the ECR repository.
- [ ] Configuring the IAM execution role.
- [ ] Deploying the ML Lambda.
- [ ] Testing live predictions and CloudWatch logs.
- [ ] Verifying GitHub Actions.

No new AWS resources have been created for KAN-46 yet.

This document will be updated with actual AWS deployment
results after live testing.

# Using the AWS Lambda Python 3.12 base image
FROM public.ecr.aws/lambda/python:3.12

# Copying the ML dependencies file
COPY requirements-ml.txt ${LAMBDA_TASK_ROOT}/

# Installing the required Python dependencies
RUN pip install --no-cache-dir \
    -r ${LAMBDA_TASK_ROOT}/requirements-ml.txt \
    --target ${LAMBDA_TASK_ROOT}

# Copying the pipeline source code
COPY src/pipeline/ ${LAMBDA_TASK_ROOT}/pipeline/

# Copying the ML Lambda handler
COPY ml_lambda_handler.py ${LAMBDA_TASK_ROOT}/

# Copying the trained ML model
COPY models/bike_availability_model.joblib ${LAMBDA_TASK_ROOT}/models/

# Defining the Lambda handler
CMD ["ml_lambda_handler.lambda_handler"]

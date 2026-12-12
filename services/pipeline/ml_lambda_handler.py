import os
import logging
from pathlib import Path

import boto3
from pipeline.ml.transform_ml import run_complete_gold_to_ml

# Configuring logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Defining the model path
MODEL_PATH = (
    Path(__file__).resolve().parent
    / "models"
    / "bike_availability_model.joblib"
)
# Loading Supabase credentials securely
def load_secrets():
    if os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_KEY"):
        return

    # Connecting to AWS Systems Manager
    ssm = boto3.client("ssm")

    # Retrieving parameter names
    parameters = {
        "SUPABASE_URL": "/bks/SUPABASE_URL",
        "SUPABASE_KEY": "/bks/SUPABASE_KEY",
    }

    # Retrieving and decrypting credentials
    for env_name, parameter_name in parameters.items():
        response = ssm.get_parameter(
            Name=parameter_name,
            WithDecryption=True
        )

        os.environ[env_name] = response["Parameter"]["Value"]

    logger.info("Supabase credentials loaded successfully")

# Handling the ML Lambda invocation
def run_ml_predictions(event, context):
    logger.info("Starting ML Lambda execution")

    # Checking the model file
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"Model not found: {MODEL_PATH}")

    # Loading database credentials
    load_secrets()

    # Generating ML predictions using recent station observations
    predictions_df = run_complete_gold_to_ml(
        model_path=MODEL_PATH,
        require_fresh=True,
        strict_errors=True,
        history_minutes=20
    )
    # Checking for empty results
    if predictions_df.empty:
        logger.warning("No station data available")
        return {
            "status": "skipped",
            "reason": "No station data available",
            "prediction_count": 0
        }

    # Checking if predictions were generated
    if "predicted_change" not in predictions_df.columns:
        logger.warning("ML predictions were not generated")
        return {
            "status": "skipped",
            "reason": "ML predictions were not generated",
            "prediction_count": 0
        }
    # Selecting prediction columns
    results = predictions_df[
        ["station_id", "predicted_change"]
    ].to_dict(orient="records")

    # Logging prediction results
    logger.info("Generated %s predictions", len(results))

    # Returning the prediction response
    return {
        "status": "ok",
        "prediction_count": len(results),
        "predictions": results
    }

# Handling Lambda execution errors
def lambda_handler(event, context):
    try:
        return run_ml_predictions(event, context)

    except Exception:
        logger.exception("ML Lambda execution failed")
        raise

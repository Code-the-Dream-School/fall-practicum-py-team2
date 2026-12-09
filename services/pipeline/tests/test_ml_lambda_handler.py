import pandas as pd
import pytest
import ml_lambda_handler as handler


# Testing successful ML predictions
def test_ml_lambda_success(monkeypatch, tmp_path):

    # Creating a temporary model file
    model_path = tmp_path / "model.joblib"
    model_path.touch()

    # Replacing the original model path
    monkeypatch.setattr(handler, "MODEL_PATH", model_path)

    # Mocking credential retrieval
    monkeypatch.setattr(handler, "load_secrets", lambda: None)

    # Creating sample prediction results
    predictions = pd.DataFrame({
        "station_id": ["101", "102"],
        "predicted_change": ["Increase", "Decrease"]
    })

    # Mocking the ML prediction function
    monkeypatch.setattr(
        handler,
        "run_complete_gold_to_ml",
        lambda **kwargs: predictions
    )

    # Executing the Lambda handler
    result = handler.lambda_handler({}, None)

    # Verifying the returned results
    assert result["status"] == "ok"
    assert result["prediction_count"] == 2
    assert result["predictions"] == [
        {"station_id": "101", "predicted_change": "Increase"},
        {"station_id": "102", "predicted_change": "Decrease"}
    ]

# Testing Lambda execution with empty station data
def test_ml_lambda_empty_data(monkeypatch, tmp_path):

    # Creating a temporary model file
    model_path = tmp_path / "model.joblib"
    model_path.touch()

    # Replacing the original model path
    monkeypatch.setattr(handler, "MODEL_PATH", model_path)

    # Mocking credential retrieval
    monkeypatch.setattr(handler, "load_secrets", lambda: None)

    # Creating an empty DataFrame
    predictions = pd.DataFrame()

    # Mocking the ML prediction function
    monkeypatch.setattr(
        handler,
        "run_complete_gold_to_ml",
        lambda **kwargs: predictions
    )

    # Executing the Lambda handler
    result = handler.lambda_handler({}, None)

    # Verifying the returned results
    assert result["status"] == "skipped"
    assert result["prediction_count"] == 0
    assert result["reason"] == "No station data available"

# Testing Lambda execution when ML predictions are unavailable
def test_ml_lambda_no_predictions(monkeypatch, tmp_path):

    # Creating a temporary model file
    model_path = tmp_path / "model.joblib"
    model_path.touch()

    # Replacing the original model path
    monkeypatch.setattr(handler, "MODEL_PATH", model_path)

    # Mocking credential retrieval
    monkeypatch.setattr(handler, "load_secrets", lambda: None)

    # Creating station data without ML predictions
    station_data = pd.DataFrame({
        "station_id": ["101", "102"],
        "num_bikes_available": [5, 8]
    })

    # Mocking the ML function returning data without predictions
    monkeypatch.setattr(
        handler,
        "run_complete_gold_to_ml",
        lambda **kwargs: station_data
    )

    # Executing the Lambda handler
    result = handler.lambda_handler({}, None)

    # Verifying that predictions were skipped
    assert result["status"] == "skipped"
    assert result["prediction_count"] == 0
    assert result["reason"] == "ML predictions were not generated"

# Testing Lambda execution when the model file is missing
def test_ml_lambda_missing_model(monkeypatch, tmp_path):

    # Defining a model path that does not exist
    model_path = tmp_path / "missing_model.joblib"

    # Replacing the original model path
    monkeypatch.setattr(handler, "MODEL_PATH", model_path)

    # Verifying that the model file does not exist
    assert not model_path.exists()

    # Verifying that Lambda raises the expected exception
    with pytest.raises(FileNotFoundError, match="Model not found"):
        handler.lambda_handler({}, None)

# Testing Lambda execution when ML processing fails
def test_ml_lambda_processing_error(monkeypatch, tmp_path):

    # Creating a temporary model file
    model_path = tmp_path / "model.joblib"
    model_path.touch()

    # Replacing the original model path
    monkeypatch.setattr(handler, "MODEL_PATH", model_path)

    # Mocking credential retrieval
    monkeypatch.setattr(handler, "load_secrets", lambda: None)

    # Simulating an unexpected processing error
    def mock_ml_failure(**kwargs):
        raise ValueError("Invalid ML input data")

    # Replacing the ML function with the failing function
    monkeypatch.setattr(
        handler,
        "run_complete_gold_to_ml",
        mock_ml_failure
    )

    # Verifying that Lambda propagates the exception
    with pytest.raises(ValueError, match="Invalid ML input data"):
        handler.lambda_handler({}, None)

# Testing credential retrieval when credentials already exist
def test_ml_lambda_existing_credentials(monkeypatch):

    # Setting temporary environment variables
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "fake-test-key")

    # Preventing unexpected AWS connections
    def mock_aws_client(*args, **kwargs):
        pytest.fail("AWS should not be called")

    # Replacing the AWS client
    monkeypatch.setattr(
        handler.boto3,
        "client",
        mock_aws_client
    )

    # Executing the credential loading function
    handler.load_secrets()

# Testing credential retrieval from AWS Systems Manager
def test_ml_lambda_load_secrets(monkeypatch):

    # Registering environment variables for automatic cleanup
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_KEY", "")

    # Removing credentials to simulate a fresh Lambda environment
    monkeypatch.delenv("SUPABASE_URL")
    monkeypatch.delenv("SUPABASE_KEY")

    # Creating fake AWS parameter values
    parameters = {
        "/bks/SUPABASE_URL": "https://example.supabase.co",
        "/bks/SUPABASE_KEY": "fake-test-key"
    }

    # Creating a mocked SSM client
    class MockSSM:

        def get_parameter(self, Name, WithDecryption):

            # Verifying that decryption is enabled
            assert WithDecryption is True

            # Returning a simulated AWS response
            return {
                "Parameter": {
                    "Value": parameters[Name]
                }
            }

    # Mocking the AWS client creation
    def mock_aws_client(service_name):
        assert service_name == "ssm"
        return MockSSM()

    # Replacing the real AWS client
    monkeypatch.setattr(
        handler.boto3,
        "client",
        mock_aws_client
    )

    # Executing the credential loading function
    handler.load_secrets()

    # Verifying that credentials were loaded
    assert handler.os.getenv("SUPABASE_URL") == parameters[
        "/bks/SUPABASE_URL"
    ]

    assert handler.os.getenv("SUPABASE_KEY") == parameters[
        "/bks/SUPABASE_KEY"
    ]
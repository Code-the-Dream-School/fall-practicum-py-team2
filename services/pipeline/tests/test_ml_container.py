import pandas as pd
from unittest.mock import patch
import ml_lambda_handler as handler


# Testing the complete ML Lambda using the real trained model
# Mocking AWS credentials and Supabase data to avoid external connections
def test_ml_container():

    # Creating recent timestamps
    now = pd.Timestamp.now(tz="UTC")

    # Creating simulated station history
    station_history = pd.DataFrame({
        "station_id": ["101", "101"],
        "num_bikes_available": [7, 5],
        "capacity": [20, 20],
        "num_docks_available": [13, 15],
        "num_ebikes_available": [2, 2],
        "lat": [37.77, 37.77],
        "lon": [-122.41, -122.41],
        "last_reported": [
            now - pd.Timedelta(minutes=7),
            now - pd.Timedelta(minutes=2)
        ],
        "collected_at": [
            now - pd.Timedelta(minutes=6),
            now - pd.Timedelta(minutes=1)
        ]
    })

    # Mocking credential loading and database access
    with patch.object(handler, "load_secrets"), patch(
        "pipeline.ml.transform_ml.load_complete_station_history",
        return_value=station_history
    ):

        # Executing the Lambda handler
        response = handler.lambda_handler({}, None)

    # Verifying the Lambda response
    assert response["status"] == "ok"
    assert response["prediction_count"] == 1
    assert response["predictions"][0]["station_id"] == "101"

    # Verifying the prediction category
    assert response["predictions"][0]["predicted_change"] in [
        "Increase",
        "Decrease",
        "Unchanged"
    ]

    # Displaying the prediction response
    print("Lambda response:", response)
    print("ML integration test passed successfully")


# Running the test directly inside Docker
if __name__ == "__main__":
    test_ml_container()
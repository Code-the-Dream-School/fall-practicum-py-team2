import pandas as pd
import pytest

from pipeline.ml.transform_ml import transform_ml, StaleDataError, run_complete_gold_to_ml
from pipeline.ml.load_training_data import remove_duplicate_reports



# Testing ML predictions with outdated station reports
def test_transform_ml_stale_data():

    # Getting the current UTC time
    current_time = pd.Timestamp.now(tz="UTC")

    # Creating outdated station observations
    station_data = pd.DataFrame({
        "station_id": ["101", "102"],
        "num_bikes_available": [5, 8],
        "last_reported": [
            current_time - pd.Timedelta(minutes=15),
            current_time - pd.Timedelta(minutes=20)
        ]
    })

    # Verifying that outdated data raises an exception
    with pytest.raises(StaleDataError, match="Station data must be"):
        transform_ml(
            station_data,
            model_path="unused_model.joblib",
            require_fresh=True
        )

# Testing duplicate station report removal
def test_remove_duplicate_reports():

    # Getting the current UTC time
    current_time = pd.Timestamp.now(tz="UTC")

    # Creating station observations with duplicate reports
    station_data = pd.DataFrame({
        "station_id": ["001", "001", "001"],
        "num_bikes_available": [5, 7, 8],
        "last_reported": [
            current_time - pd.Timedelta(minutes=8),
            current_time - pd.Timedelta(minutes=3),
            current_time - pd.Timedelta(minutes=3)
        ],
        "collected_at": [
            current_time - pd.Timedelta(minutes=7),
            current_time - pd.Timedelta(minutes=2),
            current_time - pd.Timedelta(minutes=1)
        ]
    })

    # Removing duplicate station reports
    result = remove_duplicate_reports(station_data)

    # Verifying the number of remaining records
    assert len(result) == 2

    # Verifying that the latest collected record is preserved
    assert result["num_bikes_available"].tolist() == [5, 8]

# Testing individual station freshness
def test_transform_ml_station_freshness(monkeypatch):

    # Getting the current UTC time
    current_time = pd.Timestamp.now(tz="UTC")

    # Creating fresh and outdated station observations
    station_data = pd.DataFrame({
        "station_id": ["101", "102", "103"],
        "num_bikes_available": [5, 8, 12],
        "capacity": [20, 20, 30],
        "num_docks_available": [15, 12, 18],
        "num_ebikes_available": [2, 3, 4],
        "lat": [37.77, 37.78, 37.79],
        "lon": [-122.41, -122.42, -122.43],
        "last_reported": [
            current_time - pd.Timedelta(minutes=2),
            current_time - pd.Timedelta(minutes=5),
            current_time - pd.Timedelta(minutes=11)
        ],
        "collected_at": [current_time] * 3
    })

    # Mocking the trained model loading
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.load_model",
        lambda path: None
    )

    # Mocking model predictions
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.predict_availability",
        lambda model, X: ["Increase"] * len(X)
    )

    # Generating predictions using the real transformation
    result = transform_ml(
        station_data,
        model_path="unused_model.joblib",
        require_fresh=True
    )

    # Verifying that only fresh stations are returned
    assert len(result) == 2
    assert set(result["station_id"]) == {"101", "102"}
# Testing historical ML predictions
def test_transform_ml_historical_data(monkeypatch):

    # Creating historical station observations
    historical_time = pd.Timestamp("2026-11-12 15:00:00", tz="UTC")

    station_data = pd.DataFrame({
        "station_id": ["101", "102"],
        "num_bikes_available": [5, 8],
        "capacity": [20, 20],
        "num_docks_available": [15, 12],
        "num_ebikes_available": [2, 3],
        "lat": [37.77, 37.78],
        "lon": [-122.41, -122.42],
        "last_reported": [
            historical_time,
            historical_time - pd.Timedelta(minutes=5)
        ],
        "collected_at": [historical_time] * 2
    })

    # Mocking the trained model loading
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.load_model",
        lambda path: None
    )

    # Mocking model predictions
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.predict_availability",
        lambda model, X: ["Increase"] * len(X)
    )

    # Generating predictions using historical data
    result = transform_ml(
        station_data,
        model_path="unused_model.joblib",
        require_fresh=False
    )

    # Verifying that historical predictions are returned
    assert len(result) == 2
    assert set(result["station_id"]) == {"101", "102"}
    assert result["predicted_change"].tolist() == [
        "Increase", "Increase"
    ]

# Testing duplicate removal and historical features
def test_transform_ml_duplicate_integration(monkeypatch):

    # Getting the current UTC time
    current_time = pd.Timestamp.now(tz="UTC")

    # Creating station observations with duplicate reports
    station_data = pd.DataFrame({
        "station_id": ["101", "101", "101"],
        "num_bikes_available": [5, 7, 8],
        "capacity": [20, 20, 20],
        "num_docks_available": [15, 13, 12],
        "num_ebikes_available": [2, 2, 3],
        "lat": [37.77] * 3,
        "lon": [-122.41] * 3,
        "last_reported": [
            current_time - pd.Timedelta(minutes=8),
            current_time - pd.Timedelta(minutes=3),
            current_time - pd.Timedelta(minutes=3)
        ],
        "collected_at": [
            current_time - pd.Timedelta(minutes=7),
            current_time - pd.Timedelta(minutes=2),
            current_time - pd.Timedelta(minutes=1)
        ]
    })

    # Mocking the trained model loading
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.load_model",
        lambda path: None
    )

    # Mocking model predictions
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.predict_availability",
        lambda model, X: ["Increase"] * len(X)
    )

    # Generating ML predictions
    result = transform_ml(
        station_data,
        model_path="unused_model.joblib",
        require_fresh=True
    )

    # Verifying the latest station observation
    assert len(result) == 1
    assert result.iloc[0]["num_bikes_available"] == 8

    # Verifying historical features
    assert result.iloc[0]["previous_bike_change"] == 3
    assert result.iloc[0]["has_recent_history"] == 1

# Testing strict error handling
def test_run_complete_gold_to_ml_strict_error(monkeypatch):

    # Creating sample station data
    station_data = pd.DataFrame({
        "station_id": ["101"]
    })

    # Mocking station history loading
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.load_complete_station_history",
        lambda since=None: station_data
    )

    # Mocking Gold availability transformation
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.add_gold_availability",
        lambda df: df
    )

    # Simulating an ML processing error
    def mock_transform_error(*args, **kwargs):
        raise ValueError("Invalid ML input data")

    # Replacing the ML transformation
    monkeypatch.setattr(
        "pipeline.ml.transform_ml.transform_ml",
        mock_transform_error
    )

    # Verifying that the processing error is raised
    with pytest.raises(ValueError, match="Invalid ML input data"):
        run_complete_gold_to_ml(
            model_path="unused_model.joblib",
            require_fresh=True,
            strict_errors=True
        )

# Testing the station history time window
def test_run_complete_gold_to_ml_history_window(monkeypatch):

    # Getting the current UTC time
    current_time = pd.Timestamp.now(tz="UTC")

    # Creating a dictionary for capturing the timestamp
    captured = {}

    # Mocking station history loading
    def mock_load_history(since=None):
        captured["since"] = since
        return pd.DataFrame()

    monkeypatch.setattr(
        "pipeline.ml.transform_ml.load_complete_station_history",
        mock_load_history
    )

    # Running the ML pipeline with a 20-minute history window
    result = run_complete_gold_to_ml(
        model_path="unused_model.joblib",
        require_fresh=True,
        strict_errors=True,
        history_minutes=20
    )

    # Converting the captured timestamp
    since = pd.Timestamp(captured["since"])

    # Calculating the requested history duration
    history_age = (current_time - since).total_seconds() / 60

    # Verifying the history window and empty result
    assert history_age == pytest.approx(20, abs=0.1)
    assert result.empty
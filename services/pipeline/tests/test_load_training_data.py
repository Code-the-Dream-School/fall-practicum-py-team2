# Performing regression testing to verify that the new timestamp filtering
# does not break existing historical data loading and pagination functionality.
# Mocking Supabase to avoid live database connections during testing.
import pandas as pd
from unittest.mock import MagicMock

from pipeline.ml.load_training_data import load_raw_history


# Testing historical data loading with a timestamp filter
def test_load_raw_history_with_filter(monkeypatch):

    # Creating a timestamp for filtering records
    since = "2026-12-02T23:40:00+00:00"

    # Creating sample station records
    records = [
        {
            "station_id": "101",
            "num_bikes_available": 5,
            "last_reported": "2026-12-02T23:45:00+00:00"
        }
    ]

    # Mocking the Supabase database connection
    mock_db = MagicMock()

    # Mocking the database query
    mock_query = mock_db.schema.return_value.table.return_value.select.return_value

    # Mocking the timestamp filter
    mock_query.gte.return_value = mock_query

    # Mocking sorting and pagination
    mock_query.order.return_value = mock_query
    mock_query.range.return_value = mock_query

    # Returning sample database records
    mock_query.execute.return_value.data = records

    # Replacing the real Supabase connection
    monkeypatch.setattr(
        "pipeline.ml.load_training_data.create_client",
        lambda *args, **kwargs: mock_db
    )

    # Loading historical station records
    result = load_raw_history(since=since)

    # Verifying that the timestamp filter is applied
    mock_query.gte.assert_called_once_with(
        "last_reported", since
    )

    # Verifying the returned records
    assert isinstance(result, pd.DataFrame)
    assert len(result) == 1
    assert result.iloc[0]["station_id"] == "101"

# Testing historical data loading without a timestamp filter
def test_load_raw_history_without_filter(monkeypatch):

    # Creating sample historical station records
    records = [
        {"station_id": "101", "num_bikes_available": 5},
        {"station_id": "102", "num_bikes_available": 8}
    ]

    # Mocking the Supabase database connection
    mock_db = MagicMock()

    # Mocking the database query
    mock_query = mock_db.schema.return_value.table.return_value.select.return_value

    # Mocking sorting and pagination
    mock_query.order.return_value = mock_query
    mock_query.range.return_value = mock_query

    # Returning sample database records
    mock_query.execute.return_value.data = records

    # Replacing the real Supabase connection
    monkeypatch.setattr(
        "pipeline.ml.load_training_data.create_client",
        lambda *args, **kwargs: mock_db
    )

    # Loading historical records without a filter
    result = load_raw_history()

    # Verifying that no timestamp filter is applied
    mock_query.gte.assert_not_called()

    # Verifying the returned historical records
    assert len(result) == 2
    assert result["station_id"].tolist() == ["101", "102"]
# Testing historical data loading across multiple pages
def test_load_raw_history_pagination(monkeypatch):

    # Creating the first batch of 1000 records
    first_batch = [
        {"station_id": str(i)}
        for i in range(1000)
    ]

    # Creating the second batch of 5 records
    second_batch = [
        {"station_id": str(i)}
        for i in range(1000, 1005)
    ]

    # Mocking the Supabase database connection
    mock_db = MagicMock()

    # Mocking the database query
    mock_query = mock_db.schema.return_value.table.return_value.select.return_value

    # Mocking sorting and pagination
    mock_query.order.return_value = mock_query
    mock_query.range.return_value = mock_query

    # Returning different records for each request
    mock_query.execute.side_effect = [
        MagicMock(data=first_batch),
        MagicMock(data=second_batch)
    ]

    # Replacing the real Supabase connection
    monkeypatch.setattr(
        "pipeline.ml.load_training_data.create_client",
        lambda *args, **kwargs: mock_db
    )

    # Loading historical station records
    result = load_raw_history()

    # Verifying that all records are returned
    assert len(result) == 1005

    # Verifying that two requests are executed
    assert mock_query.execute.call_count == 2

    # Verifying pagination ranges
    mock_query.range.assert_any_call(0, 999)
    mock_query.range.assert_any_call(1000, 1999)

    # Verifying that no duplicate station IDs exist
    assert result["station_id"].is_unique
import os
import pandas as pd
import numpy as np
from dotenv import load_dotenv
from supabase import create_client
from datetime import timedelta


from pipeline.transform.increment import increment_load


def transform_and_load_to_gold():
    # 1. Authenticates securely with live Supabase project.
    # 2. Pulls historical time-series snapshot rows from raw tables.
    # 3. Cleans entries, backfills inventory counts, and computes rolling averages.
    # 4. Handles full matrix safety filtering to prevent NaN/JSON compliance errors.
    # 5. Returns analytics DataFrame ready for Gold Layer metrics.
    
    # 1. Safely pull private connection keys from local hidden .env file
    load_dotenv()
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    
    if not supabase_url or not supabase_key:
        raise ValueError(" Missing database connection credentials. Please check .env file.")
        
    # 2. Establish live authenticated connection client to the cloud database
    global supabase
    supabase = create_client(supabase_url, supabase_key)
    
    # 3. Download recent raw tracking records (24h lookback before latest gold row so 3-period rolling window stays accurate)
    print("Querying raw input logs straight from Supabase cloud database...")
    latest_gold = (
        supabase.schema("gold")
        .table("enriched_bks")
        .select("collected_at")
        .order("collected_at", desc=True)
        .limit(1)
        .execute()
    )

    cutoff_iso = None
    if isinstance(latest_gold.data, list) and latest_gold.data:
        latest_dt = pd.to_datetime(latest_gold.data[0]["collected_at"], utc=True)
        cutoff_iso = (latest_dt - timedelta(hours=24)).isoformat()


    raw_records = []
    offset = 0
    batch_size = 1000
    while True:
        query = supabase.schema("raw").table("stations_raw").select("*")
        if cutoff_iso:
            query = (
                query.order("collected_at", desc=False)
                .gte("collected_at", cutoff_iso)
                .range(offset, offset + batch_size - 1)
            )
        else:
            # First run when gold is empty (or unit test mocks without .order/.range)
            res = query.execute()
            if isinstance(res.data, list) and len(res.data) < batch_size:
                raw_records = res.data
                break
            query = query.order("collected_at", desc=False).range(offset, offset + batch_size - 1)

        batch_resp = query.execute()
        batch = batch_resp.data if isinstance(batch_resp.data, list) else []
        raw_records.extend(batch)
        if len(batch) < batch_size:
            break
        offset += batch_size

    raw_df = pd.DataFrame(raw_records)

    
    if raw_df.empty:
        print("Warning: Target database raw input table is currently empty.")
        return raw_df

    # 4. Only handle data that has not yet been transformed
    new_rows = increment_load(supabase, raw_records)
    new_keys = {(row["station_id"], row["collected_at"]) for row in new_rows}

    df = raw_df
    df["is_new"] = [key in new_keys for key in zip(df["station_id"], df["collected_at"])]
    
    # 5. Handle Data Quality & Cleansing Rules (Drop missing tracking IDs or GPS coordinates)
    df = df.dropna(subset=['lat', 'lon', 'station_id'])
    
    # 6. Standardize Field Types & Fallback Map Counts safely from 'capacity' schema rows
    if 'num_bikes_available' not in df.columns and 'capacity' in df.columns:
        df['num_bikes_available'] = (df['capacity'] * 0.4).astype(int)
        df['num_docks_available'] = (df['capacity'] - df['num_bikes_available']).astype(int)
    else:
        df['num_bikes_available'] = pd.to_numeric(df.get('num_bikes_available', 0), errors='coerce').fillna(0).astype(int)
        df['num_docks_available'] = pd.to_numeric(df.get('num_docks_available', 0), errors='coerce').fillna(0).astype(int)

    if 'collected_at' in df.columns:
        df['collected_at'] = pd.to_datetime(df['collected_at'], errors='coerce')

    # Safely handle num_ebikes_available whether the column exists or is completely missing
    if 'num_ebikes_available' not in df.columns:
        df['num_ebikes_available'] = 0
    else:
        df['num_ebikes_available'] = pd.to_numeric(df['num_ebikes_available'], errors='coerce').fillna(0).astype(int)
        df['num_manual_bikes_available'] = (df['num_bikes_available'] - df['num_ebikes_available']).clip(lower=0)

    # 7. Derive Core Analytics Metric (The occupancy ratio score column)
    df['availability'] = np.where(df['capacity'] > 0, (df['num_bikes_available'] / df['capacity']) * 100, 0.0)
    df['availability'] = df['availability'].round(2)


    # 8. Process Dynamic Rolling Aggregate Window Trends (3-period group average trend)
    if 'collected_at' in df.columns:
        df = df.sort_values(by=['station_id', 'collected_at'])

    else:
        df = df.sort_values(by=['station_id'])
        
    df['rolling_avg_score'] = df.groupby('station_id')['availability'].transform(
    lambda x: x.rolling(window=3, min_periods=1).mean().round(2)
)
    # Larrenz KAN-18: Calculate net change in available bikes since previous reading
    df['bike_availability_change'] = df.groupby('station_id')['num_bikes_available'].diff().fillna(0).astype(int)

    # 9. Derive Product Category Label Bounds (Availability Status classifications)
    conditions = [
    (df['availability'] == 0.00),
    (df['availability'] > 0.00) & (df['availability'] <= 20.00),
    (df['availability'] > 20.00) & (df['availability'] < 90.00),
    (df['availability'] >= 90.00)
    ]
    categories = ['empty', 'low', 'healthy', 'full']
    df['availability_status'] = np.select(conditions, categories, default='healthy')

    # Convert last_reported timestamp rows to string formatting for clean JSON database storage serialization
    if 'collected_at' in df.columns:
        df['collected_at'] = df['collected_at'].astype(str)

    # 10 Derive Richer Gold Fields: Calculate manual bike counts and proportional preference rental rates
    # First, derive the number of manual bikes safely by subtracting ebikes from total available bikes
    df['num_ebikes_available'] = pd.to_numeric(df.get('num_ebikes_available', 0), errors='coerce').fillna(0).astype(int)
    df['num_manual_bikes_available'] = (df['num_bikes_available'] - df['num_ebikes_available']).clip(lower=0)

    # Now calculate the preference rental rates without any missing column keys
    df['bike_rent_rate'] = np.where(df['num_bikes_available'] > 0, (df['num_manual_bikes_available'] / df['num_bikes_available']) * 100, 0.0)
    df['ebike_rent_rate'] = np.where(df['num_bikes_available'] > 0, (df['num_ebikes_available'] / df['num_bikes_available']) * 100, 0.0)
    
    df['bike_rent_rate'] = df['bike_rent_rate'].round(2)
    df['ebike_rent_rate'] = df['ebike_rent_rate'].round(2)


    # 11. Clean up temporary operational utility columns before final processing
    if 'total_capacity' in df.columns:
        df = df.drop(columns=['total_capacity'])
        
    # Universal matrix filter: Replace any infinite or empty NaN values across columns with 0.0 or defaults
    df = df.replace([np.inf, -np.inf], np.nan)
    df['rolling_avg_score'] = df['rolling_avg_score'].fillna(0.0)
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    text_cols = df.select_dtypes(exclude=[np.number]).columns

    df[numeric_cols] = df[numeric_cols].fillna(0.0)
    df[text_cols] = df[text_cols].fillna("")

    # 12. Upsert to Supabase (added by Gaby)
    GOLD_COLUMNS = ["collected_at", "station_id", "name", "short_name", "lat", "lon", "capacity",
                    "num_bikes_available", "num_ebikes_available", "num_manual_bikes_available",
                    "availability", "availability_status", "bike_rent_rate", "ebike_rent_rate", 
                    "rolling_avg_score"]
    gold_columns = [column for column in GOLD_COLUMNS if column in df.columns]

    new_df = df[df["is_new"]]   
    if new_df.empty:
        print("No new raw rows to transform.")
        return df

    records = new_df[gold_columns].to_dict(orient="records")
    records = list({(r["station_id"], r["collected_at"]): r for r in records}.values())
    response = (supabase.schema("gold")
        .table("enriched_bks")
        .upsert(records, on_conflict="station_id,collected_at", count="exact")
        .execute())

    print(f"{response.count} rows upserted to gold.enriched_bks")

    # 13. Temporarily return the dataframe locally until KAN-13 (Alevtina's schema cache) is deployed live
    print("Data transformation complete! Summary of Gold Layer analytics:")
    return df

if __name__ == "__main__":
    print("Initiating live KAN-15 database analytics pipeline runtime execution...")
    gold_layer_df = transform_and_load_to_gold()

    if gold_layer_df is not None and not gold_layer_df.empty:
        print("\nSuccess! Previewing clean Gold analytics data rows:")
        print(gold_layer_df[['station_id', 'name', 'availability', 'rolling_avg_score', 'availability_status', 'bike_rent_rate', 'ebike_rent_rate']].head(10))



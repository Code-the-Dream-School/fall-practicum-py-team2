# increment_load function determines what part of data was not processed yet. It returns the collection of records which must be processed.
def increment_load(supabase, raw_rows):
    if not raw_rows:
        print("Records to classify: 0 (skipping 0 already enriched)")
        return []

    min_ts = min(row["collected_at"] for row in raw_rows)
    already_done = set()
    offset = 0
    batch_size = 1000

    while True:
        enriched_response = (
            supabase.schema("gold")
            .table("enriched_bks")
            .select("station_id", "collected_at")
            .gte("collected_at", min_ts)
            .range(offset, offset + batch_size - 1)
            .execute()
        )
        batch = enriched_response.data or []
        for row in batch:
            already_done.add((row["station_id"], row["collected_at"]))

        if len(batch) < batch_size:
            break
        offset += batch_size

    to_classify = [row for row in raw_rows if (row["station_id"], row["collected_at"]) not in already_done]
    print(f"Records to classify: {len(to_classify)} (skipping {len(already_done)} already enriched)")
    return to_classify

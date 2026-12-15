# End-to-End Pipeline Run

## EventBridge Schedule Triggers Lambda

The EventBridge schedule successfully triggers the Lambda function, allowing the pipeline to run automatically without manual intervention.

## CloudWatch Logs

The execution is recorded in CloudWatch Logs, which confirm that the pipeline completed successfully.

The logs show:
- 378 rows upserted to `stations_raw`.
- 642 rows upserted to `bike_information`.
- All records were processed and upserted to `enriched_bks`.

## Database Tables

New records appear in both the raw and gold tables. The number of records in the enriched table matches the number of records in the raw table, confirming that all raw records were processed and upserted.

## Dashboard

The dashboard was successfully deployed to Amazon ECS and is accessible at:

[http://13.184.77.210:8501/](http://13.184.77.210:8501/)

It displays the latest data through visualizations and tables.

## Second Pipeline Run

We triggered a second pipeline run to verify the incremental loading mechanism. No duplicate records were created, confirming that the incremental load works as expected.

## Non-Happy-Path Check

During testing, we encountered an issue that prevented the pipeline from processing all new records. The logs showed that more than 350 records were upserted into the raw table, but only 8 were processed, while 10,000 records were skipped as already processed.

We identified the cause: the Supabase API query was returning only the first 10,000 records due to its query result limit. Since those records had already been processed, the pipeline failed to identify the remaining new records.

We addressed this issue by implementing pagination to retrieve records beyond the 10,000-record limit.

We also encountered variable type-related errors during execution, which were identified through CloudWatch logs and addressed.
# Dead-Letter Queue Deployment Guide (KAN-45)

## 1. Overview

The dead-letter queue (DLQ) stores failed events from
the Ingest Lambda and EventBridge Scheduler.

It supports error investigation, event recovery,
and removal of unnecessary messages.

## 2. Creating the DLQ

```bash
# Creating the dead-letter queue
aws sqs create-queue \
  --queue-name bks-ingest-dlq \
  --attributes MessageRetentionPeriod=1209600 \
  --region us-east-2
```

### Queue Settings

- Queue name: `bks-ingest-dlq`
- Region: `us-east-2`
- Queue type: Standard
- Message retention: 14 days
- Visibility timeout: 30 seconds
- Encryption: Enabled

## 3. Configuring IAM and Connecting the DLQ

### IAM Permissions

The Lambda and Scheduler IAM roles require permission
to send failed events to the SQS queue.

- Lambda role: `bks-ingest-lambda-role`
- Scheduler role: `bks-eventbridge-scheduler-role`

The following permission is configured for both roles:

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": "sqs:SendMessage",
            "Resource": "arn:aws:sqs:us-east-2:607601850743:bks-ingest-dlq"
        }
    ]
}
```

### Connecting the Lambda

```bash
# Connecting Lambda to the DLQ
aws lambda update-function-configuration \
  --function-name bks-ingest-lambda \
  --dead-letter-config TargetArn=arn:aws:sqs:us-east-2:607601850743:bks-ingest-dlq \
  --region us-east-2
```

### Connecting the Scheduler

Configuration through the AWS Console:

1. Opening `bks-ingest-schedule` in EventBridge Scheduler.
2. Editing the schedule configuration.
3. Selecting `bks-ingest-dlq` as the dead-letter queue.
4. Saving the configuration.

The Scheduler remains disabled to reduce unnecessary
AWS usage and costs.

## 4. Inspecting Failed Events

The DLQ captures asynchronous events that Lambda fails
to process after its retries, or events that the
Scheduler fails to deliver.

```bash
# Reading failed messages
aws sqs receive-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/607601850743/bks-ingest-dlq \
  --max-number-of-messages 1 \
  --message-attribute-names All \
  --region us-east-2
```

### Lambda Message Details

- `MessageId`: Unique message identifier.
- `Body`: Original failed event.
- `ErrorCode`: Lambda invocation status code.
- `ErrorMessage`: Description of the error.
- `RequestID`: Identifier for tracking the request in CloudWatch.
- `ReceiptHandle`: Identifier used for message deletion.

Scheduler failures may contain different error attributes.

Receiving a message does not delete it. The message
becomes visible again after the visibility timeout.

## 5. Retrying Failed Events

The recovery process includes:

1. Reviewing the error message.
2. Checking CloudWatch logs.
3. Resolving the cause of the failure.
4. Checking for partial or duplicate processing.
5. Saving the valid Lambda event payload in `event.json`.

```bash
# Retrying a failed event
aws lambda invoke \
  --function-name bks-ingest-lambda \
  --invocation-type Event \
  --cli-binary-format raw-in-base64-out \
  --payload file://event.json \
  --region us-east-2 \
  retry-response.json
```

Status code `202` confirms that Lambda accepted the event,
but does not confirm successful execution.

Successful execution should be verified through
CloudWatch and pipeline logs before the original
message is removed from the DLQ.

Invalid or unnecessary events can be discarded.

## 6. Discarding Failed Events

Failed events that are no longer required can be
removed from the DLQ.

```bash
# Receiving the failed message
aws sqs receive-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/607601850743/bks-ingest-dlq \
  --visibility-timeout 300 \
  --region us-east-2
```

```bash
# Deleting the failed message
aws sqs delete-message \
  --queue-url https://sqs.us-east-2.amazonaws.com/607601850743/bks-ingest-dlq \
  --receipt-handle "<RECEIPT_HANDLE>" \
  --region us-east-2
```

`<RECEIPT_HANDLE>` represents the latest receipt handle
returned by the receive-message command.

The message body should be verified before deletion
to prevent accidental removal. The latest receipt
handle is required for successful deletion.

```bash
# Checking remaining messages
aws sqs get-queue-attributes \
  --queue-url https://sqs.us-east-2.amazonaws.com/607601850743/bks-ingest-dlq \
  --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible \
  --region us-east-2
```

The queue attributes provide an approximate count
of visible and temporarily hidden messages.


## 7. Testing and Verification

### Testing Lambda Execution Failure

An invalid event was submitted asynchronously to
the Ingest Lambda to verify failed event capture.

```bash
# Sending an invalid test event
aws lambda invoke \
  --function-name bks-ingest-lambda \
  --invocation-type Event \
  --cli-binary-format raw-in-base64-out \
  --payload '["dlq-test"]' \
  --region us-east-2 \
  dlq-test-response.json
```

Lambda accepted the event with status code `202`.
The failed event was successfully captured in the DLQ.

#### Captured Message

- Body: `["dlq-test"]`
- ErrorCode: `200`
- ErrorMessage: `'list' object has no attribute 'get'`

The failure occurred before the database connection.

### Testing Scheduler Delivery Failure

A temporary one-time schedule was created using
the existing Scheduler IAM role and DLQ.

The schedule targeted an unauthorized, nonexistent
Lambda function to simulate a delivery failure.

#### Test Configuration

- Schedule: `bks-dlq-test-schedule`
- Target: `bks-dlq-test-invalid`
- DLQ: `bks-ingest-dlq`
- Maximum retry attempts: 0
- Automatic deletion: Enabled

#### Captured Message

- Source: `scheduler-dlq-test`
- Error code: `AccessDeniedException`
- Error cause: Unauthorized Lambda invocation.
- Retry attempts: 0
- Payload truncated: False

The failed event was successfully captured,
inspected, and deleted from the DLQ.

The temporary schedule was automatically deleted
after completion.

### Test Results

| Test | Result |
|---|---|
| SQS queue creation | Passed |
| IAM permissions | Passed |
| Lambda DLQ configuration | Passed |
| Scheduler DLQ configuration | Verified |
| Lambda execution failure capture | Passed |
| Scheduler delivery failure capture | Passed |
| Failed message inspection | Passed |
| Failed message deletion | Passed |
| Empty queue verification | Passed |
| Temporary schedule deletion | Passed |
| Original schedule verification | Passed |
| Manual event retry | Not tested |

### Final Resource Status

- Visible messages: 0
- Hidden messages: 0
- Ingest Lambda: Active
- Original Scheduler: Disabled
- Temporary Scheduler: Deleted

### Testing Limitations

Manual event retry was not tested to avoid
unnecessary pipeline execution and database updates.

Scheduler delivery failure was tested using a
temporary schedule to preserve the original
pipeline configuration.

## 8. Conclusion

The DLQ was successfully created and connected to
the Ingest Lambda and EventBridge Scheduler.

Both Lambda execution failures and Scheduler
delivery failures were successfully captured,
inspected, and discarded.

The manual event recovery process is documented
for future use.

The original Scheduler remains disabled to reduce
AWS usage and costs.
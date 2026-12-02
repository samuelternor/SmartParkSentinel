# M8 — Prompt-and-Diff Log

## Project

SmartPark Sentinel

## Assignment Title

IAP M8 — Observability and Runbook

## AI Tool Used

GitHub Copilot in VS Code.

## Prompts Given to AI

### Structured logging prompt

> I am working on IAP M8 — Observability and Runbook for my SmartPark Sentinel project.
>
> Modify sparking.py to implement structured JSON logging using Python's built-in logging, json, uuid, and datetime modules.
>
> Requirements:
>
> 1. Every log record must contain consistent fields: timestamp, level, operation_id, event, hours_parked, status, and error.
> 2. Generate a unique UUID for each vehicle processed inside process_vehicles().
> 3. Use the same operation_id throughout each vehicle's processing.
> 4. Record the following events:
>
> - vehicle_check_started
> - vehicle_check_completed
> - vehicle_saved
> - vehicle_processing_failed
>
> 5. Use appropriate INFO, WARNING, and ERROR levels.
> 6. Save machine-readable JSON log records to smartpark.log, with one JSON object per line.
> 7. Do not include actual license plate numbers in the logs.
> 8. Log database failures and preserve existing exception behavior.
> 9. Preserve existing vehicle-checking rules, database functionality, function signatures, and console output.
> 10. Do not modify existing tests.
>
> Keep the implementation simple. Show me the code changes and explain them.

### Runbook prompt

> Create a RUNBOOK.md file in the root directory of my SmartPark Sentinel repository for IAP M8.
>
> The failure scenario is that the application stops processing vehicles, or newly processed vehicles do not appear in the database.
>
> Include the following sections:
>
> - Purpose
> - Observable symptoms
> - Possible causes
> - Diagnostic steps
> - Recovery procedures
> - Verification steps
> - Escalation instructions
>
> Use the actual implementation in sparking.py and database.py to ensure the instructions are accurate.
>
> Explain how to inspect smartpark.log using PowerShell, identify ERROR records, and trace a failed operation using its operation_id.
>
> Explain how to identify a vehicle_check_completed event that is not followed by a vehicle_saved event.
>
> Include safe database troubleshooting instructions. Do not recommend deleting the database or existing vehicle records. Warn operators about duplicate records before rerunning vehicle processing.
>
> Include commands that another operator can follow without assistance from the developer.
>
> Use simple, professional vocabulary. Do not modify any Python files or existing tests.

### Prompt-and-diff log prompt

> Create M8_PROMPT_DIFF_LOG.md in the root directory of SmartPark Sentinel.
>
> Include the following:
>
> - Assignment title: IAP M8 — Observability and Runbook.
> - Actual prompts used during this session.
> - Summary of the structured logging implementation.
> - Actual code differences from git diff sparking.py.
> - Explanation of the seven structured logging fields.
> - Explanation of how operation_id connects related events.
> - Actual sample logs from M8_STRUCTURED_LOGS.jsonl.
> - Summary of RUNBOOK.md.
> - Actual test results.
> - Implementation limitations and review.
>
> Follow the formatting of M7_PROMPT_DIFF_LOG.md.
>
> Use simple vocabulary. Do not fabricate evidence or modify existing Python files or tests.

## Structured Logging Summary

`sparking.py` now uses Python's `logging`, `json`, `uuid`, and `datetime` modules. A `JsonFormatter` produces one JSON object per log line, and a file handler writes records to `smartpark.log`. Each vehicle gets a UUID in `process_vehicles()`. The processing loop records check-start, check-completion, and save events. Exceptions during checking or saving produce a failure event and are re-raised.

## Actual Code Differences

The following is the change shown by `git diff -- sparking.py` for the M8 logging implementation:

```diff
@@ -1,5 +1,46 @@
 from database import create_database, add_vehicle, get_vehicles
-from datetime import datetime, timedelta
+from datetime import datetime, timezone
+import json
+import logging
+import uuid
+
+
+class JsonFormatter(logging.Formatter):
+    def format(self, record):
+        return json.dumps({
+            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
+            "level": record.levelname,
+            "operation_id": getattr(record, "operation_id", None),
+            "event": getattr(record, "event", None),
+            "hours_parked": getattr(record, "hours_parked", None),
+            "status": getattr(record, "status", None),
+            "error": getattr(record, "error", None),
+        })
+
+
+logger = logging.getLogger("smartpark")
+logger.setLevel(logging.INFO)
+logger.propagate = False
+
+if not any(getattr(handler, "_smartpark_json_handler", False) for handler in logger.handlers):
+    file_handler = logging.FileHandler("smartpark.log", encoding="utf-8", delay=True)
+    file_handler.setFormatter(JsonFormatter())
+    file_handler._smartpark_json_handler = True
+    logger.addHandler(file_handler)
+
+
+def _log_event(level, operation_id, event, hours_parked, status=None, error=None):
+    logger.log(
+        level,
+        event,
+        extra={
+            "operation_id": operation_id,
+            "event": event,
+            "hours_parked": hours_parked,
+            "status": status,
+            "error": error,
+        },
+    )

 def check_vehicle(plate, hours_parked, stolen_plates):
@@ -19,8 +60,31 @@ def process_vehicles(vehicles, stolen_plates):
     for plate, hours in vehicles:
-        status = check_vehicle(plate, hours, stolen_plates)
-        add_vehicle(plate, hours, status)
+        operation_id = str(uuid.uuid4())
+        status = None
+        phase = "vehicle check"
+        _log_event(logging.INFO, operation_id, "vehicle_check_started", hours)
+        try:
+            status = check_vehicle(plate, hours, stolen_plates)
+            level = logging.INFO if status == "Vehicle status: Normal" else logging.WARNING
+            _log_event(
+                level, operation_id, "vehicle_check_completed", hours, status=status
+            )
+            phase = "database save"
+            add_vehicle(plate, hours, status)
+            _log_event(
+                logging.INFO, operation_id, "vehicle_saved", hours, status=status
+            )
+        except Exception as exc:
+            _log_event(
+                logging.ERROR,
+                operation_id,
+                "vehicle_processing_failed",
+                hours,
+                status=status,
+                error=f"{phase} failed: {type(exc).__name__}",
+            )
+            raise
         print(f"Plate: {plate or 'UNKNOWN'} | {status}")
```

## Structured Logging Fields

Each record contains these seven fields:

| Field | Meaning |
|---|---|
| `timestamp` | Time the log record was created, formatted as a UTC ISO timestamp. |
| `level` | Python logging level, such as `INFO`, `WARNING`, or `ERROR`. |
| `operation_id` | UUID generated for the vehicle's processing attempt. |
| `event` | Processing event name, such as `vehicle_saved`. |
| `hours_parked` | Hours value passed into vehicle processing. |
| `status` | Vehicle-check result when available; otherwise JSON `null`. |
| `error` | Failure phase and exception type when processing fails; otherwise JSON `null`. |

No license plate is included in the JSON record fields.

## Operation ID

`process_vehicles()` creates one UUID for each vehicle iteration. It passes the same ID to every event for that vehicle. Operators can filter records by `operation_id` to follow the check from start through completion and save, or to identify where a failure occurred. The ID is not stored in the SQLite table.

## Actual Sample Logs

The following are the records in `M8_STRUCTURED_LOGS.jsonl`. They show the sample application run; no failure record is present in this sample file.

```jsonl
{"timestamp": "2026-12-02T12:10:22.865694+00:00", "level": "INFO", "operation_id": "b21b446e-f604-42f8-ba60-778e695bae6a", "event": "vehicle_check_started", "hours_parked": 2, "status": null, "error": null}
{"timestamp": "2026-12-02T12:10:22.867084+00:00", "level": "WARNING", "operation_id": "b21b446e-f604-42f8-ba60-778e695bae6a", "event": "vehicle_check_completed", "hours_parked": 2, "status": "ALERT: Possible stolen vehicle", "error": null}
{"timestamp": "2026-12-02T12:10:22.880884+00:00", "level": "INFO", "operation_id": "b21b446e-f604-42f8-ba60-778e695bae6a", "event": "vehicle_saved", "hours_parked": 2, "status": "ALERT: Possible stolen vehicle", "error": null}
{"timestamp": "2026-12-02T12:10:22.882220+00:00", "level": "INFO", "operation_id": "5714314e-c460-4293-ab54-acffae3edd49", "event": "vehicle_check_started", "hours_parked": 3, "status": null, "error": null}
{"timestamp": "2026-12-02T12:10:22.882379+00:00", "level": "WARNING", "operation_id": "5714314e-c460-4293-ab54-acffae3edd49", "event": "vehicle_check_completed", "hours_parked": 3, "status": "ALERT: Missing license plate", "error": null}
{"timestamp": "2026-12-02T12:10:22.891031+00:00", "level": "INFO", "operation_id": "5714314e-c460-4293-ab54-acffae3edd49", "event": "vehicle_saved", "hours_parked": 3, "status": "ALERT: Missing license plate", "error": null}
{"timestamp": "2026-12-02T12:10:22.891825+00:00", "level": "INFO", "operation_id": "4eddd409-a431-4e20-9585-3186eb8e08a8", "event": "vehicle_check_started", "hours_parked": 750, "status": null, "error": null}
{"timestamp": "2026-12-02T12:10:22.892070+00:00", "level": "WARNING", "operation_id": "4eddd409-a431-4e20-9585-3186eb8e08a8", "event": "vehicle_check_completed", "hours_parked": 750, "status": "ALERT: Vehicle parked for 30+ days", "error": null}
{"timestamp": "2026-12-02T12:10:22.903810+00:00", "level": "INFO", "operation_id": "4eddd409-a431-4e20-9585-3186eb8e08a8", "event": "vehicle_saved", "hours_parked": 750, "status": "ALERT: Vehicle parked for 30+ days", "error": null}
{"timestamp": "2026-12-02T12:10:22.904372+00:00", "level": "INFO", "operation_id": "e1b7640b-7a46-4d3e-bd79-0a28d25dd20b", "event": "vehicle_check_started", "hours_parked": 5, "status": null, "error": null}
{"timestamp": "2026-12-02T12:10:22.904503+00:00", "level": "INFO", "operation_id": "e1b7640b-7a46-4d3e-bd79-0a28d25dd20b", "event": "vehicle_check_completed", "hours_parked": 5, "status": "Vehicle status: Normal", "error": null}
{"timestamp": "2026-12-02T12:10:22.914953+00:00", "level": "INFO", "operation_id": "e1b7640b-7a46-4d3e-bd79-0a28d25dd20b", "event": "vehicle_saved", "hours_parked": 5, "status": "Vehicle status: Normal", "error": null}
```

## Runbook Summary

`RUNBOOK.md` explains how to diagnose stopped processing or missing vehicle rows. It includes PowerShell commands to parse `smartpark.log`, find ERROR records, trace events by operation ID, and identify completed checks without a save event. It also provides read-only SQLite checks, safe backup and initialization guidance, duplicate warnings before rerunning the sample application, verification steps, and escalation guidance.

## Testing

- `python -m pytest -q test_sparking.py test_database.py test_acceptance.py` — **7 passed**.
- An isolated logging check passed. It parsed the JSON lines, checked all seven fields and the expected event sequence, checked shared operation IDs, confirmed a plate string was absent from the log, and confirmed a simulated `sqlite3.OperationalError` was logged and re-raised.
- The test files were not changed.

## Implementation Limitations and Review

- The log and database paths are relative to the process's current working directory. Running the program from another directory can create or use different files.
- The sample JSONL contains successful processing events and warning-level vehicle statuses, but no failure event. The separate isolated check exercised a simulated database failure; it was not a failure captured in the sample JSONL.
- The failure record contains the processing phase and exception type, not the exception message or traceback. The exception is re-raised, so operators must also inspect terminal output for details.
- `operation_id` is present in logs but not in database rows. The current schema also has no insertion timestamp, so a saved row cannot be conclusively linked to a particular log operation.
- The `vehicles` table has no deduplication rule. Re-running the built-in sample processing can insert duplicate rows.
- Existing vehicle-checking rules, database functions, function signatures, and console output were preserved in the `sparking.py` change. Existing tests passed. No failure logs were included among the supplied sample records.

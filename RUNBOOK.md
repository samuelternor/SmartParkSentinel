# SmartPark Sentinel Runbook

## Purpose

This runbook helps operators investigate when SmartPark Sentinel stops processing vehicles or when expected vehicles do not appear in the SQLite database. It covers the current implementation in `sparking.py` and `database.py`.

Run commands from the repository root unless instructed otherwise. The application opens `smartpark.log` and `smartpark.db` relative to its **current working directory**. If it was started from another directory, check those files in that directory instead.

## Observable symptoms

- The application exits, stops before processing the full batch, or reports an error in the terminal.
- A vehicle has a `vehicle_check_started` log record but no later `vehicle_check_completed` record.
- A vehicle has a `vehicle_check_completed` record but no `vehicle_saved` record for the same operation.
- The expected row is not visible in the `vehicles` table in `smartpark.db`.
- The terminal shows an SQLite or other Python exception.

The JSON log does not contain license plate numbers. The `vehicles` database table does contain plate numbers.

## Possible causes

- The process is using a different working directory than expected, so it is reading or writing a different `smartpark.log` or `smartpark.db`.
- Vehicle checking or the database insert raised an exception. The application logs a `vehicle_processing_failed` event and re-raises the exception; inspect the terminal output for its traceback and details.
- The database file or its containing directory is unavailable or not writable, or SQLite cannot complete an operation (for example, because of a database lock).
- The expected table is absent in the database being inspected. The `vehicles` table is created by `create_database()`, which the script calls when run as the main program.
- The application completed successfully, but the operator is inspecting a different database file or looking for a row that was not part of the processed input.

## Diagnostic steps

1. **Confirm the working directory and files.** In PowerShell, change to the repository root and check the files:

   ```powershell
   Set-Location "C:\path\to\SmartParkSentinel"
   Get-Location
   Get-Item .\sparking.py, .\database.py
   Get-Item .\smartpark.log, .\smartpark.db -ErrorAction SilentlyContinue
   ```

   Replace the example path with the actual repository location. If the application was launched from a different directory, repeat these checks there. The code uses relative file names, so the repository copy may not be the active one.

2. **Load and inspect the JSON log.** Each non-empty line should be one JSON object. The following PowerShell command parses the log:

   ```powershell
   $records = Get-Content .\smartpark.log | ForEach-Object {
       $_ | ConvertFrom-Json -ErrorAction Stop
   }
   ```

   If the file is missing, verify the working directory and whether processing has been run. If parsing fails, retain the log and note the line that could not be parsed; do not edit the original log during an investigation.

3. **Find ERROR records.**

   ```powershell
   $records |
       Where-Object { $_.level -eq "ERROR" } |
       Select-Object timestamp, operation_id, event, hours_parked, status, error |
       Format-Table -AutoSize
   ```

   In this implementation, ERROR records are emitted for `vehicle_processing_failed`. The `error` field identifies the processing phase (`vehicle check` or `database save`) and exception type, not the exception message. Use the terminal traceback for further exception details.

4. **Trace one failed operation.** Copy an `operation_id` from an ERROR record and substitute it below:

   ```powershell
   $operationId = "paste-operation-id-here"
   $records |
       Where-Object { $_.operation_id -eq $operationId } |
       Sort-Object timestamp |
       Select-Object timestamp, level, event, hours_parked, status, error |
       Format-Table -AutoSize
   ```

   Events for a vehicle share one operation ID. A failure during checking normally has `vehicle_check_started` followed by `vehicle_processing_failed`. A failure during the database save normally has `vehicle_check_started`, `vehicle_check_completed`, then `vehicle_processing_failed`.

5. **Find checks that completed without a save event.** This compares events using their operation IDs:

   ```powershell
   $savedOperationIds = @{}
   $records |
       Where-Object { $_.event -eq "vehicle_saved" } |
       ForEach-Object { $savedOperationIds[$_.operation_id] = $true }

   $records |
       Where-Object { $_.event -eq "vehicle_check_completed" } |
       Where-Object { -not $savedOperationIds.ContainsKey($_.operation_id) } |
       Select-Object timestamp, operation_id, hours_parked, status |
       Format-Table -AutoSize
   ```

   These results are checks without a matching save event in the log. Look up each operation ID using step 4, including any `vehicle_processing_failed` record. Logs may contain multiple runs, and an absent save event alone does not establish why a database row is missing.

6. **Check the database safely and read-only.** From the directory containing the database file, use Python's built-in SQLite support to check the table, row count, and integrity without changing the database:

   ```powershell
   python -c "import sqlite3; c=sqlite3.connect('file:smartpark.db?mode=ro', uri=True); print('integrity:', c.execute('PRAGMA quick_check').fetchone()[0]); print('vehicle rows:', c.execute('SELECT COUNT(*) FROM vehicles').fetchone()[0]); print('latest rows:', c.execute('SELECT id, hours_parked, status FROM vehicles ORDER BY id DESC LIMIT 10').fetchall()); c.close()"
   ```

   This intentionally omits plate values. If the database file or `vehicles` table is missing, Python/SQLite will report an error. Confirm the file location before taking action. The table stores an ID, plate, hours parked, and status; it does not store a timestamp or operation ID, so a database row cannot be directly matched to a log operation.

## Recovery procedures

1. **Preserve existing data.** Do not delete `smartpark.db`, drop the `vehicles` table, or delete existing vehicle records. Before any repair, ensure no processing is in progress and make a separate backup copy without overwriting an earlier backup:

   ```powershell
   Copy-Item .\smartpark.db .\smartpark.db.backup-YYYYMMDD-HHMMSS
   ```

   Replace `YYYYMMDD-HHMMSS` with the current date and time. If the database is in another working directory, make the copy there.

2. **Correct the working directory.** If the application used the wrong directory, use the directory containing the intended `smartpark.db` and `smartpark.log` before running further commands. Do not copy a database over another database as a shortcut.

3. **Check access and available storage.** Confirm the operator account can read and write the containing directory and database, and that the drive has free space. If another process may be holding the database, wait for that process to finish and retry only after confirming whether it already inserted the vehicles.

4. **Initialize a missing table only after confirming the database path.** From the directory where the intended database should be, this command calls the implementation's non-destructive `CREATE TABLE IF NOT EXISTS` function:

   ```powershell
   python -c "import database; database.create_database(); print('Database initialization completed.')"
   ```

   This can create the database file and table if needed; it does not migrate an existing table with a different schema. If initialization reports an error or the schema is unexpected, preserve the files and escalate rather than replacing the database.

5. **Do not rerun processing until checking for duplicates.** `database.add_vehicle()` performs an `INSERT` for each processed vehicle and does not check for existing rows or deduplicate them. Running `python .\sparking.py` processes the same four sample vehicles each time and can add duplicate records. First compare the database contents and logs, then obtain approval to reprocess if the outcome is uncertain. Record that rerunning may insert duplicate rows.

6. **Retry only after the cause is understood and the retry is approved.** Run the application from the confirmed directory:

   ```powershell
   python .\sparking.py
   ```

   This command runs the built-in sample batch; it is not a command to replay an arbitrary batch. It can insert another copy of those sample vehicles. Capture its terminal output and inspect the new log records afterward.

## Verification steps

After an approved recovery:

1. Check the terminal output for the expected application headings, vehicle statuses, and any traceback.
2. Parse `smartpark.log` again using the commands in **Diagnostic steps**.
3. Confirm each successfully processed vehicle has a `vehicle_check_started`, `vehicle_check_completed`, and `vehicle_saved` event with the same operation ID. Confirm there is no corresponding `vehicle_processing_failed` event.
4. Run the read-only database check again. Confirm the integrity result is `ok` and that the row count changed as expected. Check IDs, hours, and status without exposing plate values in shared output.
5. Remember that database rows do not contain operation IDs or creation timestamps. A matching log event and row count are useful evidence, but do not prove which specific row was inserted by that operation.

## Escalation instructions

Escalate to the project maintainer or designated database operator if:

- The SQLite integrity check does not return `ok`.
- The table schema is unexpected, or a confirmed database insert failure persists after correcting the path, permissions, storage, and lock conditions.
- The JSON log contains malformed records or events that cannot be explained by their operation IDs.
- It is unclear whether retrying will duplicate records, or recovery would require changing existing database contents.

Include the time and working directory, the relevant `operation_id`, its related log records, the exact terminal exception/traceback, the read-only integrity result and row count, and the steps already attempted. Do not include license plates in incident notes unless the approved data-handling process requires them. Preserve the original log and database; do not send either file to an unapproved recipient.

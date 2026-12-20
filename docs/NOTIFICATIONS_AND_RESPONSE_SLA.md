# SmartDMS in-app notifications and response monitoring

## Time policy

- Application reminder dates use `Asia/Kolkata` (IST).
- Task due timestamps are stored as timezone-aware instants. The Work Tasks UI sends the selected deadline with an explicit `+05:30` offset and displays it in IST.
- DAK due dates remain date-only values and are interpreted as IST calendar dates.
- Response time is measured as elapsed hours between a `QUESTION` note and the first subsequent `RESPONSE` from the other side. Weekends and holidays are not excluded.
- The response target is configurable with `SMARTDMS_RESPONSE_SLA_HOURS`; default is 24 elapsed hours. This is a configurable operational default, not a statutory service-level commitment.

## Notification events

The API creates in-app notifications for task assignment, task submission, review decisions, public task messages, and responses/questions. The scheduled worker creates:
- Task reminder within 24 hours of the deadline.
- Task due-today reminder after 09:00 IST.
- One overdue reminder per IST calendar day while the task remains non-final.
- DAK due-tomorrow and due-today reminders for direct receipt owners, linked task assignees, and active users assigned to the receipt's post.

Notifications are recipient-scoped and deduplicated with a unique key. Delivery is in-app only; this implementation does not send email or SMS. A DAK-only record without a linked task is not marked overdue automatically because the current receipt lifecycle does not provide a verified completion-state mapping for that policy.

## Database deployment

Review the migration chain and take a verified backup before applying schema changes. In the backend environment, validate first:

```powershell
cd backend
alembic history
alembic upgrade --sql head
```

After reviewing the generated SQL and confirming the target is the intended non-production database:

```powershell
alembic upgrade head
```

Do not run this against a live database without the normal change approval and backup process. The application and worker require the notifications migration to be applied before notification routes or scheduled reminders are used.

## Schedule the worker on Windows

The worker is intentionally separate from FastAPI. Do not start a scheduler inside each API process.

Run once manually from the backend folder after the migration has been applied:

```powershell
python -m app.notification_worker --once
```

Register the task with the included PowerShell helper (run from an elevated or appropriately permitted PowerShell session):

```powershell
cd backend
.\scripts\Register-SmartDMSNotificationTask.ps1 -BackendPath "C:\SmartDMS\backend"
```

The helper uses the backend `.venv\Scripts\python.exe` by default and creates a 15-minute repeating task. It runs under the current Windows account while that account is signed in. For unattended operation, register it under a dedicated service account that has the same database environment and read/write permissions as the API; configure the task's logon mode according to your organization's policy.

Equivalent manual Task Scheduler settings:
- Trigger: repeat every 15 minutes.
- Program: the Python executable from the SmartDMS backend virtual environment.
- Arguments: `-m app.notification_worker --once`
- Start in: the SmartDMS `backend` directory.

The worker is safe to rerun: its unique `dedupe_key` prevents duplicate notifications after restarts or overlapping scheduler invocations. It writes rotating diagnostics to `backend/logs/notification-worker.log` (5 MB per file, three backups) and also writes to standard output/error. Monitor Task Scheduler's last-run result and this log. Do not run the worker with an unrelated developer account that has different environment variables or database access.

## API

- `GET /api/notifications?limit=50&unread_only=false`
- `GET /api/notifications/unread-count`
- `PATCH /api/notifications/{notification_id}/read`
- `POST /api/notifications/read-all`
- `GET /api/tasks/response-metrics` (admin only)

The response metrics endpoint reports unanswered questions, awaiting-admin/user response counts, on-time/late responses, and average response hours. It uses the configured elapsed-hour target and excludes no weekends or holidays.

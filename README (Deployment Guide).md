Daily Tasking Tool — Deployment Guide

Server Requirements
- OS: Ubuntu 22.04 or 24.04
- CPU: 2 cores minimum
- RAM: 4 GB minimum
- Storage: 50 GB minimum
- Open ports: 80 (frontend) and 8000 (backend)

Prerequisites
Install Docker and Docker Compose on the server:

sudo apt update
sudo apt install -y docker.io docker-compose-plugin
sudo systemctl enable docker

Deployment Steps

1. Clone the repository:

git clone https://github.com/hassanzia04/Daily-Tasking-Tool-Kit.git
cd Daily-Tasking-Tool-Kit

2. Create the environment file:

cp .env.example .env
nano .env

Fill in the following values in .env:
- SECRET_KEY — any long random string
- DB_PASSWORD — a strong database password
- DATABASE_URL — update the password in the URL to match DB_PASSWORD (e.g. postgres://postgres:yourpassword@db:5432/trucking_ops)
- ALLOWED_HOSTS — the server's public IP address
- CORS_ALLOWED_ORIGINS — the server's public IP with http prefix (e.g. http://your-server-ip)
- ANTHROPIC_API_KEY — obtain from console.anthropic.com


3. Create a file at frontend/.env with the following:

- REACT_APP_API_URL — the server's public IP with /api suffix (e.g. http://your-server-ip/api)


4. Also fill in the following optional values in .env to enable the automated daily report email:

EMAIL_HOST_USER — the sending email account
EMAIL_HOST_PASSWORD — the email account password
REPORT_EMAIL_RECIPIENTS — comma-separated list of recipient emails
APP_URL — the server's IP or hostname (used in the email link)

To schedule the daily report, add a cron job on the server:
0 7 * * * docker compose -f /path/to/docker-compose.yml exec -T backend python manage.py send_daily_report

Recommended send time: 6:30 PM Oman Time (14:30 UTC). Update the cron schedule and the send time in the Admin panel to match.


5. Update docker-compose.yml:
On line 25, replace YOUR_SERVER_IP with the server's actual IP address or hostname.


6. Start the app:

docker compose up -d

The app will be available at http://<server-ip>

Stopping the app:

docker compose down


## Document records (drivers & vehicles)

Uploaded documents are read by an AI reader running in the `worker` container,
using the same `ANTHROPIC_API_KEY` as the reports. Optional settings in `.env.prod`:
- DOCUMENT_AI_MODEL — default `claude-sonnet-5-5`
- DOCUMENT_UPLOAD_MAX_MB — default 40

### Document storage — OCI Object Storage (same setup as the FFD Tracker)

Driver/vehicle documents (civil IDs, licences, medical reports, certificates)
are stored in a **private** OCI bucket. The app authenticates with **Instance
Principals** — no access keys in `.env`. Files are never public: users download
them only through the app, which checks their login, role and department.

1. **Create the bucket** — Storage → Object Storage → Buckets → Create Bucket
   - Name: `transport-documents` (or set `OCI_BUCKET_NAME`)
   - Tier: Standard · Visibility: **Private**
   - Namespace: Profile → Tenancy → Object Storage Namespace
2. **Dynamic Group** — Identity & Security → Domains → Default Domain → Dynamic Groups
   - Rule: `ANY {instance.id = '<OCID of the instance running this app>'}`
   - If this app runs on the same instance as the FFD Tracker, its existing
     dynamic group and policy already cover it.
3. **Policy** at **root tenancy** level:
   `Allow dynamic-group <group name> to manage objects in tenancy`
   (allow 1–2 minutes to take effect)
4. **`.env`** for the backend **and** worker containers:

       OCI_NAMESPACE=<object storage namespace>
       OCI_BUCKET_NAME=transport-documents
       OCI_REGION=me-dubai-1
       # OCI_OBJECT_PREFIX=transport/   # only if sharing a bucket with another app

   Do not add access keys — Instance Principals are used.
5. **Verify** after rebuilding (the `oci` SDK makes the first build slower):

       docker compose exec backend python manage.py document_storage --check

   Expect "Instance Principals OK" and "write, read and delete OK".
6. **Existing files** — if documents were uploaded before OCI was configured,
   copy them across once (safe to re-run; skips files already in the bucket):

       docker compose exec backend python manage.py document_storage --copy-local

With `OCI_NAMESPACE` empty the app keeps files on local disk under
`PRIVATE_MEDIA_ROOT` — fine for development, but then that folder/volume must
be backed up, as it holds civil IDs, licences and medical reports.

After pulling this version:

    docker compose up -d --build
    docker compose exec backend python manage.py migrate

Daily document expiry digest — one email per department, sent to the "Expiry
alert recipients" set under Masters → Departments (departments without
recipients are skipped). Add a second cron job:

    0 6 * * * docker compose -f /path/to/docker-compose.yml exec -T backend python manage.py send_expiry_digest

(06:00 UTC = 10:00 Oman time. Add `--always` to also send "all in date" emails.)

Trip document check (Documents → Compliance, "Trip check", HOD only):
- Warn (default after upgrade) — trips save, with a ⚠ listing expired/missing documents.
- Block — trips with expired/missing documents (types marked "blocks trips") are
  refused. Operations ask HOD for a one-trip override (Operations → Overrides);
  HOD can also override while logging. Switch to Block once documents are entered.
- Off — no document check.

If the AI reader is unavailable, uploads still reach the review screen and the
team can file documents by hand ("Add document" / Records → "Add manually").


## Preventive maintenance plan

Switch the plan on per department (Masters → Departments → "Preventive
maintenance plan"). Service rules are set per truck make under Maintenance Plan →
Service Rules & Settings (default: 1st free service at 5,000 km, then every
20,000 km, hub greasing every 100,000 km). The existing tracking sheet can be
imported there (Import Sheet — preview first, nothing is overwritten).

Truck km comes from the IVMS: the `worker` container refreshes it once a day
(hour set in the plan settings) — no cron needed. Add to `.env.prod`:
- MIX_USERNAME, MIX_PASSWORD — the MiX Telematics API user
- MIX_ORGANISATION_ID — e.g. 302
- MIX_API_URL — default `https://api-fmweb.om.mixtelematics.com/WebServices`
- MIX_TIME_ZONE — zone MiX reports trip times in, default `UTC`

For trucks on CueTrans IVMS (Bahwan CyberTek) instead of MiX, also add:
- CUETRANS_API_KEY — the `api_key` from the CueTrans API document
- CUETRANS_USERNAME, CUETRANS_PASSWORD — the CueTrans login
- CUETRANS_API_URL — default `https://api.cuetrans.com/ivms.api`

A truck listed by both (moved from one system to the other) goes to the one
that reported most recently — it switches only when the other is more than a
day newer, so it never flips back and forth. For CueTrans trucks the CueTrans
odometer is taken as the current km and compared with the last service — no
manual reading is needed (one entered anyway overrides it). MiX trucks count
km driven since the last recorded km, as MiX odometers differ from dashboards.

Without these, trucks use service entries and manual km readings only. MiX
vehicles are matched to trucks by registration as letters + digits
(4451 MS = 4451-MS = 4451/MS = 4451MS).

Outsourced workshops: Admin → Users → role "Outsourced Maintenance" + their
workshop. They only see the maintenance plan for trucks assigned to that
workshop (select trucks on the plan → "Assign workshop").

After pulling this version:

    docker compose up -d --build
    docker compose exec backend python manage.py migrate

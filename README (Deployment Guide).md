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

# Cloud Deployment Guide for Bank Nifty Buy Alerts

This guide shows how to deploy the buy alert function to run 24/7 in the cloud, so you get emails at `pluone7@gmail.com` even when your PC is off.

## Option 1: GitHub Actions (Free, Easiest)

### Setup:
1. Push this repo to GitHub
2. Go to your repo → Settings → Secrets and variables → Actions → New repository secret

### Required Secrets:
| Secret Name | Value |
|-------------|-------|
| `EMAIL_SMTP_HOST` | `smtp.gmail.com` |
| `EMAIL_SMTP_PORT` | `587` |
| `EMAIL_USERNAME` | `pluone7@gmail.com` |
| `EMAIL_PASSWORD` | Your Gmail App Password (see below) |
| `EMAIL_FROM` | `pluone7@gmail.com` |
| `EMAIL_TO` | `pluone7@gmail.com` |

### Gmail App Password:
1. Go to https://myaccount.google.com/security
2. Enable 2-Step Verification
3. Go to App Passwords → Create new → "Mail" → "Other" → name it "Day Trader"
4. Use the 16-char password as `EMAIL_PASSWORD`

### Optional (for live Angel One data):
| Secret Name | Value |
|-------------|-------|
| `ANGEL_API_KEY` | Your Angel One API key |
| `ANGEL_CLIENT_ID` | Your Angel One Client ID |
| `ANGEL_PASSWORD` | Your Angel One password |
| `ANGEL_TOTP_SECRET` | Your TOTP secret |

### Schedule:
The workflow runs every 5 minutes during market hours (9:15-15:30 IST, Mon-Fri).
To customize: edit `.github/workflows/banknifty-buy-alerts.yml` cron expression.

---

## Option 2: AWS Lambda + EventBridge (Free Tier)

### 1. Create Lambda Function:
```bash
cd cloud
zip -r function.zip buy_alert_function.py requirements.txt
```

AWS Console → Lambda → Create function:
- Runtime: Python 3.11
- Architecture: x86_64
- Upload: `function.zip`
- Handler: `buy_alert_function.handler`
- Timeout: 30 seconds
- Memory: 256 MB

### 2. Environment Variables (Lambda → Configuration → Environment variables):
```
EMAIL_SMTP_HOST=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_USERNAME=pluone7@gmail.com
EMAIL_PASSWORD=your_app_password
EMAIL_FROM=pluone7@gmail.com
EMAIL_TO=pluone7@gmail.com
ALERT_SYMBOL=^NSEBANK
ALERT_DELTA=0.5
```

### 3. EventBridge Rule (for scheduling):
- Rule type: Schedule
- Schedule pattern: `cron(*/5 3-10 ? * MON-FRI *)` (every 5 min, 03:45-10:00 UTC = 9:15-15:30 IST)
- Target: Your Lambda function

---

## Option 3: Google Cloud Functions + Cloud Scheduler

### 1. Deploy Function:
```bash
gcloud functions deploy banknifty-buy-alert \
  --gen2 \
  --runtime=python311 \
  --region=us-central1 \
  --source=cloud \
  --entry-point=handler \
  --trigger-http \
  --allow-unauthenticated \
  --set-env-vars=EMAIL_SMTP_HOST=smtp.gmail.com,EMAIL_SMTP_PORT=587,EMAIL_USERNAME=pluone7@gmail.com,EMAIL_PASSWORD=your_app_password,EMAIL_FROM=pluone7@gmail.com,EMAIL_TO=pluone7@gmail.com,ALERT_SYMBOL=^NSEBANK
```

### 2. Create Cloud Scheduler Job:
```bash
gcloud scheduler jobs create http banknifty-buy-scheduler \
  --schedule="*/5 3-10 * * 1-5" \
  --uri="https://REGION-PROJECT.cloudfunctions.net/banknifty-buy-alert" \
  --http-method=POST \
  --time-zone="UTC"
```

---

## Option 4: VPS / Server with Cron (Full Control)

### 1. On your VPS (Ubuntu/Debian):
```bash
# Clone repo
git clone https://github.com/yourusername/day-trader-india.git
cd day-trader-india

# Install dependencies
pip3 install -r cloud/requirements.txt

# Create .env file
cat > .env << 'EOF'
EMAIL_SMTP_HOST=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_USERNAME=pluone7@gmail.com
EMAIL_PASSWORD=your_app_password
EMAIL_FROM=pluone7@gmail.com
EMAIL_TO=pluone7@gmail.com
ALERT_SYMBOL=^NSEBANK
ALERT_DELTA=0.5
EOF

# Test run
python3 cloud/buy_alert_function.py
```

### 2. Add Cron Job:
```bash
crontab -e
```

Add this line (runs every 5 min during market hours IST):
```bash
# Convert IST to server timezone (assuming server is UTC):
# 9:15 IST = 03:45 UTC, 15:30 IST = 10:00 UTC
*/5 3-10 * * 1-5 cd /path/to/day-trader-india && /usr/bin/python3 cloud/buy_alert_function.py >> /var/log/banknifty-alerts.log 2>&1
```

If your server is in IST timezone:
```bash
*/5 9-15 * * 1-5 cd /path/to/day-trader-india && /usr/bin/python3 cloud/buy_alert_function.py >> /var/log/banknifty-alerts.log 2>&1
```

---

## Option 5: Free External Cron Services

### cron-job.org (Free)
1. Sign up at https://cron-job.org
2. Create job:
   - URL: Your deployed cloud function endpoint (AWS/GCP/Azure)
   - Schedule: Every 5 minutes, Mon-Fri, 03:45-10:00 UTC
   - HTTP Method: POST

### UptimeRobot (Free)
1. Add monitor for your function endpoint
2. Set interval to 5 minutes
3. Note: Only checks availability, doesn't pass payload

---

## Testing Locally Before Deploy

```bash
cd day-trader-india

# Test with fixture data (works anytime)
ALERT_SYMBOL=^NSEBANK FORCE_RUN=true python cloud/buy_alert_function.py

# Test with live data (only works during market hours)
ALERT_SYMBOL=^NSEBANK python cloud/buy_alert_function.py

# Test Nifty 50
ALERT_SYMBOL=^NSEI FORCE_RUN=true python cloud/buy_alert_function.py

# Test Gold
ALERT_SYMBOL=GOLDM.NS FORCE_RUN=true python cloud/buy_alert_function.py
```

---

## Email Template Preview

The alert emails will look like:

**Subject:** 🟢 Bank Nifty BUY Alert - 2024-01-15 09:25:00 IST

**Body:**
```
Bank Nifty BUY SETUPS ALERT
2024-01-15 09:25:00 IST

Strike: 23-Nov-2026 55000CE
  Spot: ₹54686.95 | Premium: ₹703 | IV: 15%
  Target: ₹1054.5 | Stop: ₹351.5 | R:R 1:1.00
  Greeks: Δ0.488 Γ0.0002 θ-23.012 ν53.538
  Theta cost: ₹-345/lot | Margin: ₹10545/lot
  DTE: 22 | Lot: 15
```

---

## Troubleshooting

### Email not sending?
- Check Gmail App Password is correct (not your login password)
- Verify "Less secure app access" is not needed with App Passwords
- Check spam folder

### No alerts during market hours?
- Verify timezone: cron uses UTC, market hours are 03:45-10:00 UTC
- Check function logs for errors
- Test with `FORCE_RUN=true`

### Want to monitor multiple symbols?
Deploy multiple functions with different `ALERT_SYMBOL` env vars, or modify the function to accept multiple symbols.

---

## Quick Start (GitHub Actions - Recommended)

1. Fork this repo to your GitHub
2. Add the 6 email secrets in Settings → Secrets
3. Enable Actions in the repo
4. Done! You'll get emails at pluone7@gmail.com during market hours when Bank Nifty buy setups appear.
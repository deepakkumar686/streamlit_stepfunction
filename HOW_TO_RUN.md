# How to Run — Content Batch Processor

## Prerequisites

- **Python 3.10+** installed
- **saml2aws** installed ([install guide](https://github.com/Versent/saml2aws#install))
- **Git** to clone the repo
- Access to the **Trilogy AWS account** and **CoachBot production database**

---

## 1. Clone & Setup

```bash
git clone <repo-url>
cd Lambda_Batch
```

Create a virtual environment and install dependencies:

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate

pip install -r requirements_streamlit.txt
```

---

## 2. Configure Database Credentials

Copy the secrets template and fill in **your** credentials:

```bash
cp .streamlit/secrets.toml.template .streamlit/secrets.toml
```

Edit `.streamlit/secrets.toml`:

```toml
[db]
host = "<your-db-host>"
port = 3306
user = "<your-username>"
password = "<your-password>"
name = "alphacoachbot"
connect_timeout = 30

[aws]
region = "us-east-1"

[athena]
preview_base_url = "https://app.athena.learnwith.ai/quiz-preview?contentId="
```

> **Note:** This is the **single source of truth** — all scripts read from this file via `db_config.py`. AWS credentials are picked up from the `trilogy` profile set by saml2aws (step 3). You do **not** need to put AWS keys in this file.

---

## 3. Authenticate with AWS (saml2aws)

The app uses the **`trilogy`** AWS profile to talk to Step Functions. You must log in before running the app.

```bash
saml2aws login --idp-account trilogy
```

Enter your SSO credentials when prompted. On success you'll see your role ARN printed.

**Verify it worked:**

```bash
aws sts get-caller-identity --profile trilogy
```

You should see your Account ID (`515451715086`) and Role.

### Extend session (optional)

Default session is 1 hour. To extend (up to 12 hours):

```powershell
# Windows (PowerShell)
.\extend_aws_session.ps1 8       # 8-hour session
```

```bash
# Mac/Linux
saml2aws login --idp-account trilogy --session-duration 28800
```

> **If your session expires** while the app is running, just re-run `saml2aws login` in another terminal — no need to restart the app.

---

## 4. Run the App

```bash
streamlit run streamlit_batch_processor.py
```

Or on Windows, simply double-click:

```
run_streamlit.bat
```

The app opens at **http://localhost:8501** in your browser.

---

## 5. Quick Sidebar Config (in-app)

Once the app is running, the left sidebar has these defaults — usually no changes needed:

| Setting | Default |
|---|---|
| AWS Region | `us-east-1` |
| State Machine Name | `coach-bot-production-content-updater-state-machine` |
| AWS Account ID | `515451715086` |

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Access Denied` or credential errors | Re-run `saml2aws login --idp-account trilogy` |
| DB connection timeout | Confirm you're on VPN / have network access to the DB host |
| `ModuleNotFoundError` | Run `pip install -r requirements_streamlit.txt` inside your venv |
| Session expired mid-use | Re-run `saml2aws login` in a separate terminal; the app picks it up automatically |

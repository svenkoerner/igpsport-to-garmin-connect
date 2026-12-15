# iGPSport → Garmin Connect Family Sync

Automatically syncs rides/runs from multiple family **iGPSport** (`app.igpsport.com`) accounts to their corresponding **Garmin Connect** (`connect.garmin.com`) accounts.

Key features:
- **Training Load / VO2 Max support:** Rewrites the `.fit` `file_id` and primary `device_info` header to a Garmin Edge device (default: Edge 840, `product_id: 4061`) while keeping external sensors (HR, power) intact.
- **Multi-account family config:** Syncs all family members from one `accounts.yaml` (or `SYNC_ACCOUNTS_JSON` secret).
- **Duplicate protection:** Tracks synced `rideId`s per account in `state.json`.
- **Dual mode:** Run manually on your **Mac** or automatically on a schedule via **GitHub Actions**.

---

## 1. Mac Setup (Manual Runs)

```bash
cd /Users/sven.koerner/Desktop/iGPSport
/opt/homebrew/bin/python3.11 -m venv .venv  # Python 3.10+ required
source .venv/bin/activate
pip install -r requirements.txt
```

Create your family config:

```bash
cp accounts.example.yaml accounts.yaml
# Edit accounts.yaml with your family's iGPSport & Garmin credentials
```

### First-Time Garmin Login (handles 2FA/MFA)
Run `--auth-only` once so `garth` caches your Garmin OAuth tokens in `.tokens/<name>/` (and prints a base64 token you can also use for GitHub Actions):

```bash
python sync.py --auth-only
```

### Run Sync Manually

```bash
# Preview new rides without uploading
python sync.py --dry-run

# Sync all family accounts
python sync.py

# Sync only one account
python sync.py --account sven

# Sync and delete each uploaded ride from iGPSport afterwards
python sync.py --delete-after-sync

# Delete rides on iGPSport that were already synced earlier (use --limit to check further back)
python sync.py --delete-already-synced --limit 100
```

---

## 2. GitHub Actions Setup (Automatic Schedule)

1. Push this folder to a **private** GitHub repository (`.gitignore` already excludes `accounts.yaml`, `.tokens/`, `downloads/`, and `state.json`).
2. In your GitHub repo, go to **Settings → Secrets and variables → Actions** and add two repository secrets:
   - **`SYNC_ACCOUNTS_JSON`**: JSON array (or `{"accounts": [...]}`) matching `accounts.example.yaml`:
     ```json
     [
       {
         "name": "sven",
         "igpsport": { "username": "sven@example.com", "password": "...", "region": "en" },
         "garmin": { "email": "sven@example.com", "password": "...", "product_id": 4061 }
       }
     ]
     ```
   - **`GARMIN_TOKENS_JSON`**: JSON object mapping each account `name` to the base64 string printed by `python sync.py --auth-only`:
     ```json
     {
       "sven": "<base64-string-from-auth-only>"
     }
     ```
3. Enable Actions for the repository, then run the workflow once manually via **Actions → Sync iGPSport to Garmin Connect → Run workflow**.
4. The workflow is currently manual-only. To enable a weekly schedule, add this block to `.github/workflows/sync.yml` under `on:`:
   ```yaml
   schedule:
     - cron: "0 6 * * 1"
   ```
   This example runs once a week on Monday at 06:00 UTC.

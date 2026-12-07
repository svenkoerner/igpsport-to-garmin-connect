from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from dotenv import load_dotenv

from fit_rewriter import DEFAULT_GARMIN_PRODUCT_ID, rewrite_fit_for_garmin
from garmin_client import GarminClient
from igpsport_client import IGPSportClient
from state import SyncState

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_ACCOUNTS_PATH = ROOT_DIR / "accounts.yaml"
DEFAULT_STATE_PATH = ROOT_DIR / "state.json"
DEFAULT_TOKENS_DIR = ROOT_DIR / ".tokens"
DEFAULT_DOWNLOADS_DIR = ROOT_DIR / "downloads"


def load_accounts(accounts_path: Path) -> List[Dict[str, Any]]:
    """Load family account configs from `SYNC_ACCOUNTS_JSON` env var or `accounts.yaml`."""
    env_json = os.environ.get("SYNC_ACCOUNTS_JSON", "").strip()
    if env_json:
        parsed = json.loads(env_json)
        if isinstance(parsed, dict) and "accounts" in parsed:
            return list(parsed["accounts"])
        if isinstance(parsed, list):
            return parsed
        raise ValueError("SYNC_ACCOUNTS_JSON must be a JSON list or {'accounts': [...]}.")

    if not accounts_path.exists():
        raise FileNotFoundError(
            f"Accounts file not found at {accounts_path}. "
            "Copy accounts.example.yaml to accounts.yaml or set SYNC_ACCOUNTS_JSON."
        )

    data = yaml.safe_load(accounts_path.read_text(encoding="utf-8")) or {}
    accounts = data.get("accounts") or []
    if not accounts:
        raise ValueError(f"No accounts defined in {accounts_path}.")
    return accounts


def load_token_map() -> Dict[str, str]:
    """Load optional base64 Garmin token map from `GARMIN_TOKENS_JSON` env var."""
    raw = os.environ.get("GARMIN_TOKENS_JSON", "").strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("GARMIN_TOKENS_JSON must be a JSON object mapping account name -> base64 token.")
    return {str(k): str(v) for k, v in data.items()}


def sync_account(
    account: Dict[str, Any],
    state: SyncState,
    token_map: Dict[str, str],
    limit: int,
    rewrite_device: bool,
    delete_after_sync: bool,
    delete_already_synced: bool,
    dry_run: bool,
    auth_only: bool,
) -> int:
    name = str(account["name"])
    igp_cfg = account["igpsport"]
    garmin_cfg = account["garmin"]
    product_id = int(garmin_cfg.get("product_id", DEFAULT_GARMIN_PRODUCT_ID))

    print(f"\n=== Account: {name} ===")

    garmin = GarminClient(
        email=garmin_cfg["email"],
        password=garmin_cfg["password"],
        token_dir=DEFAULT_TOKENS_DIR / name,
        token_b64=token_map.get(name),
    )

    if auth_only:
        garmin.login()
        print(f"[{name}] Garmin login successful. Token cached at {DEFAULT_TOKENS_DIR / name}")
        print(f"[{name}] Base64 token for GARMIN_TOKENS_JSON:\n{garmin.export_token_b64()}")
        return 0

    igp = IGPSportClient(
        username=igp_cfg["username"],
        password=igp_cfg["password"],
        region=igp_cfg.get("region", "en"),
    )

    activities = igp.list_activities(page_no=1, page_size=limit)
    already_synced = [act for act in activities if state.is_synced(name, act.ride_id)]
    pending = [act for act in activities if not state.is_synced(name, act.ride_id)]

    if delete_already_synced and already_synced:
        print(f"[{name}] Cleaning up {len(already_synced)} already-synced activity/activities on iGPSport.")
        for act in reversed(already_synced):
            print(f"  -> {act.start_time} | {act.title} (rideId={act.ride_id})")
            if dry_run:
                print(f"     [dry-run] Would delete already-synced rideId={act.ride_id} from iGPSport.")
                continue
            igp.delete_activity(act.ride_id)
            print(f"     Deleted already-synced rideId={act.ride_id} from iGPSport.")

    if not pending:
        print(f"[{name}] Everything up to date (checked latest {len(activities)} activities).")
        return 0

    print(f"[{name}] Found {len(pending)} new activity/activities to sync.")

    # Process oldest-first so Garmin Connect timeline stays tidy.
    uploaded = 0
    if not dry_run:
        garmin.login()

    for act in reversed(pending):
        print(f"  -> {act.start_time} | {act.title} (rideId={act.ride_id})")
        if dry_run:
            if delete_after_sync:
                print(f"     [dry-run] Would delete rideId={act.ride_id} from iGPSport after sync.")
            continue

        raw_fit = DEFAULT_DOWNLOADS_DIR / name / f"{act.ride_id}_raw.fit"
        upload_fit = DEFAULT_DOWNLOADS_DIR / name / f"{act.ride_id}_garmin.fit"

        igp.download_fit(act.ride_id, raw_fit)
        if rewrite_device:
            rewrite_fit_for_garmin(raw_fit, upload_fit, product_id=product_id)
            target_fit = upload_fit
        else:
            target_fit = raw_fit

        garmin.upload_fit(target_fit)
        state.mark_synced(name, act.ride_id)
        state.save()
        uploaded += 1
        print(f"     Synced to Garmin Connect ({target_fit.name}).")

        if delete_after_sync:
            igp.delete_activity(act.ride_id)
            print(f"     Deleted rideId={act.ride_id} from iGPSport.")

    return uploaded


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync iGPSport activities to Garmin Connect for one or more family accounts."
    )
    parser.add_argument(
        "--accounts",
        type=Path,
        default=DEFAULT_ACCOUNTS_PATH,
        help="Path to accounts YAML file (default: accounts.yaml).",
    )
    parser.add_argument(
        "--state",
        type=Path,
        default=DEFAULT_STATE_PATH,
        help="Path to sync state JSON file (default: state.json).",
    )
    parser.add_argument(
        "--account",
        type=str,
        default=None,
        help="Only sync the named account (e.g. --account sven).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Number of recent iGPSport activities to inspect per account (default: 20).",
    )
    parser.add_argument(
        "--no-rewrite",
        action="store_true",
        help="Upload raw iGPSport FIT files without rewriting device ID to Garmin Edge.",
    )
    parser.add_argument(
        "--delete-after-sync",
        action="store_true",
        help="Delete each activity from iGPSport after it is successfully uploaded to Garmin Connect.",
    )
    parser.add_argument(
        "--delete-already-synced",
        action="store_true",
        help="Delete activities on iGPSport that are already recorded as synced in state.json.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List new activities without downloading or uploading them.",
    )
    parser.add_argument(
        "--auth-only",
        action="store_true",
        help="Authenticate with Garmin (handling MFA), cache tokens, and print base64 token for CI.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    load_dotenv()
    args = parse_args(argv)

    accounts = load_accounts(args.accounts)
    if args.account:
        accounts = [a for a in accounts if a.get("name") == args.account]
        if not accounts:
            print(f"No account named '{args.account}' found.", file=sys.stderr)
            return 1

    state = SyncState(args.state)
    token_map = load_token_map()

    total_uploaded = 0
    had_error = False

    for account in accounts:
        try:
            total_uploaded += sync_account(
                account=account,
                state=state,
                token_map=token_map,
                limit=args.limit,
                rewrite_device=not args.no_rewrite,
                delete_after_sync=args.delete_after_sync,
                delete_already_synced=args.delete_already_synced,
                dry_run=args.dry_run,
                auth_only=args.auth_only,
            )
        except Exception as exc:
            had_error = True
            print(f"[{account.get('name', '?')}] ERROR: {exc}", file=sys.stderr)

    print(f"\nDone. Total activities synced: {total_uploaded}")
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())

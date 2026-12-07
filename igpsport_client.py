from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

REGION_BASE_URLS = {
    "en": "https://prod.en.igpsport.com/service",
    "zh": "https://prod.zh.igpsport.com/service",
}


@dataclass
class IGPSportActivity:
    ride_id: str
    title: str
    start_time: str
    distance_m: float
    duration_s: float


class IGPSportError(RuntimeError):
    """Raised when an iGPSport API request fails."""


class IGPSportClient:
    """Minimal client for app.igpsport.com / app.zh.igpsport.com web gateway API."""

    def __init__(self, username: str, password: str, region: str = "en") -> None:
        if region not in REGION_BASE_URLS:
            raise ValueError(f"Unsupported iGPSport region '{region}'. Use 'en' or 'zh'.")
        self.username = username
        self.password = password
        self.base_url = REGION_BASE_URLS[region]
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json, text/plain, */*",
            }
        )
        self._access_token: Optional[str] = None

    def login(self) -> None:
        url = f"{self.base_url}/auth/account/login"
        payload = {
            "username": self.username,
            "password": self.password,
            "appId": "igpsport-web",
        }
        resp = self.session.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        body = resp.json()

        code = body.get("code")
        if code not in (0, 200, None):
            raise IGPSportError(f"iGPSport login failed (code={code}): {body.get('message')}")

        data = body.get("data") or {}
        token = data.get("access_token") or data.get("token")
        if not token:
            raise IGPSportError(f"iGPSport login did not return an access token: {body}")

        self._access_token = token
        self.session.headers["Authorization"] = f"Bearer {token}"

    def _ensure_logged_in(self) -> None:
        if not self._access_token:
            self.login()

    def list_activities(self, page_no: int = 1, page_size: int = 20) -> List[IGPSportActivity]:
        self._ensure_logged_in()
        url = f"{self.base_url}/web-gateway/web-analyze/activity/queryMyActivity"
        params = {
            "pageNo": page_no,
            "pageSize": page_size,
            "reqType": 0,
            "sort": 1,
        }
        resp = self.session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        body = resp.json()

        data = body.get("data") or {}
        rows: List[Dict[str, Any]] = data.get("rows") or data.get("list") or []
        activities: List[IGPSportActivity] = []
        for row in rows:
            ride_id = row.get("rideId") or row.get("id")
            if not ride_id:
                continue
            activities.append(
                IGPSportActivity(
                    ride_id=str(ride_id),
                    title=str(row.get("title") or row.get("rideName") or f"Ride {ride_id}"),
                    start_time=str(row.get("startTime") or ""),
                    distance_m=float(row.get("totalDistance") or row.get("distance") or 0.0),
                    duration_s=float(row.get("totalMovingTime") or row.get("duration") or 0.0),
                )
            )
        return activities

    def get_fit_download_url(self, ride_id: str) -> str:
        self._ensure_logged_in()
        url = f"{self.base_url}/web-gateway/web-analyze/activity/getDownloadUrl/{ride_id}"
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()
        body = resp.json()

        data = body.get("data")
        if isinstance(data, str) and data.startswith("http"):
            return data
        if isinstance(data, dict):
            for key in ("fitUrl", "url", "downloadUrl"):
                val = data.get(key)
                if val:
                    return str(val)
        raise IGPSportError(f"Could not resolve FIT download URL for ride {ride_id}: {body}")

    def download_fit(self, ride_id: str, dest_path: Path) -> Path:
        download_url = self.get_fit_download_url(ride_id)
        resp = requests.get(download_url, timeout=60)
        resp.raise_for_status()
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(resp.content)
        return dest_path

    def delete_activity(self, ride_id: str) -> None:
        self._ensure_logged_in()
        url = f"{self.base_url}/web-gateway/web-analyze/activity/{ride_id}"
        resp = self.session.delete(url, timeout=30)
        resp.raise_for_status()
        if resp.content:
            body = resp.json()
            code = body.get("code")
            if code not in (0, 200, None):
                raise IGPSportError(
                    f"Failed to delete iGPSport ride {ride_id} (code={code}): {body.get('message')}"
                )

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Optional

from garminconnect import Garmin


class GarminClient:
    """Wrapper around `garminconnect` with persistent OAuth token support for MFA & CI."""

    def __init__(
        self,
        email: str,
        password: str,
        token_dir: Path,
        token_b64: Optional[str] = None,
    ) -> None:
        self.email = email
        self.password = password
        self.token_dir = token_dir
        self.token_b64 = token_b64
        self._client: Optional[Garmin] = None

    def _restore_token_from_b64(self) -> None:
        if not self.token_b64:
            return
        self.token_dir.mkdir(parents=True, exist_ok=True)
        raw = base64.b64decode(self.token_b64.encode("utf-8")).decode("utf-8")
        files = json.loads(raw)
        for filename, content in files.items():
            (self.token_dir / filename).write_text(content, encoding="utf-8")

    def export_token_b64(self) -> str:
        """Export cached Garth/Garmin OAuth token files as a base64 string for GitHub Secrets."""
        if not self.token_dir.exists():
            raise FileNotFoundError(f"Token directory does not exist: {self.token_dir}")
        files = {
            p.name: p.read_text(encoding="utf-8")
            for p in sorted(self.token_dir.iterdir())
            if p.is_file() and p.suffix == ".json"
        }
        payload = json.dumps(files).encode("utf-8")
        return base64.b64encode(payload).decode("utf-8")

    def login(self) -> None:
        self._restore_token_from_b64()
        self.token_dir.mkdir(parents=True, exist_ok=True)

        client = Garmin(self.email, self.password)
        client.login(tokenstore=str(self.token_dir))
        self._client = client

    def upload_fit(self, fit_path: Path) -> None:
        if self._client is None:
            self.login()
        assert self._client is not None
        self._client.upload_activity(str(fit_path))

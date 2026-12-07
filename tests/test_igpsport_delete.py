from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from igpsport_client import IGPSportClient, IGPSportError
from sync import parse_args


class TestIGPSportDelete(unittest.TestCase):
    def test_delete_activity_calls_expected_endpoint(self) -> None:
        client = IGPSportClient("user@example.com", "secret", region="en")
        client._access_token = "fake-token"

        mock_resp = MagicMock()
        mock_resp.content = b'{"code":0,"message":"success","data":null}'
        mock_resp.json.return_value = {"code": 0, "message": "success", "data": None}
        client.session.delete = MagicMock(return_value=mock_resp)

        client.delete_activity("91798738")

        client.session.delete.assert_called_once_with(
            "https://prod.en.igpsport.com/service/web-gateway/web-analyze/activity/91798738",
            timeout=30,
        )

    def test_delete_activity_raises_on_nonzero_api_code(self) -> None:
        client = IGPSportClient("user@example.com", "secret", region="en")
        client._access_token = "fake-token"

        mock_resp = MagicMock()
        mock_resp.content = b'{"code":500,"message":"error"}'
        mock_resp.json.return_value = {"code": 500, "message": "error"}
        client.session.delete = MagicMock(return_value=mock_resp)

        with self.assertRaises(IGPSportError):
            client.delete_activity("91798738")

    def test_cli_flag_delete_after_sync(self) -> None:
        args = parse_args(["--delete-after-sync", "--delete-already-synced", "--dry-run"])
        self.assertTrue(args.delete_after_sync)
        self.assertTrue(args.delete_already_synced)
        self.assertTrue(args.dry_run)


if __name__ == "__main__":
    unittest.main()

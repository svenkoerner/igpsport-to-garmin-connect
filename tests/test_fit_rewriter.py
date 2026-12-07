from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fit_tool.fit_file import FitFile
from fit_tool.fit_file_builder import FitFileBuilder
from fit_tool.profile.messages.device_info_message import DeviceInfoMessage
from fit_tool.profile.messages.file_id_message import FileIdMessage
from fit_tool.profile.messages.record_message import RecordMessage
from fit_tool.profile.profile_type import FileType, Manufacturer

from fit_rewriter import rewrite_fit_for_garmin


class TestFitRewriter(unittest.TestCase):
    def test_rewrites_head_unit_to_garmin_edge_and_preserves_sensors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            raw_path = tmp_dir / "igpsport_raw.fit"
            out_path = tmp_dir / "garmin_rewritten.fit"

            # Build a synthetic iGPSport-like FIT file
            builder = FitFileBuilder(auto_define=True)

            file_id = FileIdMessage()
            file_id.type = FileType.ACTIVITY
            file_id.manufacturer = Manufacturer.IGPSPORT.value
            file_id.product = 100
            file_id.serial_number = 123456
            builder.add(file_id)

            head_unit = DeviceInfoMessage()
            head_unit.device_index = 0
            head_unit.manufacturer = Manufacturer.IGPSPORT.value
            head_unit.product = 100
            builder.add(head_unit)

            hr_sensor = DeviceInfoMessage()
            hr_sensor.device_index = 1
            hr_sensor.manufacturer = Manufacturer.WAHOO_FITNESS.value
            hr_sensor.product = 55
            builder.add(hr_sensor)

            rec = RecordMessage()
            rec.heart_rate = 148
            rec.power = 220
            builder.add(rec)

            builder.build().to_file(str(raw_path))

            # Rewrite for Garmin Edge 840 (4061)
            rewrite_fit_for_garmin(raw_path, out_path, product_id=4061)
            self.assertTrue(out_path.exists())

            parsed = FitFile.from_file(str(out_path))
            messages = [r.message for r in parsed.records if r.message is not None]

            file_ids = [m for m in messages if isinstance(m, FileIdMessage)]
            self.assertEqual(len(file_ids), 1)
            self.assertEqual(file_ids[0].manufacturer, Manufacturer.GARMIN.value)
            self.assertEqual(file_ids[0].product, 4061)

            dev_infos = [m for m in messages if isinstance(m, DeviceInfoMessage)]
            self.assertEqual(len(dev_infos), 2)
            self.assertEqual(dev_infos[0].manufacturer, Manufacturer.GARMIN.value)
            self.assertEqual(dev_infos[0].product, 4061)
            # External HR sensor should remain untouched
            self.assertEqual(dev_infos[1].manufacturer, Manufacturer.WAHOO_FITNESS.value)
            self.assertEqual(dev_infos[1].product, 55)

            records = [m for m in messages if isinstance(m, RecordMessage)]
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].heart_rate, 148)
            self.assertEqual(records[0].power, 220)


if __name__ == "__main__":
    unittest.main()

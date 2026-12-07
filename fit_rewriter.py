from __future__ import annotations

from pathlib import Path

from fit_tool.fit_file import FitFile
from fit_tool.fit_file_builder import FitFileBuilder
from fit_tool.profile.messages.device_info_message import DeviceInfoMessage
from fit_tool.profile.messages.file_id_message import FileIdMessage
from fit_tool.profile.profile_type import Manufacturer

# Default to Garmin Edge 840 (product ID 4061).
# Other common Garmin Edge IDs: Edge 1040 = 3843, Edge 830 = 3122, Edge 530 = 3121.
DEFAULT_GARMIN_PRODUCT_ID = 4061


def rewrite_fit_for_garmin(
    input_path: Path,
    output_path: Path,
    product_id: int = DEFAULT_GARMIN_PRODUCT_ID,
) -> Path:
    """Rewrite a FIT file's device metadata so Garmin Connect counts Training Load.

    Updates `file_id` and the primary `device_info` (device_index == 0) to report
    manufacturer=Garmin (1) and the given Garmin Edge `product_id`, then rebuilds
    the FIT file with a valid CRC checksum.
    """
    fit_file = FitFile.from_file(str(input_path))
    builder = FitFileBuilder(auto_define=True)

    for record in fit_file.records:
        message = record.message
        if message is None:
            continue

        if isinstance(message, FileIdMessage) or message.global_id == FileIdMessage.ID:
            message.manufacturer = Manufacturer.GARMIN.value
            message.product = product_id
            if hasattr(message, "garmin_product"):
                message.garmin_product = product_id
        elif (
            isinstance(message, DeviceInfoMessage)
            or message.global_id == DeviceInfoMessage.ID
        ):
            # Only rewrite the head unit (device_index 0 or unset), keep external sensors intact.
            device_index = getattr(message, "device_index", None)
            if device_index in (None, 0):
                message.manufacturer = Manufacturer.GARMIN.value
                message.product = product_id
                if hasattr(message, "garmin_product"):
                    message.garmin_product = product_id

        builder.add(message)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    updated_fit = builder.build()
    updated_fit.to_file(str(output_path))
    return output_path

"""Verify the native app icon and narrow required-reason manifest without Xcode."""
import json
from pathlib import Path
import plistlib
import struct

SOURCE = Path(__file__).resolve().parents[1] / "SignalLens"
ICON_DIR = SOURCE / "Assets.xcassets" / "AppIcon.appiconset"
entries = json.loads((ICON_DIR / "Contents.json").read_text())["images"]
assert len(entries) == 1 and entries[0]["size"] == "1024x1024"
with (ICON_DIR / entries[0]["filename"]).open("rb") as f:
    header = f.read(29)
assert header[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
assert struct.unpack(">IIBBBBB", header[16:])[:4] == (1024, 1024, 8, 2), "Use a truecolor RGB icon with no transparency."

with (SOURCE / "Resources" / "PrivacyInfo.xcprivacy").open("rb") as f:
    manifest = plistlib.load(f)
assert manifest["NSPrivacyAccessedAPITypes"] == [{
    "NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults",
    "NSPrivacyAccessedAPITypeReasons": ["CA92.1"],
}], "Review changes to required-reason API declarations before release."
print("1024 px opaque app icon and required-reason API manifest verified.")

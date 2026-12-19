"""Choose a usable iPhone from the active Xcode's simctl JSON listing."""

import json
import re
import sys
import uuid

RUNTIME = re.compile(r"^com\.apple\.CoreSimulator\.SimRuntime\.iOS-([0-9]+(?:-[0-9]+)*)$")
PREFERRED = ("iPhone 16", "iPhone 17", "iPhone 15")


def choose(listing: dict) -> str:
    candidates = []
    for runtime, devices in listing["devices"].items():
        match = RUNTIME.fullmatch(runtime)
        if not match:
            continue
        version = tuple(map(int, match[1].split("-")))
        if version < (17,):
            continue
        for device in devices:
            name = device.get("name", "")
            if not name.startswith("iPhone ") or not device.get("isAvailable"):
                continue
            udid = str(uuid.UUID(device["udid"])).upper()
            priority = len(PREFERRED) - PREFERRED.index(name) if name in PREFERRED else 0
            candidates.append((version, priority, name, udid))
    if not candidates:
        raise ValueError("No available iPhone simulator with iOS 17 or later")
    return max(candidates)[-1]


if __name__ == "__main__":
    try:
        print(choose(json.load(sys.stdin)))
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(f"Simulator selection failed: {error}")

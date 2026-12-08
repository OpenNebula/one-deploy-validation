import json
import re
import sys
from pathlib import Path

data = json.load(sys.stdin)

pci_root = Path("/sys/bus/pci/devices")
inventory = data.get("pci_devices") or []
info_patterns = data.get("info_patterns", [])
warn_patterns = data.get("warn_patterns", [])

entries = {"INFO": [], "WARN": [], "FAIL": []}


def normalize_pci(address):
    address = str(address).lower()
    return "0000:" + address if address.count(":") == 1 else address


def verify_pf(device, vf_id=None):
    address = normalize_pci(device.get("address", ""))

    if not re.fullmatch(
        r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]",
        address
    ):
        return False

    path = pci_root / address

    if not path.exists():
        return False

    name = device.get("set_name")

    if name and not (path / "net" / name).exists():
        return False

    if "set_numvfs" in device:
        try:
            expected = int(device["set_numvfs"])
            actual = int((path / "sriov_numvfs").read_text().strip())
            vfs = list(path.glob("virtfn*"))

            if actual != expected or len(vfs) != expected:
                return False

            if not all(vf.exists() for vf in vfs):
                return False

            if vf_id is not None:
                if not (path / ("virtfn" + str(vf_id))).exists():
                    return False

        except (OSError, ValueError):
            return False

    elif vf_id is not None:
        return False

    return True


for line in data.get("lines", []):
    line = line.strip()

    if not line:
        continue

    severity = "FAIL"

    vf_reset = re.search(
        r"kernel: ice ([0-9a-f:.]+): VF ID: (\d+) in reset\. Try again\.",
        line
    )

    rename_error = re.search(
        r"systemd-udevd\[\d+\]:.*Failed to rename network interface "
        r"\d+ from '[^']+' to '([^']+)': File exists",
        line
    )

    if vf_reset:
        address = normalize_pci(vf_reset.group(1))
        vf_id = int(vf_reset.group(2))

        matches = [
            device for device in inventory
            if normalize_pci(device.get("address", "")) == address
        ]

        if len(matches) == 1 and verify_pf(matches[0], vf_id):
            severity = "INFO"

    elif rename_error:
        name = rename_error.group(1)

        matches = [
            device for device in inventory
            if device.get("set_name") == name
        ]

        if len(matches) == 1 and verify_pf(matches[0]):
            severity = "INFO"

    elif any(re.search(pattern, line) for pattern in warn_patterns):
        severity = "WARN"

    elif any(re.search(pattern, line) for pattern in info_patterns):
        severity = "INFO"

    entries[severity].append(line)


status = (
    "failed" if entries["FAIL"] else
    "warn" if entries["WARN"] else
    "info" if entries["INFO"] else
    "ok"
)

comment = [
    "Journal severity summary:",
    "INFO: {}".format(len(entries["INFO"])),
    "WARN: {}".format(len(entries["WARN"])),
    "FAIL: {}".format(len(entries["FAIL"]))
]

for severity in ("FAIL", "WARN", "INFO"):
    if entries[severity]:
        comment.append("")
        comment.append("[{}]".format(severity))
        comment.extend("- " + line for line in entries[severity])

print(json.dumps({
    "status": status,
    "counts": {
        severity: len(lines)
        for severity, lines in entries.items()
    },
    "comment": "\n".join(comment)
}))

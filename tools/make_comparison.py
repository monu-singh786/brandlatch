"""Copy a campaign contact sheet after a complete, pinned CLI replay."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

CLI = Path(__file__).resolve().parents[1] / "skills/brandlatch/scripts/brandlatch.py"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["lock", "products", "result", "out"]:
        p.add_argument("--" + name, type=Path, required=True)
    for name in ["expect", "plan", "receipt"]:
        p.add_argument("--" + name, required=True)
    opts = p.parse_args()
    if opts.out.suffix.lower() != ".png" or any(
        opts.out.resolve().is_relative_to(v.resolve()) for v in [opts.result, opts.lock]
    ):
        p.error("Choose a fresh PNG outside the approved style and campaign.")
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(CLI),
            "verify-campaign",
            "--lock",
            str(opts.lock),
            "--products",
            str(opts.products),
            "--expect",
            opts.expect,
            "--plan",
            opts.plan,
            "--result",
            str(opts.result),
            "--receipt",
            opts.receipt,
        ],
        capture_output=True,
        timeout=300,
    )
    if proc.returncode or not json.loads(proc.stdout).get("ok"):
        raise SystemExit("Campaign replay failed. Check the saved IDs and originals.")
    data = (opts.result / "contact.png").read_bytes()
    record = json.loads((opts.result / "campaign.json").read_bytes())
    if record["receipt"] != opts.receipt or sha256(data).hexdigest() != record["files"]["contact.png"]:
        raise SystemExit("The contact sheet changed during review.")
    with opts.out.open("xb") as f:
        f.write(data)
    print("Verified contact sheet copied. Use fictional or cleared materials for documentation.")


if __name__ == "__main__":
    main()

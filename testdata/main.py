"""Generates oBDS test data for a project and converts it with obds2fhir into
FHIR bundles, together with the answers queries on them must give."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import dktk
import fhir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=["dktk"])
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out: Path = args.out

    # Same image and arguments give the same data, so a finished run for them
    # is kept. Images built locally have no revision and always regenerate.
    revision = os.environ.get("REVISION", "")
    inputs = f"{revision} {args.project} seed={args.seed}"
    stamp = out / ".inputs"
    if revision and stamp.exists() and stamp.read_text() == inputs:
        print(f"{out} already holds {inputs}")
        return
    out.mkdir(parents=True, exist_ok=True)
    for path in out.iterdir():
        shutil.rmtree(path) if path.is_dir() else path.unlink()

    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        input_dir = root / "InputData"
        input_dir.mkdir()

        start = time.monotonic()
        match args.project:
            case "dktk":
                expected = dktk.generate(args.seed, input_dir)
        print(f"Generated in {time.monotonic() - start:.0f}s")

        start = time.monotonic()
        convert(root)
        erroneous = list((root / "tmp/erroneous").iterdir())
        if erroneous:
            raise SystemExit(f"obds2fhir failed on {len(erroneous)} files")
        print(f"Converted in {time.monotonic() - start:.0f}s")

        start = time.monotonic()
        count = fhir.merge(root / "tmp/FHIR_Patients", out / "bundles")
        print(f"Merged into {count} bundles in {time.monotonic() - start:.0f}s")

    (out / "expected.json").write_text(json.dumps(expected, indent=2) + "\n")
    # Last, so that an interrupted run is redone
    stamp.write_text(inputs)
    print(f"Wrote {inputs} to {out}")


def convert(root: Path) -> None:
    """Runs obds2fhir on root/InputData. Without a store it only converts, and
    leaves the bundles in root/tmp/FHIR_Patients."""
    for directory in [
        "Processed",
        "tmp/oBDS_Patients",
        "tmp/ADT_Patients",
        "tmp/FHIR_Patients",
        "tmp/erroneous",
    ]:
        (root / directory).mkdir(parents=True, exist_ok=True)
    env = os.environ | {"FILE_PATH": str(root), "STORE_PATH": ""}
    subprocess.run(["java", "-jar", "/obds2fhir/obds2fhir.jar"], env=env, check=True)


if __name__ == "__main__":
    main()

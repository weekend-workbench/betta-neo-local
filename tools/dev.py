"""Build a component-only dev archive or print its file hashes; no deployment."""

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

from .common import ROOT


def component_files():
    root = ROOT / "custom_components/betta_neo"
    return root, sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix in (".py", ".json", ".yaml", ".js")
        and "__pycache__" not in p.parts
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("hashes")
    build = sub.add_parser("package")
    build.add_argument("--output", default="work/betta-neo-local.tgz")
    args = p.parse_args()
    root, files = component_files()
    if args.action == "hashes":
        print(
            json.dumps(
                {
                    str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest()
                    for f in files
                },
                indent=2,
            )
        )
    else:
        dest = Path(args.output)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(dest, "w:gz") as archive:
            for file in files:
                archive.add(file, arcname="betta_neo/" + str(file.relative_to(root)))
        print(
            json.dumps(
                {
                    "component_files": len(files),
                    "version": json.loads((root / "manifest.json").read_text())[
                        "version"
                    ],
                }
            )
        )


if __name__ == "__main__":
    main()

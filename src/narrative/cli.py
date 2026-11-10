"""Command line entry points."""

from __future__ import annotations

import argparse
import json

from narrative.config import definitions_hash, load_definitions
from narrative.fetch_pilot import fetch_pilot
from narrative.fixture import build_replay


def main() -> None:
    parser = argparse.ArgumentParser(description="Narrative forecast pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hash-definitions")
    sub.add_parser("fetch-pilot")
    sub.add_parser("build-fixture")
    args = parser.parse_args()
    if args.command == "hash-definitions":
        definitions = load_definitions()
        print(json.dumps({"sha256": definitions_hash(), "version": definitions["version"]}))
    elif args.command == "fetch-pilot":
        frame = fetch_pilot()
        print(frame)
    elif args.command == "build-fixture":
        summary = build_replay()
        print(json.dumps({"status": summary["status"], "sha256": summary["definitions_sha256"], "label": summary["bootstrap"]["label"]}))


if __name__ == "__main__":
    main()

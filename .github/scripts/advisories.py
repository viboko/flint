#!/usr/bin/env python3
# SPDX-FileCopyrightText: The flint contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

"""Finds the security advisories that affect flint's dependencies.

Runs `cargo deny check advisories`, with this checkout's deny.toml, over
the CLI and the playground, in one of two ways:

- `compare <base>`: fails only on an advisory that this checkout has and
  the one at <base> doesn't. An advisory published for a dependency that's
  already there would otherwise fail every PR until it's dealt with,
  whatever the PR changes. Used by `just deny-new`, in ci.yml.
- `report`: prints Markdown listing every advisory, and writes how many
  there are to `--count`. .github/workflows/advisories.yml keeps a
  tracking issue's body in sync with it.

See docs/tooling.md. Standard library only, so it runs on a stock CI
runner with no setup.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

MARKER = "<!-- flint-advisories-report -->"
CONFIG = Path("deny.toml")
PARTS = {"the CLI": "Cargo.toml", "the playground": "playground/Cargo.toml"}


def errors_in(output):
    """Returns the fields of each error among cargo-deny's JSON lines."""
    found = []
    for line in output.splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") == "diagnostic" and entry["fields"]["severity"] == "error":
            found.append(entry["fields"])
    return found


def advisories(manifest):
    """Returns {id: (title, crates)} for each advisory cargo-deny rejects."""
    command = ["cargo", "deny", "--format", "json", "--manifest-path", str(manifest)]
    command += ["--config", str(CONFIG.resolve()), "check", "advisories"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    found = {}
    for error in errors_in(result.stderr):
        advisory = error.get("advisory")
        if not advisory:
            sys.exit(f"cargo deny failed on {manifest}: {error['message']}")
        crates = {f"{g['Krate']['name']} {g['Krate']['version']}" for g in error.get("graphs", [])}
        title, seen = found.get(advisory["id"], (advisory["title"], set()))
        found[advisory["id"]] = (title, seen | crates)
    # It also fails when, say, it can't download the advisories.
    if result.returncode != 0 and not found:
        sys.exit(f"cargo deny failed on {manifest}:\n{result.stderr}")
    return found


def check(root):
    """Returns {part: its advisories} for the checkout at root."""
    return {part: advisories(root / manifest) for part, manifest in PARTS.items()}


def compare(base):
    # In this order, so that an advisory published in between is never
    # taken for one that's only here.
    here = check(Path())
    there = check(base)
    failed = False
    for part, found in here.items():
        for advisory, (title, crates) in sorted(found.items()):
            new = advisory not in there[part]
            failed = failed or new
            state = "NEW" if new else "already there"
            print(f"{state}: {advisory} in {part}: {', '.join(sorted(crates))}: {title}")
    if not any(here.values()):
        print("No advisories.")
    return 1 if failed else 0


def report(count, run_url):
    found = check(Path())
    total = len({advisory for part in found.values() for advisory in part})
    Path(count).write_text(f"{total}\n", encoding="utf-8")
    print(f"{MARKER}\n")
    if total == 0:
        print("No advisories affect flint's dependencies.")
    else:
        print("These advisories affect a dependency on `main`. They don't fail PRs that don't")
        print("add them. Update the crate, or if there's no fix, ignore the advisory in")
        print("`deny.toml` with the reason.")
    for part, listed in found.items():
        if listed:
            print(f"\n## In {part}\n")
        for advisory, (title, crates) in sorted(listed.items()):
            link = f"https://rustsec.org/advisories/{advisory}"
            print(f"- [{advisory}]({link}), {', '.join(sorted(crates))}: {title}")
    print(f"\n[Latest run]({run_url})")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Find advisories that affect dependencies.")
    commands = parser.add_subparsers(dest="command", required=True)
    comparing = commands.add_parser("compare", help="fail on advisories a checkout doesn't have")
    comparing.add_argument("base", type=Path, help="the other checkout")
    reporting = commands.add_parser("report", help="print every advisory as Markdown")
    reporting.add_argument("--count", required=True, help="file to write how many there are to")
    reporting.add_argument("--run-url", required=True, help="link to the workflow run")
    args = parser.parse_args()
    if args.command == "compare":
        return compare(args.base)
    return report(args.count, args.run_url)


if __name__ == "__main__":
    sys.exit(main())

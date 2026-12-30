#!/usr/bin/env python3
"""Writes the record of a passed test run on the owner's Mac, for scripts/test-gate.py (core-utils#282).

    scripts/local-record.py <version> <archive of th-tool-native> <file built and tested>...

The record local-tests/<version>/<runner>.json goes on the branch `local-tests` of this repository (made from the
default branch when missing): version, runner (macos-latest for arm64, macos-15-intel for x86_64), architecture,
macOS version, the archive and its SHA-256, the SHA-256 of the files built and tested, the result, the time and the
commit of the scripts. Only a passed run is recorded: scripts/local-test.sh calls this after all its checks.
"""
import base64
import datetime
import hashlib
import json
import os
import platform
import subprocess
import sys

RUNNER = {"arm64": "macos-latest", "x86_64": "macos-15-intel"}


def sh(*cmd, input=None):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, input=input).stdout.strip()


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main(version, archive, *built):
    if platform.system() != "Darwin":
        sys.exit("a record is for a run on the owner's Mac")
    arch = platform.machine()
    repo = sh("gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner")
    record = {
        "repository": repo,
        "version": version,
        "runner": RUNNER[arch],
        "arch": arch,
        "macos": f"macOS {platform.mac_ver()[0]}",
        "archive": os.path.basename(archive),
        "archive_sha256": sha256(archive),
        "built": {os.path.basename(b): sha256(b) for b in built},
        "result": "pass",
        "time": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scripts": sh("git", "-C", os.path.dirname(os.path.abspath(__file__)), "rev-parse", "HEAD"),
        "by": "scripts/local-test.sh",
    }
    text = json.dumps(record, indent=2) + "\n"
    print(text)
    path = f"local-tests/{version}/{record['runner']}.json"
    try:
        sh("gh", "api", f"repos/{repo}/branches/local-tests", "--silent")
    except subprocess.CalledProcessError:
        default = sh("gh", "api", f"repos/{repo}", "--jq", ".default_branch")
        head = sh("gh", "api", f"repos/{repo}/git/ref/heads/{default}", "--jq", ".object.sha")
        sh("gh", "api", "-X", "POST", f"repos/{repo}/git/refs", "-f", "ref=refs/heads/local-tests", "-f", f"sha={head}",
           "--silent")
    old = subprocess.run(["gh", "api", f"repos/{repo}/contents/{path}?ref=local-tests", "--jq", ".sha"],
                         capture_output=True, text=True).stdout.strip()
    body = {"message": f"th-tool {version}: passed on the owner's Mac ({arch})", "branch": "local-tests",
            "content": base64.b64encode(text.encode()).decode(),
            "committer": {"name": "krm-demo", "email": "krm-demo@users.noreply.github.com"}}
    if old:
        body["sha"] = old
    sh("gh", "api", "-X", "PUT", f"repos/{repo}/contents/{path}", "--input", "-", "--silent", input=json.dumps(body))
    print(f"recorded: https://github.com/{repo}/blob/local-tests/{path}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])

#!/usr/bin/env python3
"""The gate between the tests and publishing, when GitHub may have no runner for a system (core-utils#282).

    test-gate.py missing   the systems whose test job got no runner: the matrix of the second try (output `matrix`)
    test-gate.py gate      system by system: tested on GitHub, on the owner's Mac, not tested, or failed

A test job that ran and failed blocks, always. A test job that never got a runner is no failure: GitHub cancels it
with the annotation "The job was not acquired by Runner ...", and only that annotation counts (a job cancelled by a
person blocks like a failure). It it gets a second try, and when that gets no runner either, the record of a run on the owner's Mac counts
(scripts/local-test.sh writes it on the branch `local-tests`), if it is for the same version and the same binary.
Without such a record the system is "not tested": publishing goes on, and the summary (and the release notes, where
the channel has them) names the system.

Environment: VERSION, MATRIX (the JSON {"include": [{"runner", "target"}, ...]} of the test jobs), BUILD_RESULT (the
result of the job that makes the files to publish), GH_TOKEN, and the usual GITHUB_* variables of a run.
"""
import base64
import json
import os
import re
import subprocess
import sys

# a run on the owner's Mac stands in only for a macOS runner of the same architecture
MAC_ARCH = {"macos-latest": "arm64", "macos-15-intel": "x86_64"}
LOCAL_BRANCH = "local-tests"


def gh_api(path, allow_missing=False):
    proc = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if proc.returncode != 0:
        if allow_missing and "404" in proc.stderr:
            return None
        sys.exit(f"gh api {path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def run_jobs():
    repo, run = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
    jobs, page = [], 1
    while True:
        data = gh_api(f"repos/{repo}/actions/runs/{run}/jobs?filter=latest&per_page=100&page={page}")
        jobs += data["jobs"]
        if len(data["jobs"]) < 100:
            return jobs
        page += 1


def not_acquired(job):
    """True when GitHub cancelled the job because no runner took it"""
    repo = os.environ["GITHUB_REPOSITORY"]
    notes = gh_api(f"repos/{repo}/check-runs/{job['id']}/annotations")
    return any("was not acquired by Runner" in n.get("message", "") for n in notes)


def state(runner, jobs):
    """failed / passed / no-runner, from the test jobs of one system (first and second try)"""
    mine = [j for j in jobs if re.match(rf"^(re)?test {re.escape(runner)}( / |$)", j["name"])]
    no_runner = [j for j in mine if j["conclusion"] == "cancelled" and not j.get("runner_name") and not_acquired(j)]
    others = [j for j in mine if j not in no_runner and j["conclusion"] != "skipped"]
    if any(j["conclusion"] != "success" for j in others):
        return "failed"   # it ran and did not pass, or it was cancelled for another reason, or it never finished
    if others:
        return "passed"
    return "no-runner" if no_runner else "failed"


def checksums(version):
    proc = subprocess.run(["gh", "release", "download", version, "--repo", "krm-demo/th-tool-native",
                           "--pattern", f"th-tool-{version}-checksums.txt", "--output", "-"],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"the checksums of th-tool-native {version}: {proc.stderr.strip()}")
    sums = {}
    for line in proc.stdout.splitlines():
        parts = line.replace("*", " ").split()
        sha = next((p for p in parts if re.fullmatch(r"[0-9a-f]{64}", p)), None)
        if sha:
            for p in parts:
                if p != sha:
                    sums[p] = sha
    return sums


def local_record(runner, target, version):
    """(True, text) when a valid record of a run on the owner's Mac counts for this system, else (False, why)"""
    if runner not in MAC_ARCH:
        return False, "no GitHub runner, and only a macOS runner can be stood in for"
    repo = os.environ["GITHUB_REPOSITORY"]
    found = gh_api(f"repos/{repo}/contents/local-tests/{version}/{runner}.json?ref={LOCAL_BRANCH}",
                   allow_missing=True)
    if not found:
        return False, f"no record local-tests/{version}/{runner}.json on the branch {LOCAL_BRANCH}"
    rec = json.loads(base64.b64decode(found["content"]))
    archive = f"th-tool-{version}-{target}.tar.gz"
    expected = {"repository": repo, "version": version, "runner": runner, "arch": MAC_ARCH[runner],
                "archive": archive, "result": "pass"}
    wrong = [f"{k}={rec.get(k)!r}, not {v!r}" for k, v in expected.items() if rec.get(k) != v]
    if wrong:
        return False, "the record does not fit: " + "; ".join(wrong)
    sha = checksums(version).get(archive)
    if rec.get("archive_sha256") != sha:
        return False, f"the record is for another binary: {rec.get('archive_sha256')} is not {sha} of th-tool-native"
    return True, (f"tested on the owner's Mac ({rec.get('macos', 'macOS')} {rec['arch']}, {rec.get('time', '?')}, "
                  f"{archive} {sha[:12]}…)")


def main(mode):
    version = os.environ["VERSION"]
    matrix = json.loads(os.environ["MATRIX"])["include"]
    jobs = run_jobs()
    out = open(os.environ["GITHUB_OUTPUT"], "a")
    summary = open(os.environ["GITHUB_STEP_SUMMARY"], "a")

    if mode == "missing":
        again = [m for m in matrix if state(m["runner"], jobs) == "no-runner"]
        out.write(f"matrix={json.dumps({'include': again}) if again else ''}\n")
        for m in again:
            summary.write(f"- `{m['runner']}`: no GitHub runner, trying once more\n")
        return 0

    if os.environ.get("BUILD_RESULT") != "success":
        summary.write(f"- the files to publish were not made (result: {os.environ.get('BUILD_RESULT')})\n")
        return 1
    rows, groups, failed = [], {"github": [], "mac": [], "untested": []}, False
    for m in matrix:
        runner, target = m["runner"], m["target"]
        st = state(runner, jobs)
        if st == "passed":
            groups["github"].append(target)
            rows.append((target, runner, "tested on GitHub"))
        elif st == "failed":
            failed = True
            rows.append((target, runner, "**FAILED**: blocks publishing"))
        else:
            ok, text = local_record(runner, target, version)
            groups["mac" if ok else "untested"].append(target)
            rows.append((target, runner, text if ok else f"**not tested**: {text}"))
    summary.write(f"### Tests of th-tool {version}\n\n| system | runner | |\n|---|---|---|\n")
    summary.writelines(f"| {t} | `{r}` | {s} |\n" for t, r, s in rows)
    parts = [f"on GitHub: {', '.join(groups['github'])}"] if groups["github"] else []
    if groups["mac"]:
        parts.append(f"on the owner's Mac (no GitHub runner): {', '.join(groups['mac'])}")
    if groups["untested"]:
        parts.append(f"NOT TESTED (no GitHub runner, no run on the owner's Mac): {', '.join(groups['untested'])}")
    out.write(f"tested={'; '.join(parts)}\n")
    out.write(f"untested={','.join(groups['untested'])}\n")
    if failed:
        summary.write("\nA test that ran and failed blocks publishing.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "gate"))

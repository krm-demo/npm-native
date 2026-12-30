#!/usr/bin/env bash
# The checks of one system before publishing: npm install th-tool from the packages as users do (the main package and
# the one of this system), the binary of that package found by th-tool, then every test of th-tool-node at the same tag.
# Used by .github/workflows/test.yml on the GitHub runners and by scripts/local-test.sh on the owner's Mac.
#   scripts/test-package.sh <version> <target, like macos-arm64> <dir with the .tgz packages> <dir with the tests of th-tool-node>
set -euo pipefail
VERSION=$1; TARGET=$2; PACKAGES=$(cd "$3" && pwd); TESTS=$(cd "$4" && pwd)
export VERSION TARGET
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir "$work/project" && cd "$work/project"

echo "== npm install th-tool@$VERSION"
echo '{ "private": true }' > package.json
npm install --no-audit --no-fund "$PACKAGES/th-tool-$VERSION.tgz" "$PACKAGES/krm-demo-th-tool-$TARGET-$VERSION.tgz"
npm ls --all

echo "== the binary of the package of this system, found by th-tool"
node - <<'JS'
const th = require("th-tool");
const path = require("node:path");
const binary = th.findBinary();
console.log("findBinary:", binary);
const expected = path.join("node_modules", "@krm-demo", `th-tool-${process.env.TARGET}`, "bin");
if (!path.dirname(binary).endsWith(expected)) throw new Error(`not the binary of the package: ${binary}`);
if (th.evaluateSync("1 + 2 * 3").text !== "7") throw new Error("1 + 2 * 3");
const first = th.runSync(["--version"]).stdout.split(/\r?\n/)[0];
console.log(first);
if (!first.startsWith(`th-tool ${process.env.VERSION} (native binary`)) throw new Error(first);
if (th.version !== process.env.VERSION) throw new Error(th.version);
JS
npx --no-install th-tool eval '2 * 21'
TH_TOOL_BIN=$(node -p 'require("th-tool").findBinary()')

echo "== the tests of th-tool-node against the binary of the package"
export TH_TOOL_BIN TH_TOOL_NODE_PREFIX="$work/project" TH_TOOL_VERSION="$VERSION"
cd "$TESTS/.." && node --test "$(basename "$TESTS")"/*.test.js
echo "== passed: th-tool $VERSION ($TARGET) on $(uname -s) $(uname -m)"

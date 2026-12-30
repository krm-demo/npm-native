#!/usr/bin/env bash
# The tests of publish.yml for this Mac, run on the owner's Mac when GitHub has no runner for it (core-utils#282).
#   scripts/local-test.sh <version> [--record]
# The same inputs as the workflow (the archives of the th-tool-native release, th-tool-node of core-utils at the same
# tag), the same scripts (build-packages.mjs, test-package.sh). With --record, a passed run writes its record on the
# branch local-tests (scripts/local-record.py), where the gate of the next publish run reads it. Nothing built here is
# published: the packages on npm are built by the workflow, from the same archives (the gate checks their SHA-256).
# Needs gh, git, node 24 and python3.
set -euo pipefail
VERSION=${1:?usage: scripts/local-test.sh <version> [--record]}; RECORD=${2:-}
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "not a version: '$VERSION'" >&2; exit 1; }
[ "$(uname -s)" = Darwin ] || { echo "for the owner's Mac" >&2; exit 1; }
case "$(uname -m)" in arm64) target=macos-arm64 ;; x86_64) target=macos-x64 ;; *) echo "unknown Mac" >&2; exit 1 ;; esac
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT

gh release download "$VERSION" --repo krm-demo/th-tool-native --dir "$work/archives" --pattern 'th-tool-*'
git clone -q --depth 1 --branch "$VERSION" --filter=blob:none --sparse https://github.com/krm-demo/core-utils.git "$work/core-utils"
git -C "$work/core-utils" sparse-checkout set th-tool-node
node "$here/build-packages.mjs" "$VERSION" "$work/core-utils" "$work/archives" "$work/dist"
( cd "$work/dist" && shasum -a 256 ./*.tgz )
"$here/test-package.sh" "$VERSION" "$target" "$work/dist" "$work/core-utils/th-tool-node/test"

if [ "$RECORD" = --record ]; then
  "$here/local-record.py" "$VERSION" "$work/archives/th-tool-$VERSION-$target.tar.gz" \
    "$work/dist/th-tool-$VERSION.tgz" "$work/dist/krm-demo-th-tool-$target-$VERSION.tgz"
fi

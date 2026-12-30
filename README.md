# krm-demo/npm-native

[th-tool docs](https://github.com/krm-demo/core-utils/tree/main/th-tool#readme) · [core-utils](https://github.com/krm-demo/core-utils) · [th-tool-native](https://github.com/krm-demo/th-tool-native) · [homebrew-native](https://github.com/krm-demo/homebrew-native) · [scoop-native](https://github.com/krm-demo/scoop-native) · [linux-native](https://github.com/krm-demo/linux-native) · [pypi-native](https://github.com/krm-demo/pypi-native) · **npm-native**

[th-tool](https://github.com/krm-demo/core-utils/tree/main/th-tool#readme) on [npm](https://www.npmjs.com/package/th-tool):
the native binary (no Java) and a small JavaScript API for Node.js 18+, as an ES module or with `require`, with
TypeScript types.

```bash
npx th-tool eval '1 + 2 * 3'                  # 7, without installing anything for good
npm install th-tool
node --input-type=module -e 'import { evaluate } from "th-tool"; console.log((await evaluate("1 + 2 * 3")).text)'
```

The API, with examples: [th-tool-node in core-utils](https://github.com/krm-demo/core-utils/tree/main/th-tool-node#readme).

The main package `th-tool` has the native binary of each system as an optional dependency, and npm installs only the
one that fits (the way of esbuild):

| System | Package |
|---|---|
| Linux x64, arm64 (glibc 2.34+: Ubuntu 22.04+, Debian 12+, RHEL 9, Amazon Linux 2023) | `@krm-demo/th-tool-linux-x64`, `@krm-demo/th-tool-linux-arm64` |
| macOS Apple silicon, Intel | `@krm-demo/th-tool-macos-arm64`, `@krm-demo/th-tool-macos-x64` |
| Windows x64 | `@krm-demo/th-tool-windows-x64` |

None for Alpine (musl) or Windows on ARM: there `th-tool` says so, and works with th-tool on the JVM (`TH_TOOL_BIN`
set to any executable of th-tool, or `th-tool` on `PATH`). An install with `--omit=optional` gets no binary either.

## How a version gets here

```
core-utils tag <v> (th-tool-node/) ────┐
th-tool-native release <v> (archives) ─┴─▶ publish.yml here ─▶ npm th-tool <v> + @krm-demo/th-tool-<target> <v>
```

Nobody publishes by hand and nothing is built here: [publish.yml](.github/workflows/publish.yml) repackages.

1. **check**: the newest release of [th-tool-native](https://github.com/krm-demo/th-tool-native/releases) (or the
   version given) that is not on npm yet and whose core-utils tag has `th-tool-node/`.
2. **packages**: [scripts/build-packages.mjs](scripts/build-packages.mjs) puts the binary of each archive (checked
   against the checksums of the release), with its `LICENSE` and `NOTICE`, into a package per system (`os`, `cpu`,
   and `libc: glibc` on Linux), and the JavaScript package of that core-utils tag, with the version and the five
   optional dependencies, into `th-tool`; `npm pack` each.
3. **test**, on the five systems ([test.yml](.github/workflows/test.yml), [scripts/test-package.sh](scripts/test-package.sh)): `npm install` of `th-tool` and the package of that system in a fresh project; the
   package must find its binary and the versions must match; then every test of th-tool-node at that tag (every
   function, every example of the help) against that binary.
4. **missing**, **retest**, **tested** ([scripts/test-gate.py](scripts/test-gate.py)): a system whose test job got no
   GitHub runner (it happens to `macos-latest`; only GitHub's annotation "The job was not acquired by Runner ..."
   counts) gets a second try. If that gets no runner either, a passed run on the owner's Mac counts, see below.
   Without one, the system is published as **not tested**, and the summary of the run names it. A test that ran and
   failed always blocks.
5. **publish**, only after the gate passed: the five platform packages, then `th-tool`; trusted publishing (OIDC), no
   token anywhere; the environment `npm` takes only `main`. A package on npm already is skipped, so a run can repeat.
6. **installed**: [install.yml](.github/workflows/install.yml) runs `npm install th-tool@<v>` from npm itself on the
   five systems and checks the command, the ES module and `require` (it retries while the registry catches up).
   Also by hand, for any version.

Started right after a release of th-tool-native by the GitHub App krm-demo-release-bot, and every 30 minutes as the
safety net. By hand: Actions → publish → Run workflow, with a version. npm from the schedule or the bot needs the
repository variable `PUBLISH_NPM=true`. A pull request runs check, packages and test for the latest release of
th-tool-native and publishes nothing (before the first core-utils release with `th-tool-node/`, with its `main`).

**A test run on the owner's Mac** (core-utils#282), when GitHub has no Mac runner: `scripts/local-test.sh <version>
--record`, run by the owner's session (no self-hosted runner: a pull request from a fork could run code on the Mac).
It takes the same inputs and runs the same scripts as the workflow, and writes `local-tests/<version>/<runner>.json`
on the branch `local-tests`: the version, the architecture, the archive of th-tool-native and its SHA-256, the
SHA-256 of the packages it tested, the result. The gate takes it only for the same version, architecture and binary
(checked against the checksums of the th-tool-native release). It counts for the tests only: the packages on npm are
always the ones built by the workflow.

A release is five packages of ~31 MB (packed) and a small main one.

## License

Apache License 2.0. The platform packages carry th-tool's own `LICENSE` and `NOTICE` (from the archives of
th-tool-native), the main package the `LICENSE` of core-utils.

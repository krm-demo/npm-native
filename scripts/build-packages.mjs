#!/usr/bin/env node
// Builds the six npm packages of th-tool: five with the native binary of th-tool-native (one per platform) and the
// main package th-tool, the JavaScript package of core-utils (th-tool-node/ of the same tag) with the five as optional
// dependencies; npm installs only the one that fits the system (os, cpu, libc), as esbuild does.
//
//   node scripts/build-packages.mjs VERSION CORE_UTILS_DIR ARCHIVES_DIR OUT_DIR
//
// CORE_UTILS_DIR: a checkout of krm-demo/core-utils at the tag VERSION (th-tool-node/ and LICENSE are read).
// ARCHIVES_DIR: the five archives of the th-tool-native release VERSION, checked against its checksums file.
// OUT_DIR gets the folders of the packages and their tarballs (npm pack). Only Node.js, tar and unzip.
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

export const TARGETS = {  // th-tool-native target -> what npm checks before it installs the package
  "linux-x64": { os: "linux", cpu: "x64", libc: "glibc", archive: ".tar.gz", binary: "th-tool" },
  "linux-arm64": { os: "linux", cpu: "arm64", libc: "glibc", archive: ".tar.gz", binary: "th-tool" },
  "macos-arm64": { os: "darwin", cpu: "arm64", archive: ".tar.gz", binary: "th-tool" },
  "macos-x64": { os: "darwin", cpu: "x64", archive: ".tar.gz", binary: "th-tool" },
  "windows-x64": { os: "win32", cpu: "x64", archive: ".zip", binary: "th-tool.exe" },
};

const SCOPE = "@krm-demo";
const REPOSITORY = { type: "git", url: "git+https://github.com/krm-demo/npm-native.git" };

function fail(message) {
  console.error(`error: ${message}`);
  process.exit(1);
}

function write(file, text, mode = 0o644) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
  fs.chmodSync(file, mode);
}

function json(value) {
  return `${JSON.stringify(value, null, 2)}\n`;
}

/** the binary, LICENSE and NOTICE of an archive of th-tool-native */
function unpack(archive, binary, into) {
  fs.mkdirSync(into, { recursive: true });
  if (archive.endsWith(".zip")) {
    execFileSync("unzip", ["-q", "-o", archive, "-d", into]);
  } else {
    execFileSync("tar", ["-xzf", archive, "-C", into]);
  }
  const files = {};
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const file = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(file);
      } else {
        files[entry.name] = file;
      }
    }
  };
  walk(into);
  const missing = [binary, "LICENSE", "NOTICE"].filter((name) => !files[name]);
  if (missing.length) {
    fail(`${path.basename(archive)}: no ${missing.join(", ")}`);
  }
  return files;
}

function pack(dir, out) {
  const name = execFileSync("npm", ["pack", "--silent", "--pack-destination", out], { cwd: dir, encoding: "utf8" });
  return name.trim().split("\n").pop();
}

export function main(version, coreUtils, archives, out) {
  [coreUtils, archives, out] = [coreUtils, archives, out].map((dir) => path.resolve(dir));
  if (!/^\d+\.\d+\.\d+$/.test(version)) {
    fail(`not a version: '${version}'`);
  }
  const source = path.join(coreUtils, "th-tool-node");
  const manifest = JSON.parse(fs.readFileSync(path.join(source, "package.json"), "utf8"));
  if (manifest.name !== "th-tool") {
    fail(`${source}/package.json is not the package th-tool`);
  }

  const checksums = {};
  const sums = fs.readdirSync(archives).find((name) => name.endsWith("-checksums.txt"));
  if (!sums) {
    fail(`${archives} has no checksums file`);
  }
  for (const line of fs.readFileSync(path.join(archives, sums), "utf8").split("\n")) {
    const [digest, name] = line.trim().split(/\s+/);
    if (name) {
      checksums[name] = digest;
    }
  }

  fs.rmSync(out, { recursive: true, force: true });
  fs.mkdirSync(out, { recursive: true });
  const tarballs = [];
  const optional = {};
  for (const [target, t] of Object.entries(TARGETS)) {
    const name = `th-tool-${version}-${target}${t.archive}`;
    const archive = path.join(archives, name);
    const digest = createHash("sha256").update(fs.readFileSync(archive)).digest("hex");
    if (digest !== checksums[name]) {
      fail(`${name}: the SHA-256 is not the one of the checksums file`);
    }
    const files = unpack(archive, t.binary, path.join(out, "unpacked", target));
    const pkgName = `${SCOPE}/th-tool-${target}`;
    const dir = path.join(out, `th-tool-${target}`);
    write(path.join(dir, "bin", t.binary), fs.readFileSync(files[t.binary]), 0o755);
    write(path.join(dir, "LICENSE"), fs.readFileSync(files.LICENSE));
    write(path.join(dir, "NOTICE"), fs.readFileSync(files.NOTICE));
    write(path.join(dir, "README.md"), `# ${pkgName}\n\nThe native binary of [th-tool](https://github.com/krm-demo/core-utils/tree/main/th-tool) `
      + `${version} for ${target}, from the release of [th-tool-native](https://github.com/krm-demo/th-tool-native/releases/tag/${version}). `
      + "Install [th-tool](https://www.npmjs.com/package/th-tool) instead: it brings the package for your system along.\n");
    const platform = {
      name: pkgName,
      version,
      description: `The native binary of th-tool for ${target} (installed by the package th-tool)`,
      homepage: "https://github.com/krm-demo/core-utils/tree/main/th-tool",
      repository: REPOSITORY,
      license: "Apache-2.0",
      os: [t.os],
      cpu: [t.cpu],
      ...(t.libc ? { libc: [t.libc] } : {}),
      files: ["bin/", "NOTICE"],
      preferUnplugged: true,
    };
    write(path.join(dir, "package.json"), json(platform));
    tarballs.push(pack(dir, out));
    optional[pkgName] = version;
    fs.rmSync(path.join(out, "unpacked", target), { recursive: true, force: true });
  }
  fs.rmSync(path.join(out, "unpacked"), { recursive: true, force: true });

  // the main package: th-tool-node/ as it is, with the version and the five optional dependencies
  const dir = path.join(out, "th-tool");
  for (const file of ["README.md", ...manifest.files]) {
    fs.cpSync(path.join(source, file), path.join(dir, file), { recursive: true });
  }
  fs.copyFileSync(path.join(coreUtils, "LICENSE"), path.join(dir, "LICENSE"));
  // repository: this one, as in the platform packages. npm's trusted publishing requires repository.url to be the
  // repository that publishes; th-tool-node/ names core-utils, where its source lives (homepage still points there)
  const main = { ...manifest, version, repository: REPOSITORY, optionalDependencies: optional };
  write(path.join(dir, "package.json"), json(main));
  tarballs.push(pack(dir, out));

  for (const tarball of tarballs) {
    const size = fs.statSync(path.join(out, tarball)).size;
    console.log(`${tarball}  ${(size / 1024 / 1024).toFixed(1)} MB`);
  }
  return tarballs;
}

if (process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname)) {
  const [version, coreUtils, archives, out] = process.argv.slice(2);
  if (!out) {
    fail("usage: node scripts/build-packages.mjs VERSION CORE_UTILS_DIR ARCHIVES_DIR OUT_DIR");
  }
  main(version, coreUtils, archives, out);
}

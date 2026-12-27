// Run with node tests/preview-page.test.cjs. No network, browser or dependencies.
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { createHash, webcrypto } = require("node:crypto");
const PreviewChecks = require("../release/preview-page.js");

const hash = data => createHash("sha256").update(data).digest("hex");
const payload = (name, text) => ({name, size: text.length, sha256: hash(text)});
const input = (expected, text) => ({
  name: expected.name, size: text.length, arrayBuffer: async () => Buffer.from(text)
});
const kits = ["amd64", "arm64"].flatMap(arch =>
  ["desktop", "core"].map(edition => ({
    arch, edition, zip: payload(edition + "-" + arch + ".zip", "archive"),
    iso: payload(edition + "-" + arch + ".iso", "disk")
  }))
);

function start() {
  const state = new PreviewChecks(kits);
  state.select("silicon", "desktop");
  return state;
}
const zip = state => state.compare("zip", input(state.kit.zip, "archive"), webcrypto.subtle);
const iso = state => state.compare("iso", input(state.kit.iso, "disk"), webcrypto.subtle);

test("unsupported targets do not select an image, even when only one kit is present", async () => {
  const state = new PreviewChecks([kits[0]]);
  for (const host of ["", "other", "unknown", "silicon"]) {
    state.select(host, "core");
    assert.equal(state.kit, undefined);
    assert.equal(await state.compare("zip", {}, webcrypto.subtle), "unavailable");
  }
  state.select("windows", "core");
  assert.equal(state.kit, undefined);
  state.select("windows", "desktop");
  assert.equal(state.kit, kits[0]);
});

test("map only the chosen computer and edition, requiring ZIP before ISO", async () => {
  const state = start();
  for (const host of ["silicon", "intel", "windows"]) {
    for (const edition of ["core", "desktop"]) {
      state.select(host, edition);
      assert.equal(state.kit.arch, host === "silicon" ? "arm64" : "amd64");
      assert.equal(state.kit.edition, edition);
      assert.equal(state.mac, host !== "windows");
      assert.equal(state.passed, 0);
      assert.equal(await iso(state), "unavailable");
      assert.equal(await zip(state), "match");
      assert.equal(state.passed, 1);
      assert.equal(await iso(state), "match");
      assert.equal(state.passed, 2);
    }
  }
});

test("different name or length stops before any file read", async () => {
  const state = start();
  let reads = 0;
  const probe = {name: "wrong.zip", size: 7, arrayBuffer: async () => { reads++; }};
  assert.equal(await state.compare("zip", probe, webcrypto.subtle), "name");
  probe.name = state.kit.zip.name;
  probe.size++;
  assert.equal(await state.compare("zip", probe, webcrypto.subtle), "size");
  assert.equal(reads, 0);
  assert.equal(state.passed, 0);
});

test("a different byte or file read error clears that step and all later results", async () => {
  const state = start();
  await zip(state);
  await iso(state);
  assert.equal(await state.compare("iso", input(state.kit.iso, "disc"), webcrypto.subtle), "different");
  assert.equal(state.passed, 1);
  await iso(state);
  const probe = input(state.kit.zip, "archivE");
  assert.equal(await state.compare("zip", probe, webcrypto.subtle), "different");
  assert.equal(state.passed, 0);
  await zip(state);
  probe.arrayBuffer = async () => { throw Error("cancel"); };
  assert.equal(await state.compare("zip", probe, webcrypto.subtle), "error");
  assert.equal(state.passed, 0);
  assert.equal(state.busy, false);
  assert.equal(await iso(state), "unavailable");
  assert.equal(await state.compare("zip", input(state.kit.zip, "archive"), null), "error");
});

test("a host change during reading discards the old data without digesting it", async () => {
  const state = start();
  let resume;
  const probe = input(state.kit.zip, "archive");
  probe.arrayBuffer = () => new Promise(resolve => { resume = resolve; });
  const pending = state.compare("zip", probe, null);
  assert.equal(await zip(state), "unavailable");
  state.select("intel", "desktop");
  resume(Buffer.from("archive"));
  assert.equal(await pending, "reset");
  assert.equal(state.passed, 0);
  assert.equal(await zip(state), "match");
});

test("reselecting the same settings during a digest cannot produce an old pass", async () => {
  const state = start();
  await zip(state);
  const delayed = {digest: async (algorithm, data) => {
    assert.equal(state.busy, true);
    state.select("silicon", "desktop");
    return webcrypto.subtle.digest(algorithm, data);
  }};
  assert.equal(await state.compare("iso", input(state.kit.iso, "disk"), delayed), "reset");
  assert.equal(state.passed, 0);
  assert.equal(await iso(state), "unavailable");
});

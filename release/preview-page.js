"use strict";

// Both comparisons belong to one host and edition. Drop any late result after a reset.
const types = ["zip", "iso"];
class PreviewChecks {
  constructor(kits) {
    this.kits = kits;
    this.generation = 0;
    this.busy = false;
    this.select("", "desktop");
  }

  select(host, edition) {
    this.generation++;
    this.passed = 0;
    this.mac = host === "silicon" || host === "intel";
    this.arch = host === "silicon" ? "arm64" :
      (host === "intel" || host === "windows") ? "amd64" : "";
    this.available = this.kits.filter(item => item.arch === this.arch);
    this.kit = this.available.find(item => item.edition === edition);
  }

  async compare(kind, file, subtle) {
    const index = types.indexOf(kind);
    if (!this.kit || !file || this.busy || index < 0 || index > this.passed) return "unavailable";
    const version = this.generation;
    const expected = this.kit[kind];
    this.passed = index;
    if (file.name !== expected.name) return "name";
    if (file.size !== expected.size) return "size";
    this.busy = true;
    try {
      const bytes = await file.arrayBuffer();
      if (version !== this.generation) return "reset";
      const hash = await subtle.digest("SHA-256", bytes);
      if (version !== this.generation) return "reset";
      const actual = Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2, "0")).join("");
      if (actual !== expected.sha256) return "different";
      this.passed++;
      return "match";
    } catch {
      return version === this.generation ? "error" : "reset";
    } finally {
      this.busy = false;
    }
  }
}

if (typeof module !== "undefined") {
  module.exports = PreviewChecks;
} else {
  const checks = new PreviewChecks(/* INPUT */[]);
  const byId = id => document.getElementById(id);
  const host = byId("host");
  const editions = ["desktop", "core"].map(byId);
  const supportsDigest = Boolean(window.crypto && window.crypto.subtle && File.prototype.arrayBuffer);

  function showState(kind, text, error = false) {
    const state = byId(kind + "-state");
    state.textContent = text;
    state.classList.toggle("error", error);
  }

  function display() {
    const { kit, busy, passed } = checks;
    for (const [index, kind] of types.entries()) {
      const file = kit && kit[kind];
      byId(kind + "-name").textContent = file ? file.name : "";
      byId(kind + "-hash").textContent = file ? file.sha256 : "";
      const button = byId(kind + "-button");
      button.disabled = !kit || busy || index > passed || !supportsDigest;
      button.textContent = (index < passed ? "Recheck " : "Choose ") + kind.toUpperCase();
      byId(kind + "-stage").classList.toggle("done", index < passed);
      byId(kind + "-stage").classList.toggle("waiting", index > passed || !kit);
    }
    byId("count").textContent = passed + " of 2 matched";
    byId("prompt").hidden = Boolean(kit);
    byId("sums").hidden = !kit;
    byId("reset").hidden = !kit;
    byId("next").hidden = passed !== 2;
    byId("next").textContent = passed === 2 ?
      "Both files match. Attach the checked ISO as a read-only DVD to a new VM. Start offline and run blasto-guest before installing. Keep this ISO for recovery." : "";
  }

  function select() {
    const value = host.value;
    checks.select(value, byId("desktop").checked ? "desktop" : "core");
    const { kit, mac, arch, available } = checks;
    for (const option of editions) {
      option.disabled = Boolean(value) && !available.some(item => item.edition === option.id);
    }
    byId("guest").textContent = kit ? "Debian 13 · " + arch : "Debian 13";
    byId("help").textContent = !value ? "See About This Mac or Windows Settings › System › About." :
      !kit && available.length ? "That edition is missing. Choose the available edition or stop here." :
      !kit ? "No matching kit on this page. Stop here and confirm the computer and build." :
      kit.edition === "desktop" ? "Desktop includes the graphical installer, LXQt and Firefox." :
      "Core uses the terminal installer and starts at the console.";
    byId("product").textContent = kit ?
      (mac ? "Try Parallels Desktop or VMware Fusion." : "Try VMware Workstation or Hyper-V Generation 2.") +
      " Direct testing on this host is still pending." :
      "Select a supported host to see which VM apps to try. These settings are for a fresh test VM.";
    byId("zip-note").textContent = !kit ? "Choose a matching device and edition above." : !supportsDigest ?
      "File checking is unavailable here. Use the terminal commands and the builder’s original values." :
      "Select the original file before extracting it.";
    for (const kind of types) {
      byId(kind + "-file").value = "";
      showState(kind, "");
    }
    display();
  }

  async function compare(kind, file) {
    if (!file || !supportsDigest || byId(kind + "-button").disabled) return;
    const result = checks.compare(kind, file, window.crypto.subtle);
    for (const later of types.slice(types.indexOf(kind))) showState(later, "");
    showState(kind, "Comparing SHA-256 on this device…");
    display();
    const status = await result;
    if (status === "match") {
      showState(kind, kind === "zip" ? "ZIP matches. Extract it to a new folder." : "ISO matches.");
    } else if (status !== "reset") {
      const messages = {
        name: "Wrong filename. Select the exact file shown above. Check the device and edition.",
        size: "The file size differs. Stop and check that the transfer finished.",
        different: "SHA-256 differs. Stop. Obtain the original file from the trusted builder."
      };
      showState(kind, messages[status] || "Comparison unavailable. Use the terminal commands and the builder’s values.", true);
    }
    display();
  }

  host.addEventListener("change", select);
  for (const input of editions) input.addEventListener("change", select);
  byId("reset").addEventListener("click", select);
  for (const kind of types) {
    const picker = byId(kind + "-file");
    byId(kind + "-button").addEventListener("click", () => picker.click());
    picker.addEventListener("change", () => {
      const file = picker.files[0];
      picker.value = "";
      compare(kind, file);
    });
  }
  window.addEventListener("pageshow", select);
  select();
}

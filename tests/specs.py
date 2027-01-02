#!/usr/bin/env python3
"""Measure the native tools with answer-free BlastoSpec plans on both targets."""
import json
import os
from pathlib import Path
import subprocess

import installer_fixture
import installed_metrics_fixture
import host_samples_fixture
import paired_starts_fixture
import qemu_samples_fixture
import reduced_memory_fixture
import core_pressure_fixture
import page_sizes_fixture
import pressure_kvm_fixture
import comparison_fixture
import live_cpu_fixture
import firmware_fixture
import cypress_fixture
import brcm_board_fixture
import firmware_aliases_fixture
import firmware_links_fixture
import guest_display_fixture
import wifi_observation_fixture
import guest_physical_fixture
import guest_pvscsi_fixture
import guest_report_fixture
import guest_vmware_fixture
import guest_window_fixture
import guest_windows_fixture
import guest_audit_fixture
import storage_fixture
import network_fixture
import installed_ethernet_fixture
import online_upgrade_fixture
import firmware_trial_fixture
import tool_upgrade_fixture
import virtual_wifi_fixture
import wifi_lease_fixture
import wifi_sae_fixture
import arm_host
import arm_host_fixture
import arm_dispatch_fixture
import readonly_reports
import common_catalog_fixture
import outage_fixture
import common_fixture
import calculator_fixture
import firefox_restored_fixture
import common_guest_fixture
import mirror_fixture
import efi_fixture
import activation_fixture
import debian_efi_fixture
import owner_fixture
import kernel_fixture
import upstream_fixture
import sudo_update_fixture
import channel_fixture
import stack_fixture
import setup_fixture
import engine_setup_fixture
import app_media_fixture
import feed_fixture
import release_catalog_fixture
import product_release_fixture
import product_matrix_fixture
import metadata_fixture
import service_fixture
import delivery_fixture
import development_fixture
import docker_bundle_fixture
import home_bundle_fixture
import home_setup_fixture
import home_recovery_fixture
import recovery_fixture
import power_update_fixture
import restore_interruption_fixture
from vm_fixture import connection
import container_fixture
import docker_recovery_fixture
import controller_fixture
import early_scsi_fixture
import vm_power_fixture
import desktop_session_fixture
import ethernet_fixture
import branding
import exports
import vhdx_fixture
import export_boot_fixture
import export_identity_fixture
import media_fixture
import manifest_fixture
import clean_fixture
import inventory_fixture
import binary_review_fixture
import version_review_fixture
import package_spdx_fixture
import notice_review_fixture
import common_licenses_fixture
import license_references_fixture
import boot_inputs_fixture
import installer_tools_fixture
import uefi_rebuild_fixture
import installer_files_fixture
import dual_installer_fixture
import source_review_fixture
import source_description_fixture
import source_archive_fixture
import guest_sources_fixture
import cli_inventory_fixture
import rust_notices_fixture
import download_fixture
import signing_fixture
import windows_signing_fixture
import preview_fixture
import preview_network_fixture
import preview_page_fixture
import kernel_inventory_fixture
import installed_drivers_fixture
import portable_fixture
import hyperv_console_fixture
import hyperv_exchange_fixture
import hyperv_serial_fixture
import hyperv_progress_fixture
import hyperv_flush_fixture
import hyperv_prompt_fixture
import hyperv_input_copy_fixture
import hyperv_link_pacing_fixture
import hyperv_link_clock_fixture
import hyperv_link_echo_fixture
import hyperv_link_checks_fixture
import hyperv_link_transfer_fixture
import hyperv_import_fixture
import hyperv_apps_fixture
import hyperv_owner_fixture
import hyperv_owner_call_fixture
import hyperv_reservation_fixture
import hyperv_network_fixture
import hyperv_link_fixture
import hyperv_start_fixture
import hyperv_listing_fixture
import hyperv_checkpoint_fixture
import hyperv_tty_fixture
import hyperv_session_fixture
import hyperv_setup_fixture
import hyperv_setup_products_fixture
import hyperv_setup_restore_fixture
import hyperv_setup_layout_fixture
import hyperv_setup_keys_fixture
import hyperv_restore_keys_fixture
import hyperv_terminal_mode_fixture
import hyperv_pending_fixture
import hyperv_pacing_fixture
import hyperv_setup_disk_fixture
import hyperv_setup_login_fixture
import hyperv_input_fixture
import hyperv_desktop_fixture
import hyperv_install_fixture
import hyperv_local_live_fixture
import hyperv_local_build_fixture
import hyperv_local_fixture
import hyperv_dvd_fixture
import preview_installed_fixture
import preview_host_fixture
import preview_transfer_fixture
import secure_live_fixture
import live_serial_fixture
import live_volume_fixture
import secure_stage_fixture
import secure_install_fixture
import usb_observation_fixture
import removable_fixture
import usb_copy_fixture
import usb_hub_fixture
import secure_usb_fixture
import install_usb_fixture
import gui_wait_fixture
import first_use_fixture
import kvm_fixture
import install_kvm_fixture
import desktop_kvm_fixture
import nested_kvm_fixture
import windows_fixture
import windows_kit_fixture
import windows_live_fixture
import windows_ntfs_fixture
import windows_power_fixture
import reserved_bytes_fixture
import desktop_devices_fixture
import desktop_video_fixture
import desktop_resize_fixture
import desktop_kernel_fixture
import desktop_restore_fixture
import desktop_usb_fixture
import desktop_efi_fixture
import desktop_frame_fixture
import desktop_poweroff_fixture
import browser_fixture
import qualification_fixture
import spec_jobs_fixture
import blastospec_coverage_fixture

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
TARGETS = {
    "amd64": [],
    "arm64": [] if os.uname().machine == "aarch64" else [
        "qemu-aarch64", "-L", os.getenv("QEMU_LD_PREFIX", "/usr/aarch64-linux-gnu")],
}


def execute(*cmd):
    result = subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, timeout=30)
    if result.returncode:
        raise SystemExit(f"{cmd[0]} exited {result.returncode}: {result.stdout.strip()}")
    return result.stdout.strip()


def span(unit, maximum):
    return {"min": 0, "max": maximum, "unit": unit}


def wifi(run, values):
    args = (
        ("present", "absent", "unknown", "radio")[values["device"]],
        ("open", "blocked", "unknown", "disabled")[values["radio"]],
        ("passed", "failed", "untested")[values["scan"]],
        ("verified-usb", "missing", "unknown")[values["firmware"]],
    )
    code = run("adviser", *args).split()[0]
    return ("[absent]", "[switch]", "[unavailable]", "[untested]", "[failed]",
            "[scanned]", "[conflict]", "[firmware]", "[offline]", "[disabled]").index(code)


def vm_host(run, values):
    cpus = ("amd64", "arm64", "unknown")
    args = (cpus[values["host"]], cpus[values["guest"]],
            ("missing", "present", "unknown")[values["emulator"]],
            ("access", "restricted", "missing", "unknown")[values["device"]],
            ("native", "vm", "unknown")[values["inside"]])
    code = run("virtualization", *args).split()[0]
    return ("[unknown]", "[candidate]", "[cross]", "[device]",
            "[nested]", "[restricted]", "[emulator]").index(code)


def engine(run, values):
    args = (("ordinary", "privileged", "unknown")[values["account"]],
            ("restricted", "writable", "missing", "unknown")[values["socket"]],
            ("active", "inactive", "unknown")[values["service"]],
            ("missing", "present")[values["compose"]],
            ("missing", "present")[values["buildx"]])
    code = run("engine", *args).split()[0]
    return ("[restricted]", "[access]", "[unknown]", "[inactive]", "[socket]",
            "[plugins]", "[compose]", "[buildx]").index(code)


def budget(run, values):
    profile = ("core", "desktop")[values["profile"]]
    args = [str(values[key]) for key in ("total", "available", "disk")]
    lines = run("budget", profile, *args).splitlines()
    result = lines[-1].removeprefix("Current sample | ")
    return ("within target", "memory above target", "disk above target",
            "memory and disk above target", "invalid sample").index(result)


def live(run, values):
    args = [str(values[key]) for key in ("total", "available", "disk")]
    lines = run("budget", "live", *args).splitlines()
    if lines == ["Current sample | invalid sample"]:
        return 1
    used = values["total"] - values["available"]
    if lines != [f"Memory {used} KiB | Temporary storage {args[2]} KiB",
                 "Current sample | live session, installed disk use unavailable"]:
        raise ValueError(lines)
    return 0


def target_plan(run, values):
    profile = ("core", "desktop", "cancel", "unsupported")[values["profile"]]
    state = ("unverified", "readonly", "busy", "partitioned", "unknown")[values["state"]]
    message = run("plan-fixture", profile, str(values["size"]), state)
    prefixes = ("Cancelled.", "Choose core,", "Stop. This disk is read-only.",
                "Stop. Another block device depends", "Stop. Existing partitions",
                "Stop. Cannot verify", "Stop. The ", "Capacity check passed. Contents and mount state remain unverified.")
    for index, prefix in enumerate(prefixes):
        if message.startswith(prefix):
            return index
    raise ValueError(message)


def transaction(run, values):
    args = (str(values[key]) for key in ("count", "installed", "archives"))
    return int(run("transaction", *args))


def windows_action(run, v):
    platform = ("windows-uefi-reserved", "unknown")[v["platform"]]
    profile = ("core", "desktop", "unknown")[v["profile"]]
    state = ("reserved", "empty-pair", "occupied", "checkpoint-and-loader", "unknown")[v["state"]]
    reply = ("inspect", "matched", "cancel", "wrong")[v["reply"]]
    result = run("windows-action", platform, profile, str(v["capacity"]), state, reply)
    return ("cancelled", "unsupported-layout", "unsupported-size", "preserve-existing",
            "review-reservation", "require-windows-code", "inspect-both-partitions",
            "install-in-pair", "add-boot-choice", "unknown-state").index(result)


def installer(run, values):
    platform = ("live-virtual-disk", "physical")[values["platform"]]
    profile = ("core", "desktop", "unknown")[values["profile"]]
    state = ("candidate", "zeroed", "occupied", "unknown")[values["state"]]
    reply = ("pending", "matched", "cancel")[values["reply"]]
    result = run("install-action", platform, profile, str(values["size"]), state, reply)
    return ("cancelled", "unsupported-machine", "unknown-profile", "too-small", "too-large",
            "contains-data", "unverified", "confirm-disk", "check-entire-disk", "install-btrfs").index(result)


def checkpoint(run, values):
    layout = ("btrfs-root-v1", "unknown")[values["layout"]]
    packages = ("consistent", "busy", "incomplete")[values["packages"]]
    args = (str(values[key]) for key in ("data", "metadata", "estimate"))
    result = run("snapshot", layout, packages, *args)
    return ("unsupported-layout", "check-packages", "unknown-estimate",
            "low-data", "low-metadata", "create-checkpoint").index(result)


def app_selection(run, values):
    product = ("vibe", "pulse", "bots", "node", "command-center", "core", "unknown")[values["product"]]
    action = ("skip", "link", "install", "unknown", "install-link")[values["choice"]]
    edition = ("core", "desktop", "unknown")[values["edition"]]
    cpu = ("amd64", "arm64", "unknown")[values["cpu"]]
    bundle = ("absent", "amd64", "arm64", "unknown")[values["bundle"]]
    url = "#command-center" if product == "command-center" else product + "/"
    actual = run("app-choice", product, action, edition, cpu, bundle)
    return ("skip", "https://blasto.dev/" + url, product + "-desktop", "unknown-product",
            "desktop-required", "unknown-cpu", "unknown-action", "no-package",
            "wrong-package-cpu", None, None, "stack-installer").index(actual)


def stack_action(run, values):
    step = ("setup", "services", "clients", "signup", "development")[values["step"]]
    verified = ("missing", "verified", "wrong-cpu")[values["core"]]
    login = ("preview", "review", "owner")[values["login"]]
    consent = ("none", "full-stack", "completed", "unknown", "allow-dev")[values["consent"]]
    result = run("stack-action", step, str(values["count"]), verified, login, consent)
    return ("offline", "core-required", "review-stack", "owner-required", "download-stack",
            "keep-pending", "run-installer", "download-clients", "invalid-selection", "unknown-action",
            "allow-development").index(result)


def download(run, values):
    product = ("parallels", "installer", "utm", "qemu", "fusion", "workstation",
               "hyper-v", "virtualbox", "docker", "unknown")[values["product"]]
    cpu = ("amd64", "arm64", "unknown")[values["cpu"]]
    edition = ("core", "desktop", "cli", "unknown")[values["edition"]]
    name = run("download", product, cpu, edition)
    choices = [f"blasto-{edition}-{cpu}.{extension}" for extension in ("iso", "qcow2", "vmdk", "vhdx", "vdi")]
    choices.extend((f"blasto-cli-{cpu}.docker.tar", "cli-only", "unplanned-platform",
                    "unknown-architecture", "unknown-product", "unknown-edition"))
    return choices.index(name)


# Keep executable selection and the accepted ranges independent of the spec data.
MIB = span("mib", 4294967295)
KIB = span("kib", 4294967295)
RUNNERS = {
    "install-secure-boot": ("os.install.secure-boot.v1", {
        "scenario": span("efi-install-case", 63),
    }, span("efi-install-result", 1), lambda run, v: run("efi-install", v["scenario"])),
    "install-enrolled-session": ("os.install.enrolled-session.v1", {
        "scenario": span("efi-session-case", 11),
    }, span("efi-session-result", 1), lambda run, v: run("efi-session", v["scenario"])),
    "install-enrolled-media": ("os.install.enrolled-media.v1", {
        "scenario": span("efi-archive-case", 42),
    }, span("efi-archive-result", 1), lambda run, v: run("efi-archive", v["scenario"])),
    "install-debian-efi": ("os.install.debian-efi.v1", {
        "scenario": span("debian-efi-case", 58),
    }, span("debian-efi-result", 1), lambda run, v: run("debian-efi", v["scenario"])),
    "install-activation": ("os.install.activation.v1", {
        "scenario": span("activation-case", 40),
    }, span("activation-result", 5), lambda run, v: run("activation", v["scenario"])),
    "efi-recovery": ("os.recovery.efi.v1", {
        "scenario": span("efi-case", 31),
    }, span("efi-result", 12), lambda run, v: run("efi-recovery", v["scenario"])),
    "kernel-menu": ("os.kernel.menu.v1", {
        "scenario": span("menu-case", 22),
    }, span("menu-state", 4), lambda run, v: run("kernel-menu", v["scenario"])),
    "account-local": ("os.account.local.v1", {
        "scenario": span("account-case", 22),
    }, span("account-state", 2), lambda run, v: run("owner", v["scenario"])),
    "install-guest-window": ("os.install.guest-window.v1", {
        "scenario": span("guest-window-case", 36),
    }, span("guest-window-heading", 11), lambda run, v: run("guest-window", v["scenario"])),
    "install-guest-windows": ("os.install.guest-windows.v1", {
        "scenario": span("guest-windows-case", 39),
    }, span("guest-windows-result", 16), lambda run, v: run("guest-windows", v["scenario"])),
    "install-pvscsi": ("os.install.pvscsi.v1", {
        "scenario": span("guest-pvscsi-case", 41),
    }, span("guest-pvscsi-result", 12), lambda run, v: run("guest-pvscsi", v["scenario"])),
    "install-radio-bindings": ("os.install.radio-bindings.v1", {
        "radio": span("radio-tree", 14), "variant": span("binding-variant", 2),
    }, span("radio-label", 13), lambda run, v: run("radio-bindings", v["radio"], v["variant"])),
    "install-physical-drivers": ("os.install.physical-drivers.v1", {
        "scenario": span("physical-tree", 55),
    }, span("bound-drivers", 24), lambda run, v: run("physical-drivers", v["scenario"])),
    "install-guest-display": ("os.install.guest-display.v1", {
        "scenario": span("display-tree", 23),
    }, span("display-observation", 3), lambda run, v: run("guest-display", v["scenario"])),
    "install-vmware-nvme": ("os.install.vmware-nvme.v1", {
        "scenario": span("vmware-nvme-case", 55),
    }, span("vmware-nvme-result", 9), lambda run, v: run("guest-vmware", v["scenario"])),
    "install-guest-model": ("os.install.guest-model.v1", {
        "scenario": span("guest-model-case", 35),
    }, span("guest-model-result", 16), lambda run, v: run("guest-model", v["scenario"])),
    "install-guest-check": ("os.install.guest-check.v1", {
        "scenario": span("vm-observation", 63),
    }, span("vm-advice", 16), lambda run, v: run("guest-check-fixture", v["scenario"])),
    "apps-development": ("os.apps.development.v1", {
        "scenario": span("development-case", 59),
    }, span("development-result", 13), lambda run, v: run("development", v["scenario"])),
    "apps-stack-action": ("os.apps.stack-action.v1", {
        "step": span("stack-step", 4), "count": span("selected-products", 7),
        "core": span("stack-verification", 2), "login": span("stack-login", 2),
        "consent": span("stack-consent", 4),
    }, span("stack-action", 10), stack_action),
    "apps-setup-download": ("os.apps.setup-download.v1", {
        "scenario": span("setup-download-case", 48),
    }, span("setup-download-result", 9), lambda run, v: run("setup-download", v["scenario"])),
    "apps-services": ("os.apps.services.v1", {
        "scenario": span("services-case", 51),
    }, span("services-result", 12), lambda run, v: run("services", v["scenario"])),
    "apps-saved-result": ("os.apps.saved-result.v1", {
        "scenario": span("saved-result-case", 19),
    }, span("services-result", 22), lambda run, v: run("services", 52 + v["scenario"])),
    "apps-metadata": ("os.apps.metadata.v1", {
        "scenario": span("product-metadata-case", 29),
    }, span("product-metadata-result", 5), lambda run, v: run("product-metadata", v["scenario"])),
    "apps-release-catalog": ("os.apps.release-catalog.v1", {
        "scenario": span("release-catalog-case", 63),
    }, span("matched-products", 6), lambda run, v: run("release-catalog", v["scenario"])),
    "apps-release": ("os.apps.release.v1", {
        "scenario": span("product-release-case", 63),
    }, span("product-release-result", 1), lambda run, v: run("product-release", v["scenario"])),
    "apps-product-matrix": ("os.apps.product-matrix.v1", {
        "scenario": span("matrix-case", 30),
    }, span("matrix-checks", 32), lambda run, v: run("product-matrix", v["scenario"])),
    "apps-feed": ("os.apps.feed.v1", {
        "scenario": span("product-feed-case", 41),
    }, span("product-feed-result", 1), lambda run, v: run("product-feed", v["scenario"])),
    "apps-transfer": ("os.apps.transfer.v1", {
        "scenario": span("product-transfer-case", 26),
    }, span("product-transfer-result", 4), lambda run, v: run("product-feed", v["scenario"] + 42)),
    "apps-media": ("os.apps.media.v1", {
        "scenario": span("app-media-case", 36),
    }, span("app-media-result", 1), lambda run, v: run("app-media", v["scenario"])),
    "apps-qualification": ("os.apps.qualification.v1", {
        "scenario": span("qualification-case", 28),
    }, span("qualification-result", 4), lambda run, v: run("qualification", v["scenario"])),
    "apps-browser": ("os.apps.browser.v1", {
        "scenario": span("browser-case", 29),
    }, span("browser-check", 1), lambda run, v: run("apps-browser", v["scenario"])),
    "apps-setup": ("os.apps.setup.v1", {
        "scenario": span("setup-case", 42),
    }, span("setup-result", 10), lambda run, v: run("setup", v["scenario"])),
    "recovery-encrypted-home": ("os.recovery.encrypted-home.v1", {
        "scenario": span("protected-case", 45),
    }, span("protected-outcome", 5), lambda run, v: home_recovery_fixture.exercise(v["scenario"])),
    "recovery-restore-interruption": ("os.recovery.restore-interruption.v1", {
        "scenario": span("restore-cut-case", 41),
    }, span("restore-cut-result", 2), lambda run, v: run("restore-interruption", v["scenario"])),
    "recovery-update-interruption": ("os.recovery.update-interruption.v1", {
        "scenario": span("power-case", 30),
    }, span("power-result", 2), lambda run, v: power_update_fixture.exercise(v["scenario"])),
    "recovery-restore": ("os.recovery.restore.v1", {
        "scenario": span("recovery-case", 10),
    }, span("recovery-outcome", 6), lambda run, v: run("restore", v["scenario"])),
    "vm-export-shutdown": ("os.vm.export-shutdown.v1", {
        "scenario": span("export-shutdown-case", 9),
    }, span("export-shutdown-result", 1), lambda run, v: run("export-shutdown", v["scenario"])),
    "vm-export-identity": ("os.vm.export-identity.v1", {
        "scenario": span("export-identity-case", 63),
    }, span("export-identity-result", 1), lambda run, v: run("export-identity", v["scenario"])),
    "vm-export-boot": ("os.vm.export-boot.v1", {
        "scenario": span("export-boot-case", 27),
    }, span("export-boot-result", 2), lambda run, v: run("export-boot", v["scenario"])),
    "release-export": ("os.release.export.v1", {
        "scenario": span("export-case", 11),
    }, span("export-result", 8), lambda run, v: run("export", v["scenario"])),
    "updates-channel": ("os.updates.channel.v1", {
        "scenario": span("channel-case", 23),
    }, span("channel-result", 1), lambda run, v: run("channel", v["scenario"])),
    "upstream-sudo": ("os.upstream.sudo.v1", {
        "scenario": span("sudo-case", 58),
    }, span("sudo-result", 4), lambda run, v: run("sudo-update", v["scenario"])),
    "upstream-inputs": ("os.upstream.inputs.v1", {
        "scenario": span("input-case", 16),
    }, span("input-result", 1), lambda run, v: run("inputs", v["scenario"])),
    "debian-mirror": ("os.vm.debian-mirror.v1", {
        "scenario": span("mirror-case", 27),
    }, span("mirror-response", 4), lambda run, v: run("debian-mirror", v["scenario"])),
    "install-firmware-kit": ("os.install.firmware-kit.v1", {
        "scenario": span("firmware-kit-case", 63),
    }, span("firmware-kit-result", 1), lambda run, v: run("firmware-kit", v["scenario"])),
    "tool-upgrade": ("os.install.tool-upgrade.v1", {
        "scenario": span("tool-upgrade-case", 53),
    }, span("tool-upgrade-result", 1), lambda run, v: run("tool-upgrade", v["scenario"])),
    "online-upgrade": ("os.vm.online-upgrade.v1", {
        "scenario": span("online-upgrade-case", 29),
    }, span("online-upgrade-result", 1), lambda run, v: run("online-upgrade", v["scenario"])),
    "tools-read-only": ("os.tools.read-only.v1", {
        "scenario": span("read-only-case", 11),
    }, span("read-only-report", 4), lambda run, v: readonly_reports.exercise(run, v["scenario"])),
    "native-execution": ("os.build.native-execution.v1", {
        "scenario": span("launch-case", 10),
    }, span("launch-result", 1), lambda run, v: run("native-execution", v["scenario"])),
    "arm-dispatch": ("os.build.arm-dispatch.v1", {
        "event": span("dispatch-event", 2), "ref": span("dispatch-ref", 3),
        "cpu": span("dispatch-cpu", 1), "mode": span("dispatch-mode", 7),
    }, span("dispatch-route", 8), lambda run, v: run(
        "arm-dispatch", v["event"], v["ref"], v["cpu"], v["mode"])),
    "windows-arm-dispatch": ("os.build.windows-arm-dispatch.v1", {
        "event": span("dispatch-event", 2), "ref": span("dispatch-ref", 3),
        "cpu": span("dispatch-cpu", 1), "mode": span("dispatch-mode", 8),
    }, span("windows-arm-job", 1), lambda run, v: run(
        "windows-arm-dispatch", v["event"], v["ref"], v["cpu"], v["mode"])),
    "pages-dispatch": ("os.build.pages-dispatch.v1", {
        "event": span("dispatch-event", 2), "ref": span("dispatch-ref", 3),
        "cpu": span("dispatch-cpu", 1),
    }, span("dispatch-route", 10), lambda run, v: run("pages-dispatch", v["event"], v["ref"], v["cpu"])),
    "arm-kvm-hosts": ("os.build.arm-kvm-hosts.v1", {
        "event": span("dispatch-event", 2), "ref": span("dispatch-ref", 3),
        "cpu": span("dispatch-cpu", 1),
    }, span("dispatch-route", 9), lambda run, v: run("arm-kvm-hosts", v["event"], v["ref"], v["cpu"])),
    "native-arm": ("os.build.native-arm.v1", {
        "scenario": span("native-arm-case", 58),
    }, span("native-arm-result", 1), lambda run, v: run("native-arm", v["scenario"])),
    "wifi-sae": ("os.vm.wifi-sae.v1", {
        "scenario": span("wifi-sae-case", 47),
    }, span("wifi-sae-result", 1), lambda run, v: run("wifi-sae", v["scenario"])),
    "wifi-lease": ("os.vm.wifi-lease.v1", {
        "scenario": span("wifi-lease-case", 61),
    }, span("wifi-lease-result", 1), lambda run, v: run("wifi-lease", v["scenario"])),
    "virtual-wifi": ("os.vm.virtual-wifi.v1", {
        "scenario": span("wifi-case", 51),
    }, span("wifi-result", 1), lambda run, v: run("virtual-wifi", v["scenario"])),
    "product-outage": ("os.vm.product-outage.v1", {
        "scenario": span("outage-case", 19),
    }, span("outage-result", 2), lambda run, v: run("product-outage", v["scenario"])),
    "installed-ethernet": ("os.vm.installed-ethernet.v1", {
        "scenario": span("adapter-case", 53),
    }, span("adapter-result", 3), lambda run, v: run("installed-ethernet", v["scenario"])),
    "installed-network": ("os.vm.installed-network.v1", {
        "scenario": span("network-case", 47),
    }, span("network-mode", 4), lambda run, v: run("installed-network", v["scenario"])),
    "vm-connection": ("os.vm.connection.v1", {
        "mode": span("boot-mode", 3), "disk": span("disk-entry", 2),
    }, span("connection", 3), lambda run, v: run("vm", v["mode"], v["disk"])),
    "container-archive": ("os.container.archive.v1", {
        "scenario": span("oci-scenario", 5),
    }, span("archive-judgment", 4), lambda run, v: run("container", v["scenario"])),
    "install-layout": ("os.install.layout.v1", {
        "width": span("logical-pixels", 65535), "height": span("logical-pixels", 65535),
    }, span("layout", 3), lambda run, v: installer_fixture.display(v["width"], v["height"])),
    "install-storage": ("os.vm.install-storage.v1", {
        "scenario": span("storage-case", 41),
    }, span("storage-mode", 4), lambda run, v: run("storage", v["scenario"])),
    "install-scan": ("os.install.scan.v1", {
        "scenario": span("disk-scan-case", 41),
    }, span("disk-scan-result", 3), lambda run, v: installer_fixture.scan(v["scenario"])),
    "install-guard": ("os.install.guard.v1", {
        "scenario": span("guard-case", 61),
    }, span("guard-result", 1), lambda run, v: run("guard", v["scenario"])),
    "install-action": ("os.install.action.v1", {
        "platform": span("platform", 1), "profile": span("profile", 2), "size": MIB,
        "state": span("disk-state", 3), "reply": span("reply", 2),
    }, span("disk-decision", 9), installer),
    "install-target": ("os.install.target.v1", {
        "profile": span("profile", 3), "size": span("mib", 4294967295), "state": span("disk-state", 4),
    }, span("plan", 7), target_plan),
    "live-clean": ("os.live.clean.v1", {
        "scenario": span("clean-case", 63),
    }, span("clean-result", 1), lambda run, v: run("clean", v["scenario"])),
    "desktop-session": ("os.desktop.session.v1", {
        "scenario": span("desktop-login-case", 11),
    }, span("desktop-login-result", 2), lambda run, v: run("desktop-session", v["scenario"])),
    "desktop-vm-power": ("os.desktop.vm-power.v1", {
        "scenario": span("vm-power-case", 25),
    }, span("vm-power-defaults", 1), lambda run, v: run("vm-power", v["scenario"])),
    "live-source": ("os.live.source.v1", {
        "scenario": span("source-case", 10),
    }, span("source-result", 1), lambda run, v: run("source", v["scenario"])),
    "live-boot": ("os.live.boot.v1", {
        "scenario": span("live-case", 8),
    }, span("live-result", 4), lambda run, v: run("media", v["scenario"])),
    "recovery-transaction": ("os.recovery.transaction.v1", {
        "count": span("packages", 4294967295), "installed": KIB, "archives": KIB,
    }, MIB, transaction),
    "recovery-checkpoint": ("os.recovery.checkpoint.v1", {
        "layout": span("layout", 1), "packages": span("packages", 2),
        "data": MIB, "metadata": MIB, "estimate": MIB,
    }, span("checkpoint", 5), checkpoint),
    "resources-live": ("os.resources.live.v1", {
        "total": KIB, "available": KIB, "disk": KIB,
    }, span("live-status", 1), live),
    "vm-desktop-poweroff": ("os.vm.desktop-poweroff.v1", {
        "scenario": span("desktop-poweroff-case", 27),
    }, span("desktop-poweroff-result", 1), lambda run, v: run("desktop-poweroff", v["scenario"])),
    "vm-desktop-frame": ("os.vm.desktop-frame.v1", {
        "scenario": span("desktop-frame-case", 22),
    }, span("desktop-frame-result", 2), lambda run, v: run("desktop-frame", v["scenario"])),
    "desktop-branding": ("os.desktop.branding.v1", {
        "scenario": span("artwork-case", 5),
    }, span("artwork-status", 1), lambda run, v: run("artwork", v["scenario"])),
    "hardware-ath9k": ("os.hardware.ath9k.v1", {
        "scenario": span("ath9k-case", 24),
    }, span("firmware-action", 5), lambda run, v: run("firmware", 57 + v["scenario"])),
    "hardware-aliases": ("os.hardware.aliases.v1", {
        "scenario": span("firmware-alias-case", 63),
    }, span("firmware-action", 5), lambda run, v: run("firmware-alias", v["scenario"])),
    "hardware-links-iwlwifi": ("os.hardware.links-iwlwifi.v1", {
        "scenario": span("links-iwlwifi-case", 63),
    }, span("firmware-action", 5), lambda run, v: run("links-pair", "iwlwifi", v["scenario"])),
    "hardware-links-atheros": ("os.hardware.links-atheros.v1", {
        "scenario": span("links-atheros-case", 49),
    }, span("firmware-action", 5), lambda run, v: run("links-pair", "atheros", v["scenario"])),
    "hardware-links-brcm80211": ("os.hardware.links-brcm80211.v1", {
        "scenario": span("links-brcm80211-case", 2),
    }, span("firmware-action", 5), lambda run, v: run("links-pair", "brcm80211", v["scenario"])),
    "hardware-links-mediatek": ("os.hardware.links-mediatek.v1", {
        "scenario": span("links-mediatek-case", 12),
    }, span("firmware-action", 5), lambda run, v: run("links-pair", "mediatek", v["scenario"])),
    "hardware-links-realtek": ("os.hardware.links-realtek.v1", {
        "scenario": span("links-realtek-case", 16),
    }, span("firmware-action", 5), lambda run, v: run("links-pair", "realtek", v["scenario"])),
    "hardware-links-checks": ("os.hardware.links-checks.v1", {
        "scenario": span("links-checks-case", 36),
    }, span("firmware-action", 5), lambda run, v: run("links-pair", "checks", v["scenario"])),
    "hardware-links-policy": ("os.hardware.links-policy.v1", {
        "scenario": span("links-policy-case", 29),
    }, span("firmware-action", 5), lambda run, v: run("links-pair", "policy", v["scenario"])),
    "hardware-brcm-board": ("os.hardware.brcm-board.v1", {
        "scenario": span("brcm-board-case", 47),
    }, span("firmware-action", 5), lambda run, v: run("brcm-board", v["scenario"])),
    "hardware-cypress": ("os.hardware.cypress.v1", {
        "scenario": span("cypress-case", 63),
    }, span("firmware-action", 5), lambda run, v: run("cypress", v["scenario"])),
    "hardware-firmware": ("os.hardware.firmware.v1", {
        "scenario": span("firmware-case", 56),
    }, span("firmware-action", 5), lambda run, v: run("firmware", v["scenario"])),
    "hardware-wifi-observation": ("os.hardware.wifi-observation.v1", {
        "scenario": span("observation-case", 63),
    }, span("observation-result", 13), lambda run, v: run("wifi-observation", v["scenario"])),
    "hardware-wifi": ("os.hardware.wifi.v1", {
        "device": span("device-state", 3), "radio": span("radio-state", 3),
        "scan": span("scan-state", 2), "firmware": span("firmware-state", 2),
    }, span("advice", 9), wifi),
    "apps-bundle": ("os.apps.bundle.v1", {
        "scenario": span("bundle-case", 14),
    }, span("bundle-result", 1), lambda run, v: run("bundle", v["scenario"])),
    "apps-common-guide": ("os.apps.common-guide.v1", {
        "scenario": span("app-guide-case", 39),
    }, span("app-guide-result", 21), lambda run, v: run("common", "guide", v["scenario"])),
    "apps-common-debian": ("os.apps.common-debian.v1", {
        "scenario": span("app-debian-case", 39),
    }, span("app-debian-result", 24), lambda run, v: run("common", "debian", v["scenario"])),
    "apps-common-shortcuts": ("os.apps.common-shortcuts.v1", {
        "scenario": span("app-shortcuts-case", 28),
    }, span("app-shortcuts-result", 1), lambda run, v: run("common", "shortcuts", v["scenario"])),
    "apps-calculator-vm": ("os.apps.calculator-vm.v1", {
        "scenario": span("calculator-vm-case", 63),
    }, span("calculator-vm-check", 1), lambda run, v: run("calculator-vm", v["scenario"])),
    "apps-browser-session": ("os.apps.browser-session.v1", {
        "scenario": span("browser-session-case", 36),
    }, span("browser-session-check", 1), lambda run, v: run("browser-session", v["scenario"])),
    "apps-restored-browser": ("os.apps.restored-browser.v1", {
        "scenario": span("restored-browser-case", 42),
    }, span("restored-browser-check", 1), lambda run, v: run("restored-browser", v["scenario"])),
    "apps-common-vm": ("os.apps.common-vm.v1", {
        "scenario": span("common-vm-case", 44),
    }, span("common-vm-result", 23), lambda run, v: run("common-vm", v["scenario"])),
    "apps-common-catalog": ("os.apps.common-catalog.v1", {
        "edition": span("common-edition", 2), "app": span("common-id", 26),
    }, span("common-offer", 21), common_catalog_fixture.measure),
    "apps-selection": ("os.apps.selection.v1", {
        "product": span("app", 6), "choice": span("app-choice", 4),
        "edition": span("edition", 2), "cpu": span("cpu", 2), "bundle": span("package-cpu", 3),
    }, span("app-action", 11), app_selection),
    "release-download": ("os.release.download.v1", {
        "product": span("product", 9), "cpu": span("cpu", 2), "edition": span("edition", 3),
    }, span("artifact", 10), download),
    "vm-ethernet": ("os.vm.ethernet.v1", {
        "scenario": span("ethernet-case", 20),
    }, span("ethernet-check", 2), lambda run, v: run("ethernet", v["scenario"])),
    "live-scsi": ("os.live.scsi.v1", {
        "scenario": span("early-scsi-case", 45),
    }, span("early-scsi-result", 1), lambda run, v: run("early-scsi", v["scenario"])),
    "vm-controllers": ("os.vm.controllers.v1", {
        "scenario": span("controller-case", 32),
    }, span("controller-result", 2), lambda run, v: run("controllers", v["scenario"])),
    "vm-manifest": ("os.vm.manifest.v1", {
        "scenario": span("manifest-case", 38),
    }, span("manifest-result", 1), lambda run, v: run("manifest", v["scenario"])),
    "vm-host": ("os.vm.host.v1", {
        "host": span("cpu", 2), "guest": span("cpu", 2),
        "emulator": span("emulator", 2), "device": span("kvm-access", 3),
        "inside": span("environment", 2),
    }, span("host-advice", 6), vm_host),
    "docker-recovery": ("os.docker.recovery.v1", {
        "scenario": span("docker-recovery-case", 18),
    }, span("docker-recovery-result", 1), lambda run, v: run("docker-recovery", v["scenario"])),
    "install-encrypted-home": ("os.install.encrypted-home.v1", {
        "scenario": span("home-case", 48),
    }, span("home-result", 4), lambda run, v: run("encrypted-home", v["scenario"])),
    "install-home-packages": ("os.install.home-packages.v1", {
        "scenario": span("home-package-case", 24),
    }, span("home-package-result", 1), lambda run, v: run("home-packages", v["scenario"])),
    "docker-packages": ("os.docker.packages.v1", {
        "scenario": span("docker-package-case", 23),
    }, span("docker-package-set", 3), lambda run, v: run("docker-packages", v["scenario"])),
    "docker-setup": ("os.docker.setup.v1", {
        "scenario": span("engine-setup-case", 41),
    }, span("engine-setup-state", 3), lambda run, v: run("engine-setup", v["scenario"])),
    "docker-preview": ("os.docker.preview.v1", {
        "account": span("account-access", 2), "socket": span("socket-access", 3),
        "service": span("daemon-state", 2), "compose": span("availability", 1),
        "buildx": span("availability", 1),
    }, span("docker-report", 7), engine),
    "preview-hosts": ("os.build.preview-hosts.v1", {
        "event": span("transfer-event", 2), "ref": span("transfer-ref", 3),
        "cpu": span("transfer-cpu", 1), "mode": span("transfer-mode", 8),
        "selection": span("transfer-selection", 2),
    }, span("transfer-hosts", 3), lambda run, v: preview_transfer_fixture.route(**v)),
    "live-hyperv-serial": ("os.live.hyperv-serial.v1", {
        "scenario": span("hyperv-serial-case", 63),
    }, span("hyperv-serial-result", 1), lambda run, v: run("hyperv-serial", v["scenario"])),
    "live-hyperv-progress": ("os.live.hyperv-progress.v1", {
        "scenario": span("hyperv-progress-case", 63),
    }, span("hyperv-progress-result", 1), lambda run, v: run("hyperv-progress", v["scenario"])),
    "live-hyperv-flush": ("os.live.hyperv-flush.v1", {
        "scenario": span("hyperv-flush-case", 22),
    }, span("hyperv-flush-result", 1), lambda run, v: run("hyperv-flush", v["scenario"])),
    "live-hyperv-prompt": ("os.live.hyperv-prompt.v1", {
        "scenario": span("hyperv-prompt-case", 57),
    }, span("hyperv-prompt-result", 1), lambda run, v: run("hyperv-prompt", v["scenario"])),
    "live-hyperv-input-login": ("os.live.hyperv-input-login.v1", {
        "scenario": span("hyperv-input-login-case", 37),
    }, span("hyperv-input-login-result", 1), lambda run, v: run("hyperv-input-login", v["scenario"])),
    "live-hyperv-input-copy": ("os.live.hyperv-input-copy.v1", {
        "scenario": span("hyperv-input-copy-case", 51),
    }, span("hyperv-input-copy-result", 1), lambda run, v: run("hyperv-input-copy", v["scenario"])),
    "live-hyperv-input-window": ("os.live.hyperv-input-window.v1", {
        "scenario": span("hyperv-input-window-case", 42),
    }, span("hyperv-input-window-result", 1), lambda run, v: run("hyperv-input-window", v["scenario"])),
    "live-hyperv-link-pacing": ("os.live.hyperv-link-pacing.v1", {
        "scenario": span("hyperv-link-pacing-case", 39),
    }, span("hyperv-link-pacing-result", 1), lambda run, v: run("hyperv-link-pacing", v["scenario"])),
    "live-hyperv-link-clock": ("os.live.hyperv-link-clock.v1", {
        "scenario": span("hyperv-link-clock-case", 39),
    }, span("hyperv-link-clock-result", 1), lambda run, v: run("hyperv-link-clock", v["scenario"])),
    "live-hyperv-link-echo": ("os.live.hyperv-link-echo.v1", {
        "scenario": span("hyperv-link-echo-case", 39),
    }, span("hyperv-link-echo-result", 1), lambda run, v: run("hyperv-link-echo", v["scenario"])),
    "live-hyperv-link-checks": ("os.live.hyperv-link-checks.v1", {
        "scenario": span("hyperv-link-checks-case", 59),
    }, span("hyperv-link-checks-result", 1), lambda run, v: run("hyperv-link-checks", v["scenario"])),
    "live-hyperv-link-transfer": ("os.live.hyperv-link-transfer.v1", {
        "scenario": span("hyperv-link-transfer-case", 55),
    }, span("hyperv-link-transfer-result", 1), lambda run, v: run("hyperv-link-transfer", v["scenario"])),
    "live-hyperv-replies": ("os.live.hyperv-replies.v1", {
        "scenario": span("hyperv-reply-case", 42),
    }, span("hyperv-reply-result", 1), lambda run, v: run("hyperv-replies", v["scenario"])),
    "live-hyperv-service-host": ("os.live.hyperv-service-host.v1", {
        "scenario": span("hyperv-service-host-case", 31),
    }, span("hyperv-service-host-result", 1), lambda run, v: run("hyperv-service-host", v["scenario"])),
    "build-hyperv-export": ("os.build.hyperv-export.v1", {
        "scenario": span("hyperv-export-case", 55),
    }, span("hyperv-export-result", 1), lambda run, v: run("hyperv-export", v["scenario"])),
    "live-hyperv-import": ("os.live.hyperv-import.v1", {
        "scenario": span("hyperv-import-case", 50),
    }, span("hyperv-import-result", 1), lambda run, v: run("hyperv-import", v["scenario"])),
    "live-app-disc": ("os.live.app-disc.v1", {
        "scenario": span("app-disc-case", 18),
    }, span("app-disc-result", 1), lambda run, v: run("app-disc", v["scenario"])),
    "live-hyperv-app": ("os.live.hyperv-app.v1", {
        "scenario": span("hyperv-app-case", 48),
    }, span("hyperv-app-result", 1), lambda run, v: run("hyperv-app", v["scenario"])),
    "build-hyperv-app": ("os.build.hyperv-app.v1", {
        "scenario": span("hyperv-app-trial-case", 39),
    }, span("hyperv-app-trial-result", 1), lambda run, v: run("hyperv-app-trial", v["scenario"])),
    "live-hyperv-owner-call": ("os.live.hyperv-owner-call.v1", {
        "scenario": span("hyperv-owner-call-case", 47),
    }, span("hyperv-owner-call-result", 2), lambda run, v: run("hyperv-owner-call", v["scenario"])),
    "live-hyperv-owner-stop": ("os.live.hyperv-owner-stop.v1", {
        "scenario": span("hyperv-owner-stop-case", 63),
    }, span("hyperv-owner-stop-code", 18), lambda run, v: run("hyperv-owner-stop", v["scenario"])),
    "live-hyperv-owner": ("os.live.hyperv-owner.v1", {
        "scenario": span("hyperv-owner-case", 63),
    }, span("hyperv-owner-result", 1), lambda run, v: run("hyperv-owner", v["scenario"])),
    "live-hyperv-attach-keys": ("os.live.hyperv-attach-keys.v1", {
        "scenario": span("hyperv-attach-keys-case", 63),
    }, span("hyperv-attach-keys-result", 1), lambda run, v: run("hyperv-attach-keys", v["scenario"])),
    "live-hyperv-attach": ("os.live.hyperv-attach.v1", {
        "scenario": span("hyperv-attach-case", 47),
    }, span("hyperv-attach-result", 1), lambda run, v: run("hyperv-attach", v["scenario"])),
    "live-hyperv-reservation": ("os.live.hyperv-reservation.v1", {
        "scenario": span("hyperv-reservation-case", 63),
    }, span("hyperv-reservation-result", 1), lambda run, v: run("hyperv-reservation", v["scenario"])),
    "windows-reserved-identity": ("os.windows.reserved-identity.v1", {
        "scenario": span("reserved-identity-case", 10),
    }, span("reserved-identity-result", 1), lambda run, v: run("reserved-identity", v["scenario"])),
    "live-hyperv-network": ("os.live.hyperv-network.v1", {
        "scenario": span("hyperv-network-case", 63),
    }, span("hyperv-network-result", 1), lambda run, v: run("hyperv-network", v["scenario"])),
    "live-hyperv-link": ("os.live.hyperv-link.v1", {
        "scenario": span("hyperv-link-case", 63),
    }, span("hyperv-link-result", 1), lambda run, v: run("hyperv-link", v["scenario"])),
    "live-hyperv-setup-restore": ("os.live.hyperv-setup-restore.v1", {
        "scenario": span("hyperv-setup-restore-case", 63),
    }, span("hyperv-setup-restore-result", 1), lambda run, v: run("hyperv-setup-restore", v["scenario"])),
    "live-hyperv-setup-layout": ("os.live.hyperv-setup-layout.v1", {
        "scenario": span("hyperv-setup-layout-case", 39),
    }, span("hyperv-setup-layout-result", 1), lambda run, v: run("hyperv-setup-layout", v["scenario"])),
    "live-hyperv-setup-keys": ("os.live.hyperv-setup-keys.v1", {
        "scenario": span("hyperv-setup-keys-case", 55),
    }, span("hyperv-setup-keys-result", 1), lambda run, v: run("hyperv-setup-keys", v["scenario"])),
    "live-hyperv-restore-keys": ("os.live.hyperv-restore-keys.v1", {
        "scenario": span("hyperv-restore-keys-case", 53),
    }, span("hyperv-restore-keys-result", 1), lambda run, v: run("hyperv-restore-keys", v["scenario"])),
    "live-hyperv-terminal-mode": ("os.live.hyperv-terminal-mode.v1", {
        "scenario": span("hyperv-terminal-mode-case", 63),
    }, span("hyperv-terminal-mode-result", 1), lambda run, v: run("hyperv-terminal-mode", v["scenario"])),
    "live-hyperv-pending": ("os.live.hyperv-pending.v1", {
        "scenario": span("hyperv-pending-case", 35),
    }, span("hyperv-pending-result", 1), lambda run, v: run("hyperv-pending", v["scenario"])),
    "live-hyperv-pacing": ("os.live.hyperv-pacing.v1", {
        "scenario": span("hyperv-pacing-case", 55),
    }, span("milliseconds", 100), lambda run, v: run("hyperv-pacing", v["scenario"])),
    "live-hyperv-setup-disk": ("os.live.hyperv-setup-disk.v1", {
        "scenario": span("hyperv-setup-disk-case", 59),
    }, span("hyperv-setup-disk-result", 1), lambda run, v: run("hyperv-setup-disk", v["scenario"])),
    "live-hyperv-setup-login": ("os.live.hyperv-setup-login.v1", {
        "scenario": span("hyperv-setup-login-case", 35),
    }, span("hyperv-setup-login-result", 1), lambda run, v: run("hyperv-setup-login", v["scenario"])),
    "live-hyperv-startup": ("os.live.hyperv-startup.v1", {
        "scenario": span("hyperv-startup-case", 63),
    }, span("hyperv-startup-result", 1), lambda run, v: run("hyperv-startup", v["scenario"])),
    "live-hyperv-listing-start": ("os.live.hyperv-listing-start.v1", {
        "scenario": span("hyperv-listing-start-case", 63),
    }, span("hyperv-listing-start-result", 1), lambda run, v: run("hyperv-listing-start", v["scenario"])),
    "live-hyperv-listing": ("os.live.hyperv-listing.v1", {
        "scenario": span("hyperv-listing-case", 63),
    }, span("hyperv-listing-result", 1), lambda run, v: run("hyperv-listing", v["scenario"])),
    "live-hyperv-checkpoint": ("os.live.hyperv-checkpoint.v1", {
        "scenario": span("hyperv-checkpoint-case", 63),
    }, span("hyperv-checkpoint-result", 1), lambda run, v: run("hyperv-checkpoint", v["scenario"])),
    "live-hyperv-tty": ("os.live.hyperv-tty.v1", {
        "scenario": span("hyperv-tty-case", 63),
    }, span("hyperv-tty-result", 1), lambda run, v: run("hyperv-tty", v["scenario"])),
    "live-hyperv-shortcut": ("os.live.hyperv-shortcut.v1", {
        "scenario": span("hyperv-shortcut-case", 21),
    }, span("hyperv-shortcut-result", 1), lambda run, v: run("hyperv-shortcut", v["scenario"])),
    "live-hyperv-session": ("os.live.hyperv-session.v1", {
        "scenario": span("hyperv-session-case", 63),
    }, span("hyperv-session-result", 1), lambda run, v: run("hyperv-session", v["scenario"])),
    "live-hyperv-setup-products": ("os.live.hyperv-setup-products.v1", {
        "scenario": span("hyperv-setup-products-case", 33),
    }, span("hyperv-setup-products-result", 1), lambda run, v: run("hyperv-setup-products", v["scenario"])),
    "live-hyperv-setup": ("os.live.hyperv-setup.v1", {
        "scenario": span("hyperv-setup-case", 63),
    }, span("hyperv-setup-result", 1), lambda run, v: run("hyperv-setup", v["scenario"])),
    "live-hyperv-input": ("os.live.hyperv-input.v1", {
        "scenario": span("hyperv-input-case", 63),
    }, span("hyperv-input-result", 1), lambda run, v: run("hyperv-input", v["scenario"])),
    "live-hyperv-desktop": ("os.live.hyperv-desktop.v1", {
        "scenario": span("hyperv-desktop-case", 40),
    }, span("hyperv-desktop-result", 1), lambda run, v: run("hyperv-desktop", v["scenario"])),
    "live-hyperv-install": ("os.live.hyperv-install.v1", {
        "scenario": span("hyperv-install-case", 63),
    }, span("hyperv-install-result", 1), lambda run, v: run("hyperv-install", v["scenario"])),
    "live-hyperv-core": ("os.live.hyperv-core.v1", {
        "scenario": span("hyperv-core-case", 63),
    }, span("hyperv-core-result", 1), lambda run, v: run("hyperv-core", v["scenario"])),
    "build-hyperv-exchange": ("os.build.hyperv-exchange.v1", {
        "scenario": span("exchange-case", 48),
    }, span("exchange-result", 1), lambda run, v: run("hyperv-exchange", v["scenario"])),
    "build-hyperv-probe": ("os.build.hyperv-probe.v1", {
        "scenario": span("user-probe-case", 27),
    }, span("user-probe-result", 1), lambda run, v: run("hyperv-probe", v["scenario"])),
    "build-hyperv-boot": ("os.build.hyperv-boot.v1", {
        "scenario": span("local-boot-case", 62),
    }, span("local-boot-result", 1), lambda run, v: run("hyperv-boot", v["scenario"])),
    "build-hyperv-artwork": ("os.build.hyperv-artwork.v1", {
        "scenario": span("artwork-case", 5),
    }, span("artwork-result", 1), lambda run, v: run("hyperv-artwork", v["scenario"])),
    "build-hyperv-source": ("os.build.hyperv-source.v1", {
        "scenario": span("source-evidence-case", 5),
    }, span("source-evidence-result", 1), lambda run, v: run("hyperv-source", v["scenario"])),
    "build-hyperv-image": ("os.build.hyperv-image.v1", {
        "scenario": span("local-image-case", 62),
    }, span("local-image-result", 1), lambda run, v: run("hyperv-image", v["scenario"])),
    "build-hyperv-local": ("os.build.hyperv-local.v1", {
        "scenario": span("local-build-case", 63),
    }, span("local-build-result", 1), lambda run, v: run("hyperv-local", v["scenario"])),
    "build-hyperv-dvd": ("os.build.hyperv-dvd.v1", {
        "event": span("dvd-event", 2), "ref": span("dvd-ref", 3), "cpu": span("dvd-cpu", 1),
        "mode": span("dvd-mode", 8), "transfer": span("dvd-transfer", 2), "action": span("dvd-action", 3),
    }, span("dvd-route", 3), lambda run, v: hyperv_dvd_fixture.route(**v)),
    "live-hyperv-dvd": ("os.live.hyperv-dvd.v1", {
        "scenario": span("dvd-case", 44),
    }, span("dvd-result", 1), lambda run, v: run("hyperv-dvd", v["scenario"])),
    "vm-installed-observation": ("os.vm.installed-observation.v1", {
        "scenario": span("installed-vm-case", 63),
    }, span("installed-vm-result", 1), lambda run, v: run("installed-vm", v["scenario"])),
    "vm-host-tools": ("os.vm.host-tools.v1", {
        "scenario": span("host-tools-case", 59),
    }, span("host-tools-result", 16), lambda run, v: run("preview-host", v["scenario"])),
    "release-preview-transfer": ("os.release.preview-transfer.v1", {
        "scenario": span("transfer-case", 23),
    }, span("transfer-result", 1), lambda run, v: run("preview-transfer", v["scenario"])),
    "release-portable": ("os.release.portable.v1", {
        "scenario": span("portable-case", 40),
    }, span("portable-result", 4), lambda run, v: run("portable", v["scenario"])),
    "preview-page": ("os.release.preview-page.v1", {
        "scenario": span("comparison-case", 43),
    }, span("comparison-kits", 4), lambda run, v: run("preview-page", v["scenario"])),
    "release-network-defaults": ("os.release.network-defaults.v1", {
        "scenario": span("network-defaults-case", 39),
    }, span("network-defaults-result", 1), lambda run, v: run("network-defaults", v["scenario"])),
    "preview-kit": ("os.release.preview.v1", {
        "scenario": span("preview-case", 63),
    }, span("preview-state", 2), lambda run, v: run("preview-kit", v["scenario"])),
    "kernel-installed-drivers": ("os.vm.installed-drivers.v1", {
        "scenario": span("installed-driver-case", 47),
    }, span("installed-driver-state", 4), lambda run, v: run("installed-drivers", v["scenario"])),
    "kernel-drivers": ("os.vm.kernel-drivers.v1", {
        "scenario": span("driver-case", 39),
    }, span("driver-state", 4), lambda run, v: run("kernel-drivers", v["scenario"])),
    "release-owner-files": ("os.release.owner-files.v1", {
        "scenario": span("owner-file-case", 20),
    }, span("owner-files-match", 1), lambda run, v: run("owner-files", v["scenario"])),
    "release-rust-notices": ("os.release.rust-notices.v1", {
        "scenario": span("rust-notice-case", 41),
    }, span("rust-notices-copied", 1), lambda run, v: run("rust-notices", v["scenario"])),
    "release-cli-inventory": ("os.release.cli-inventory.v1", {
        "scenario": span("cli-report-case", 30),
    }, span("cli-report-result", 3), lambda run, v: run("cli-inventory", v["scenario"])),
    "live-resize": ("os.live.resize.v1", {
        "scenario": span("resize-case", 37),
    }, span("display-verified", 1), lambda run, v: run("desktop-resize", v["scenario"])),
    "live-video": ("os.live.video.v1", {
        "scenario": span("video-case", 43),
    }, span("video-check", 1), lambda run, v: run("desktop-video", v["scenario"])),
    "live-devices": ("os.live.devices.v1", {
        "scenario": span("device-case", 63),
    }, span("device-result", 2), lambda run, v: run("desktop-devices", v["scenario"])),
    "windows-kit": ("os.windows.kit.v1", {
        "scenario": span("windows-kit-case", 38),
    }, span("windows-kit-result", 4), lambda run, v: run("windows-kit", v["scenario"])),
    "windows-reserved-bytes": ("os.windows.reserved-bytes.v1", {
        "scenario": span("reserved-bytes-case", 40),
    }, span("reserved-bytes-result", 3), lambda run, v: reserved_bytes_fixture.measure(v["scenario"])),
    "windows-ntfs": ("os.windows.ntfs.v1", {
        "scenario": span("windows-ntfs-case", 29),
    }, span("windows-ntfs-result", 4), lambda run, v: run("windows-ntfs", v["scenario"])),
    "windows-mbr": ("os.windows.mbr.v1", {
        "scenario": span("windows-mbr-case", 14),
    }, span("windows-mbr-result", 1), lambda run, v: run("windows-mbr", v["scenario"])),
    "windows-interruption": ("os.windows.interruption.v1", {
        "scenario": span("windows-power-case", 63),
    }, span("windows-power-result", 1), lambda run, v: run("windows-interruption", v["scenario"])),
    "windows-boot-choice": ("os.windows.boot-choice.v1", {
        "scenario": span("boot-choice-case", 21),
    }, span("boot-choice-result", 4), lambda run, v: run("windows-boot-choice", v["scenario"])),
    "windows-live": ("os.windows.live.v1", {
        "scenario": span("windows-live-case", 63),
    }, span("windows-live-result", 9), lambda run, v: run("windows-live", v["scenario"])),
    "windows-action": ("os.windows.action.v1", {
        "platform": span("layout", 1), "profile": span("profile", 2), "capacity": span("reservation-mib", 262144),
        "state": span("partition-state", 4), "reply": span("confirmation", 3),
    }, span("decision", 9), windows_action),
    "windows-vm-host": ("os.windows.vm-host.v1", {
        "scenario": span("windows-host-case", 51),
    }, span("windows-host-result", 2), lambda run, v: run("windows-vm-host", v["scenario"])),
    "windows-setup": ("os.windows.prepare.v1", {
        "scenario": span("windows-setup-case", 63),
    }, span("windows-setup-result", 6), lambda run, v: run("windows-setup", v["scenario"])),
    "install-desktop-efi": ("os.install.desktop-efi.v1", {
        "scenario": span("desktop-efi-case", 55),
    }, span("desktop-efi-result", 2), lambda run, v: run("desktop-efi", v["scenario"])),
    "install-desktop-kernel-menu": ("os.install.desktop-kernel-menu.v1", {
        "scenario": span("kernel-menu-case", 27),
    }, span("kernel-menu-selection", 1), lambda run, v: run("desktop-kernel-menu", v["scenario"])),
    "install-desktop-kernel": ("os.install.desktop-kernel.v1", {
        "scenario": span("desktop-kernel-case", 57),
    }, span("kernel-path", 2), lambda run, v: run("desktop-kernel", v["scenario"])),
    "install-desktop-usb": ("os.install.desktop-usb.v1", {
        "scenario": span("desktop-usb-case", 34),
    }, span("desktop-usb-result", 2), lambda run, v: run("desktop-usb", v["scenario"])),
    "install-desktop-recovery": ("os.install.desktop-recovery.v1", {
        "scenario": span("desktop-recovery-case", 46),
    }, span("desktop-recovery-result", 2), lambda run, v: run("desktop-recovery", v["scenario"])),
    "install-gui-wait": ("os.install.gui-wait.v1", {
        "scenario": span("gui-wait-case", 63),
    }, span("gui-wait-result", 4), lambda run, v: run("gui-wait", v["scenario"])),
    "install-first-use": ("os.install.first-use.v1", {
        "scenario": span("first-use-case", 63),
    }, span("first-use-path", 2), lambda run, v: run("first-use", v["scenario"])),
    "install-usb": ("os.install.usb.v1", {
        "scenario": span("install-usb-case", 35),
    }, span("install-usb-result", 2), lambda run, v: run("install-usb", v["scenario"])),
    "live-cpu-model": ("os.live.cpu-model.v1", {
        "scenario": span("cpu-model-case", 36),
    }, span("cpu-model-result", 5), lambda run, v: run("cpu-model", v["scenario"])),
    "guest-audit": ("os.vm.package-audit.v1", {
        "path": span("guest-audit-path", 7),
        "response": span("guest-audit-response", 3),
    }, span("guest-audit-result", 1), lambda run, v: run("guest-audit", v["path"], v["response"])),
    "nested-packages": ("os.vm.nested-packages.v1", {
        "scenario": span("nested-packages-case", 8),
    }, span("nested-packages-result", 1), lambda run, v: run("nested-packages", v["scenario"])),
    "nested-kvm": ("os.vm.nested-kvm.v1", {
        "scenario": span("nested-kvm-case", 63),
    }, span("nested-kvm-result", 1), lambda run, v: run("nested-kvm", v["scenario"])),
    "desktop-kvm-config": ("os.install.desktop-kvm-config.v1", {
        "scenario": span("desktop-kvm-config-case", 39),
    }, span("desktop-kvm-config-result", 2), lambda run, v: run("desktop-kvm-config", v["scenario"])),
    "desktop-kvm": ("os.install.desktop-kvm.v1", {
        "scenario": span("desktop-kvm-case", 47),
    }, span("desktop-kvm-result", 1), lambda run, v: run("desktop-kvm", v["scenario"])),
    "install-kvm": ("os.install.kvm.v1", {
        "scenario": span("install-kvm-case", 56),
    }, span("install-kvm-result", 2), lambda run, v: run("install-kvm", v["scenario"])),
    "live-kvm-timeout": ("os.live.kvm-timeout.v1", {
        "scenario": span("live-timeout-case", 41),
    }, span("live-timeout-stage", 15), lambda run, v: run("kvm-timeout", v["scenario"])),
    "live-kvm": ("os.live.kvm.v1", {
        "scenario": span("kvm-case", 63),
    }, span("kvm-result", 2), lambda run, v: run("kvm", v["scenario"])),
    "live-serial-device": ("os.live.serial-device.v1", {
        "scenario": span("live-serial-case", 58),
    }, span("live-serial-result", 2), lambda run, v: run("live-serial-device", v["scenario"])),
    "live-volume-id": ("os.live.volume-id.v1", {
        "scenario": span("live-volume-case", 57),
    }, span("live-volume-match", 1), lambda run, v: run("live-volume", v["scenario"])),
    "live-signed-media": ("os.live.signed-media.v1", {
        "scenario": span("efi-media-case", 32),
    }, span("efi-media-result", 1), lambda run, v: run("efi-media", v["scenario"])),
    "live-secure-boot": ("os.live.secure-boot.v1", {
        "scenario": span("secure-live-case", 56),
    }, span("secure-live-result", 1), lambda run, v: run("secure-live", v["scenario"])),
    "live-enrolled-marker": ("os.live.enrolled-marker.v1", {
        "scenario": span("enrolled-marker-case", 5),
    }, span("enrolled-marker-result", 1), lambda run, v: run("enrolled-marker", v["scenario"])),
    "live-enrolled-usb": ("os.live.enrolled-usb.v1", {
        "scenario": span("enrolled-usb-case", 63),
    }, span("enrolled-usb-result", 1), lambda run, v: run("enrolled-usb", v["scenario"])),
    "live-usb-hub": ("os.live.usb-hub.v1", {
        "scenario": span("usb-hub-case", 56),
    }, span("usb-hub-result", 1), lambda run, v: run("usb-hub", v["scenario"])),
    "live-usb-copy": ("os.live.usb-copy.v1", {
        "scenario": span("usb-copy-case", 34),
    }, span("usb-copy-result", 1), lambda run, v: run("usb-copy", v["scenario"])),
    "live-usb-proof": ("os.live.usb-proof.v1", {
        "scenario": span("usb-proof-case", 45),
    }, span("usb-proof-result", 1), lambda run, v: run("usb-proof", v["scenario"])),
    "live-usb-observation": ("os.live.usb-observation.v1", {
        "scenario": span("usb-observation-case", 63),
    }, span("usb-observation-result", 2), lambda run, v: run("usb-observation", v["scenario"])),
    "live-removable": ("os.live.removable.v1", {
        "scenario": span("removable-case", 63),
    }, span("removable-result", 2), lambda run, v: run("removable", v["scenario"])),
    "release-index": ("os.release.index.v1", {
        "scenario": span("catalog-case", 38),
    }, span("catalog-result", 2), lambda run, v: run("download-index", v["scenario"])),
    "release-signing": ("os.release.signing.v1", {
        "scenario": span("signing-case", 27),
    }, span("signing-result", 1), lambda run, v: run("linux-signing", v["scenario"])),
    "windows-vhdx": ("os.vm.windows-vhdx.v1", {
        "scenario": span("windows-vhdx-case", 29),
    }, span("windows-vhdx-result", 1), lambda run, v: run("windows-vhdx", v["scenario"])),
    "vhdx-dispatch": ("os.build.vhdx-dispatch.v1", {
        "event": span("dispatch-event", 2), "ref": span("dispatch-ref", 3),
        "cpu": span("dispatch-cpu", 1), "mode": span("dispatch-mode", 8),
    }, span("vhdx-dispatch-result", 1), lambda run, v: run(
        "vhdx-dispatch", v["event"], v["ref"], v["cpu"], v["mode"])),
    "windows-signing": ("os.release.windows-signing.v1", {
        "scenario": span("windows-signing-case", 8),
    }, span("signing-result", 1), lambda run, v: run("windows-signing", v["scenario"])),
    "release-guest-sources": ("os.release.guest-sources.v1", {
        "scenario": span("guest-source-case", 53),
    }, span("guest-source-result", 2), lambda run, v: run("guest-sources", v["scenario"])),
    "release-source-description": ("os.release.source-description.v1", {
        "scenario": span("source-description-case", 63),
    }, span("source-description-result", 1), lambda run, v: run("source-description", v["scenario"])),
    "release-source-archive": ("os.release.source-archive.v1", {
        "scenario": span("source-archive-case", 35),
    }, span("source-archive-files", 5), lambda run, v: run("source-archive", v["scenario"])),
    "upstream-versions": ("os.upstream.versions.v1", {
        "scenario": span("version-review-case", 39),
    }, span("version-review-result", 6), lambda run, v: run("version-review", v["scenario"])),
    "release-binaries": ("os.release.binaries.v1", {
        "scenario": span("binary-review-case", 50),
    }, span("binary-review-result", 3), lambda run, v: run("binary-review", v["scenario"])),
    "release-dual-installer": ("os.release.dual-installer.v1", {
        "scenario": span("dual-installer-case", 25),
    }, span("dual-installer-match", 1), lambda run, v: run("dual-installer", v["scenario"])),
    "release-installer-files": ("os.release.installer-files.v1", {
        "scenario": span("installer-files-case", 34),
    }, span("installer-files-match", 1), lambda run, v: run("installer-files", v["scenario"])),
    "release-uefi-rebuild": ("os.release.uefi-rebuild.v1", {
        "scenario": span("uefi-rebuild-case", 25),
    }, span("uefi-reproduced", 1), lambda run, v: run("uefi-rebuild", v["scenario"])),
    "release-installer-tools": ("os.release.installer-tools.v1", {
        "scenario": span("installer-program-case", 45),
    }, span("checked-programs", 30), lambda run, v: run("installer-tools", v["scenario"])),
    "release-boot-inputs": ("os.release.boot-inputs.v1", {
        "scenario": span("startup-file-case", 49),
    }, span("startup-file-count", 5), lambda run, v: run("boot-inputs", v["scenario"])),
    "release-common-licenses": ("os.release.common-licenses.v1", {
        "scenario": span("common-license-case", 46),
    }, span("common-license-records", 2), lambda run, v: run("common-licenses", v["scenario"])),
    "release-license-references": ("os.release.license-references.v1", {
        "scenario": span("license-mention-case", 59),
    }, span("license-mention-result", 8), lambda run, v: run("license-references", v["scenario"])),
    "release-package-spdx": ("os.release.package-spdx.v1", {
        "scenario": span("package-spdx-case", 48),
    }, span("package-spdx-report", 1), lambda run, v: run("package-spdx", v["scenario"])),
    "release-notices": ("os.release.notices.v1", {
        "scenario": span("notice-review-case", 63),
    }, span("notice-review-records", 8), lambda run, v: run("notice-review", v["scenario"])),
    "release-sources": ("os.release.sources.v1", {
        "scenario": span("source-review-case", 44),
    }, span("source-review-result", 2), lambda run, v: run("source-review", v["scenario"])),
    "release-inventory": ("os.release.inventory.v1", {
        "scenario": span("inventory-case", 29),
    }, span("inventory-state", 2), lambda run, v: run("inventory", v["scenario"])),
    "resources-memory-stalls": ("os.resources.memory-stalls.v1", {
        "scenario": span("memory-counter-case", 19),
    }, span("memory-counter-result", 2), lambda run, v: run("memory-stalls", v["scenario"])),
    "resources-pages-kvm": ("os.resources.pages-kvm.v1", {
        "scenario": span("pages-kvm-case", 23),
    }, span("pages-kvm-result", 1), lambda run, v: run("pages-kvm", v["scenario"])),
    "resources-pressure-kvm": ("os.resources.pressure-kvm.v1", {
        "scenario": span("pressure-kvm-case", 63),
    }, span("pressure-kvm-result", 1), lambda run, v: run("pressure-kvm", v["scenario"])),
    "resources-page-sizes": ("os.resources.page-sizes.v1", {
        "scenario": span("page-size-case", 57),
    }, span("page-size-result", 6), lambda run, v: run("page-sizes", v["scenario"])),
    "resources-core-pressure": ("os.resources.core-pressure.v1", {
        "scenario": span("pressure-case", 63),
    }, span("pressure-result", 5), lambda run, v: run("core-pressure", v["scenario"])),
    "resources-workload": ("os.resources.workload.v1", {
        "scenario": span("workload-case", 46),
    }, span("workload-result", 7), lambda run, v: run("workload", v["scenario"])),
    "resources-paired-starts": ("os.resources.paired-starts.v1", {
        "scenario": span("paired-start-case", 47),
    }, span("paired-start-report", 1), lambda run, v: run("paired-starts", v["scenario"])),
    "resources-host-samples": ("os.resources.host-samples.v1", {
        "scenario": span("host-sample-case", 63),
    }, span("host-sample-result", 2), lambda run, v: run("host-samples", v["scenario"])),
    "resources-qemu-samples": ("os.resources.qemu-samples.v1", {
        "scenario": span("qemu-sample-case", 49),
    }, span("qemu-sample-result", 2), lambda run, v: run("qemu-samples", v["scenario"])),
    "resources-installed": ("os.resources.installed.v1", {
        "scenario": span("measurement-case", 36),
    }, span("measurement-result", 6), lambda run, v: run("installed-metrics", v["scenario"])),
    "resources-comparison": ("os.resources.comparison.v1", {
        "scenario": span("comparison-case", 35),
    }, span("comparison-result", 2), lambda run, v: run("compare-installed", v["scenario"])),
    "spec-jobs": ("os.ci.spec-jobs.v1", {
        "scenario": span("spec-jobs-case", 24),
    }, span("spec-jobs-result", 2), lambda run, v: run("spec-jobs", v["scenario"])),
    "blastospec-coverage": ("os.ci.blastospec-coverage.v1", {
        "scenario": span("coverage-case", 58),
    }, span("coverage-result", 5), lambda run, v: run("blastospec-coverage", v["scenario"])),
    "resources-budget": ("os.resources.budget.v1", {
        "profile": span("profile", 1), "total": KIB, "available": KIB, "disk": KIB,
    }, span("budget-status", 4), budget),
}


def measure(path, target, *, launches=None):
    if launches is not None:
        launches.begin()
    operation, inputs, output, observe = RUNNERS[path.stem]
    cmd = ("blasto", "spec", "check", path)
    plan = json.loads(execute(*cmd, "--plan"))
    if (plan["version"], plan["operation"], plan["inputs"], plan["output"]) != (
            2, operation, inputs, output):
        raise SystemExit(f"Unsupported interface for {path.name}")

    def run(tool, *args):
        if tool == "desktop-poweroff":
            return desktop_poweroff_fixture.measure(*args)
        if tool == "desktop-frame":
            return desktop_frame_fixture.measure(*args)
        if tool == "firmware-alias":
            policy = [*TARGETS[target], OUT / f"firmware-action-{target}"]
            return firmware_aliases_fixture.measure(target, policy, *args)
        if tool == "links-pair":
            policy = [*TARGETS[target], OUT / f"firmware-action-{target}"]
            return firmware_links_fixture.measure(target, policy, *args)
        if tool == "brcm-board":
            policy = [*TARGETS[target], OUT / f"firmware-action-{target}"]
            return brcm_board_fixture.measure(target, policy, *args)
        if tool == "cypress":
            policy = [*TARGETS[target], OUT / f"firmware-action-{target}"]
            return cypress_fixture.measure(target, policy, *args)
        if tool == "firmware":
            policy = [*TARGETS[target], OUT / f"firmware-action-{target}"]
            return firmware_fixture.measure(target, policy, *args)
        if tool == "encrypted-home":
            return home_setup_fixture.exercise(target, *args, prefix=TARGETS[target])
        if tool == "home-packages":
            return home_bundle_fixture.exercise(target, *args)
        if tool == "docker-packages":
            return docker_bundle_fixture.exercise(target, *args)
        if tool == "engine-setup":
            return engine_setup_fixture.exercise(target, *args, prefix=TARGETS[target])
        if tool == "guest-window":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_window_fixture.measure(target, policy, *args)
        if tool == "guest-windows":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_windows_fixture.measure(target, policy, *args)
        if tool == "guest-pvscsi":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_pvscsi_fixture.measure(target, policy, *args)
        if tool == "radio-bindings":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_physical_fixture.measure(target, policy, None, radio=args)
        if tool == "wifi-observation":
            return wifi_observation_fixture.measure(*args, target)
        if tool == "physical-drivers":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_physical_fixture.measure(target, policy, *args)
        if tool == "guest-display":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_display_fixture.measure(target, policy, *args)
        if tool == "guest-vmware":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_vmware_fixture.measure(target, policy, *args)
        if tool == "guest-model":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_report_fixture.measure_model(target, policy, *args)
        if tool == "guest-check-fixture":
            policy = [*TARGETS[target], OUT / f"guest-check-{target}"]
            return guest_report_fixture.measure(target, policy, *args)
        if tool == "development":
            return development_fixture.exercise(target, *args)
        if tool == "setup-download":
            return delivery_fixture.exercise(target, *args)
        if tool == "services":
            return service_fixture.exercise(target, *args)
        if tool == "product-metadata":
            return metadata_fixture.exercise(target, *args)
        if tool == "release-catalog":
            return release_catalog_fixture.measure(target, *args)
        if tool == "product-release":
            return product_release_fixture.measure(target, *args)
        if tool == "product-matrix":
            return product_matrix_fixture.measure(target, *args)
        if tool == "product-feed":
            return feed_fixture.exercise(target, *args)
        if tool == "app-media":
            return app_media_fixture.exercise(target, *args)
        if tool == "qualification":
            return qualification_fixture.measure(target, run, *args)
        if tool == "apps-browser":
            return browser_fixture.measure(target, run, *args)
        if tool == "setup":
            return setup_fixture.exercise(target, *args)
        if tool == "efi-install":
            return secure_install_fixture.measure(target, *args)
        if tool == "efi-session":
            return secure_install_fixture.session_evidence(target, *args)
        if tool == "efi-archive":
            return secure_stage_fixture.measure(target, *args)
        if tool == "debian-efi":
            return debian_efi_fixture.measure(target, *args)
        if tool == "activation":
            return activation_fixture.measure(target, run, *args)
        if tool == "efi-recovery":
            return efi_fixture.measure(target, run, *args)
        if tool == "kernel-menu":
            return kernel_fixture.exercise(target, *args, prefix=TARGETS[target])
        if tool == "owner":
            return owner_fixture.exercise(target, *args, prefix=TARGETS[target])
        if tool == "compare-installed":
            return comparison_fixture.exercise(run, *args)
        if tool == "memory-stalls":
            return core_pressure_fixture.counters(target, run, *args)
        if tool == "pages-kvm":
            return pressure_kvm_fixture.pages_kvm(target, *args)
        if tool == "pressure-kvm":
            return pressure_kvm_fixture.exercise(target, run, *args)
        if tool == "page-sizes":
            return page_sizes_fixture.exercise(target, run, *args)
        if tool == "core-pressure":
            return core_pressure_fixture.exercise(target, run, *args)
        if tool == "workload":
            return reduced_memory_fixture.exercise(target, *args)
        if tool == "qemu-samples":
            return qemu_samples_fixture.measure(target, run, *args)
        if tool == "paired-starts":
            return paired_starts_fixture.measure(target, run, *args)
        if tool == "host-samples":
            return host_samples_fixture.measure(target, run, *args)
        if tool == "installed-metrics":
            return installed_metrics_fixture.exercise(target, run, *args)
        if tool == "storage":
            return storage_fixture.launch(target, *args)
        if tool == "guard":
            if args[0] >= 23:
                return storage_fixture.guard(target, *args, prefix=TARGETS[target])
            return installer_fixture.guard(target, *args, prefix=TARGETS[target])
        if tool == "restore":
            return recovery_fixture.restore(target, *args)
        if tool == "export-shutdown":
            return export_identity_fixture.shutdown(target, *args)
        if tool == "export-identity":
            return export_identity_fixture.measure(target, *args)
        if tool == "export-boot":
            return export_boot_fixture.measure(target, *args)
        if tool == "export":
            return exports.exercise(target, *args)
        if tool == "channel":
            return channel_fixture.measure(target, *args)
        if tool == "sudo-update":
            return sudo_update_fixture.measure(target, *args)
        if tool == "inputs":
            return upstream_fixture.inputs(target, *args)
        if tool == "debian-mirror":
            return mirror_fixture.measure(target, *args)
        if tool == "firmware-kit":
            return firmware_trial_fixture.measure(target, *args)
        if tool == "tool-upgrade":
            return tool_upgrade_fixture.measure(target, *args)
        if tool == "online-upgrade":
            return online_upgrade_fixture.measure(target, *args)
        if tool == "common":
            policy = [*TARGETS[target], OUT / f"common-app-{target}"]
            return common_fixture.measure(target, policy, *args)
        if tool == "calculator-vm":
            return calculator_fixture.measure(target, *args)
        if tool == "browser-session":
            return firefox_restored_fixture.measure_exchange(target, *args)
        if tool == "restored-browser":
            return firefox_restored_fixture.measure(target, *args)
        if tool == "common-vm":
            return common_guest_fixture.measure(target, *args)
        if tool == "native-execution":
            return arm_host_fixture.launches(*args, target)
        if tool == "arm-dispatch":
            return arm_dispatch_fixture.measure(*args)
        if tool == "windows-arm-dispatch":
            return arm_dispatch_fixture.windows_arm(*args)
        if tool == "pages-dispatch":
            return arm_dispatch_fixture.measure_pages(*args)
        if tool == "arm-kvm-hosts":
            return arm_dispatch_fixture.measure_hosts(*args)
        if tool == "native-arm":
            return arm_host_fixture.measure(*args, target)
        if tool == "wifi-sae":
            return wifi_sae_fixture.measure(*args)
        if tool == "wifi-lease":
            return wifi_lease_fixture.measure(*args)
        if tool == "virtual-wifi":
            return virtual_wifi_fixture.measure(target, *args)
        if tool == "product-outage":
            return outage_fixture.measure(target, *args)
        if tool == "installed-ethernet":
            return installed_ethernet_fixture.measure(target, *args)
        if tool == "installed-network":
            return network_fixture.measure(target, *args)
        if tool == "ethernet":
            return ethernet_fixture.measure(target, *args)
        if tool == "docker-recovery":
            return docker_recovery_fixture.measure(target, *args)
        if tool == "early-scsi":
            return early_scsi_fixture.measure(target, *args)
        if tool == "controllers":
            return controller_fixture.measure(target, *args)
        if tool == "manifest":
            return manifest_fixture.measure(target, *args)
        if tool == "desktop-session":
            return desktop_session_fixture.measure(target, *args)
        if tool == "vm-power":
            return vm_power_fixture.measure(target, *args)
        if tool == "vm":
            return connection(target, *args)
        if tool == "clean":
            return clean_fixture.measure(target, *args)
        if tool == "source":
            return media_fixture.source(target, *args)
        if tool == "media":
            return media_fixture.live(target, *args)
        if tool == "bundle":
            return stack_fixture.verify(target, *args)
        if tool == "container":
            return container_fixture.check(target, *args)
        if tool == "restore-interruption":
            return restore_interruption_fixture.measure(target, *args)
        if tool == "desktop-resize":
            return desktop_resize_fixture.measure(*args)
        if tool == "desktop-video":
            return desktop_video_fixture.measure(target, *args)
        if tool == "desktop-devices":
            return desktop_devices_fixture.measure(target, *args)
        if tool == "windows-kit":
            return windows_kit_fixture.measure(target, *args)
        if tool == "windows-ntfs":
            return windows_ntfs_fixture.measure(target, *args)
        if tool == "windows-mbr":
            return windows_live_fixture.protective(target, *args)
        if tool == "windows-interruption":
            return windows_power_fixture.measure(target, *args)
        if tool == "windows-boot-choice":
            return windows_live_fixture.boot_choice(target, *args)
        if tool == "windows-live":
            return windows_live_fixture.measure(target, *args)
        if tool == "windows-vm-host":
            return windows_live_fixture.windows_host(target, *args)
        if tool == "windows-setup":
            if args[0] in (57, 58):
                return windows_live_fixture.detached(target)[args[0] - 57]
            return windows_fixture.measure(target, *args)
        if tool == "desktop-efi":
            return desktop_efi_fixture.measure(target, *args)
        if tool == "desktop-kernel-menu":
            return desktop_kernel_fixture.measure_menu(target, *args)
        if tool == "desktop-kernel":
            return desktop_kernel_fixture.measure(target, *args)
        if tool == "desktop-usb":
            return desktop_usb_fixture.measure(target, *args)
        if tool == "desktop-recovery":
            return desktop_restore_fixture.measure(target, *args)
        if tool == "gui-wait":
            return gui_wait_fixture.measure(target, *args)
        if tool == "first-use":
            return first_use_fixture.measure(target, *args)
        if tool == "install-usb":
            return install_usb_fixture.measure(target, *args)
        if tool == "cpu-model":
            return live_cpu_fixture.exercise(target, *args)
        if tool == "guest-audit":
            return guest_audit_fixture.measure(target, *args)
        if tool == "nested-packages":
            return nested_kvm_fixture.packages(target, *args)
        if tool == "nested-kvm":
            return nested_kvm_fixture.measure(target, *args)
        if tool == "desktop-kvm-config":
            return desktop_kvm_fixture.configuration(target, *args)
        if tool == "desktop-kvm":
            return desktop_kvm_fixture.measure(target, *args)
        if tool == "install-kvm":
            return install_kvm_fixture.measure(target, *args)
        if tool == "kvm-timeout":
            return kvm_fixture.timeout(target, *args)
        if tool == "kvm":
            return kvm_fixture.measure(target, *args)
        if tool == "live-serial-device":
            return live_serial_fixture.measure(*args)
        if tool == "live-volume":
            return live_volume_fixture.measure(target, *args)
        if tool == "efi-media":
            return secure_live_fixture.inputs(target, *args)
        if tool == "secure-live":
            return secure_live_fixture.measure(target, *args)
        if tool == "enrolled-marker":
            return secure_usb_fixture.measure_layout(target, *args)
        if tool == "enrolled-usb":
            return secure_usb_fixture.measure(target, *args)
        if tool == "usb-proof":
            return usb_copy_fixture.proof(*args)
        if tool == "usb-hub":
            return usb_hub_fixture.measure(target, *args)
        if tool == "usb-copy":
            return usb_copy_fixture.measure(target, *args)
        if tool == "usb-observation":
            return usb_observation_fixture.measure(target, *args)
        if tool == "removable":
            return removable_fixture.measure(target, *args)
        if tool == "hyperv-serial":
            return hyperv_serial_fixture.measure(*args)
        if tool == "hyperv-progress":
            return hyperv_progress_fixture.measure(*args)
        if tool == "hyperv-flush":
            return hyperv_flush_fixture.measure(*args)
        if tool == "hyperv-prompt":
            return hyperv_prompt_fixture.measure(*args)
        if tool == "hyperv-input-login":
            return hyperv_input_fixture.login_measure(*args)
        if tool == "hyperv-input-copy":
            return hyperv_input_copy_fixture.measure(*args)
        if tool == "hyperv-input-window":
            return hyperv_input_fixture.window_measure(*args)
        if tool == "hyperv-link-pacing":
            return hyperv_link_pacing_fixture.measure(*args)
        if tool == "hyperv-link-clock":
            return hyperv_link_clock_fixture.measure(*args)
        if tool == "hyperv-link-echo":
            return hyperv_link_echo_fixture.measure(*args)
        if tool == "hyperv-link-checks":
            return hyperv_link_checks_fixture.measure(*args)
        if tool == "hyperv-link-transfer":
            return hyperv_link_transfer_fixture.measure(*args)
        if tool == "hyperv-export":
            return hyperv_import_fixture.measure(*args)
        if tool == "hyperv-import":
            return hyperv_import_fixture.live(*args)
        if tool == "app-disc":
            return hyperv_apps_fixture.image(*args)
        if tool == "hyperv-app":
            return hyperv_apps_fixture.measure(*args)
        if tool == "hyperv-app-trial":
            return hyperv_apps_fixture.trial(*args)
        if tool == "hyperv-owner-call":
            return hyperv_owner_call_fixture.measure(*args)
        if tool == "hyperv-owner-stop":
            return hyperv_owner_fixture.stop(*args)
        if tool == "hyperv-owner":
            return hyperv_owner_fixture.measure(*args)
        if tool == "hyperv-attach-keys":
            return hyperv_reservation_fixture.typing(*args)
        if tool == "hyperv-attach":
            return hyperv_reservation_fixture.attachment(*args)
        if tool == "hyperv-reservation":
            return hyperv_reservation_fixture.measure(*args)
        if tool == "reserved-identity":
            return hyperv_reservation_fixture.reference(*args)
        if tool == "hyperv-replies":
            return hyperv_network_fixture.replies(*args)
        if tool == "hyperv-service-host":
            return hyperv_network_fixture.service_progress(*args)
        if tool == "hyperv-network":
            return hyperv_network_fixture.measure(*args)
        if tool == "hyperv-link":
            return hyperv_link_fixture.measure(*args)
        if tool == "hyperv-setup-restore":
            return hyperv_setup_restore_fixture.measure(*args)
        if tool == "hyperv-setup-layout":
            return hyperv_setup_layout_fixture.measure(*args)
        if tool == "hyperv-setup-keys":
            return hyperv_setup_keys_fixture.measure(*args)
        if tool == "hyperv-restore-keys":
            return hyperv_restore_keys_fixture.measure(*args)
        if tool == "hyperv-terminal-mode":
            return hyperv_terminal_mode_fixture.measure(*args)
        if tool == "hyperv-pending":
            return hyperv_pending_fixture.measure(*args)
        if tool == "hyperv-pacing":
            return hyperv_pacing_fixture.measure(*args)
        if tool == "hyperv-setup-disk":
            return hyperv_setup_disk_fixture.measure(*args)
        if tool == "hyperv-setup-login":
            return hyperv_setup_login_fixture.measure(*args)
        if tool == "hyperv-startup":
            return hyperv_start_fixture.measure(*args)
        if tool == "hyperv-listing-start":
            return hyperv_listing_fixture.boundary(*args)
        if tool == "hyperv-listing":
            return hyperv_listing_fixture.measure(*args)
        if tool == "hyperv-checkpoint":
            return hyperv_checkpoint_fixture.measure(*args)
        if tool == "hyperv-tty":
            return hyperv_tty_fixture.measure(*args)
        if tool == "hyperv-shortcut":
            return hyperv_session_fixture.measure_shortcut(*args)
        if tool == "hyperv-session":
            return hyperv_session_fixture.measure(*args)
        if tool == "hyperv-setup-products":
            return hyperv_setup_products_fixture.measure(*args)
        if tool == "hyperv-setup":
            return hyperv_setup_fixture.measure(*args)
        if tool == "hyperv-input":
            return hyperv_input_fixture.measure(*args)
        if tool == "hyperv-desktop":
            return hyperv_desktop_fixture.measure(*args)
        if tool == "hyperv-install":
            return hyperv_install_fixture.measure(*args)
        if tool == "hyperv-core":
            return hyperv_console_fixture.measure(*args)
        if tool == "hyperv-exchange":
            return hyperv_exchange_fixture.measure(*args)
        if tool == "hyperv-probe":
            return hyperv_local_fixture.probe_case(*args)
        if tool == "hyperv-boot":
            return hyperv_local_live_fixture.measure(*args)
        if tool == "hyperv-artwork":
            return hyperv_local_build_fixture.render(*args)
        if tool == "hyperv-source":
            return hyperv_local_build_fixture.evidence(*args)
        if tool == "hyperv-image":
            return hyperv_local_build_fixture.measure(*args)
        if tool == "hyperv-local":
            return hyperv_local_fixture.measure(*args)
        if tool == "hyperv-dvd":
            return hyperv_dvd_fixture.measure(*args)
        if tool == "installed-vm":
            return preview_installed_fixture.measure(*args)
        if tool == "preview-host":
            return preview_host_fixture.measure(*args)
        if tool == "preview-transfer":
            return preview_transfer_fixture.measure(target, *args)
        if tool == "portable":
            return portable_fixture.exercise(target, run, *args)
        if tool == "installed-drivers":
            return installed_drivers_fixture.measure(target, *args)
        if tool == "kernel-drivers":
            return kernel_inventory_fixture.measure(target, *args)
        if tool == "owner-files":
            return preview_fixture.owner_payload(target, *args)
        if tool == "preview-page":
            return preview_page_fixture.exercise(target, run, *args)
        if tool == "network-defaults":
            return preview_network_fixture.measure(*args)
        if tool == "preview-kit":
            return preview_fixture.measure(target, run, *args)
        if tool == "download-index":
            return download_fixture.measure(target, run, *args)
        if tool == "linux-signing":
            return signing_fixture.measure(target, *args)
        if tool == "windows-vhdx":
            return vhdx_fixture.measure(*args)
        if tool == "vhdx-dispatch":
            return vhdx_fixture.route(*args)
        if tool == "windows-signing":
            return windows_signing_fixture.measure(target, *args)
        if tool == "rust-notices":
            return rust_notices_fixture.measure(target, *args)
        if tool == "cli-inventory":
            return cli_inventory_fixture.measure(target, *args)
        if tool == "guest-sources":
            return guest_sources_fixture.measure(target, *args)
        if tool == "source-description":
            return source_description_fixture.measure(target, *args)
        if tool == "source-archive":
            return source_archive_fixture.measure(target, *args)
        if tool == "version-review":
            return version_review_fixture.measure(target, *args)
        if tool == "binary-review":
            return binary_review_fixture.measure(target, *args)
        if tool == "dual-installer":
            return dual_installer_fixture.measure(target, *args)
        if tool == "installer-files":
            return installer_files_fixture.measure(target, *args)
        if tool == "uefi-rebuild":
            return uefi_rebuild_fixture.measure(target, *args)
        if tool == "installer-tools":
            return installer_tools_fixture.measure(target, *args)
        if tool == "boot-inputs":
            return boot_inputs_fixture.measure(target, *args)
        if tool == "common-licenses":
            return common_licenses_fixture.measure(target, *args)
        if tool == "license-references":
            return license_references_fixture.measure(target, *args)
        if tool == "package-spdx":
            return package_spdx_fixture.measure(target, *args)
        if tool == "notice-review":
            return notice_review_fixture.measure(target, *args)
        if tool == "source-review":
            return source_review_fixture.measure(target, *args)
        if tool == "inventory":
            return inventory_fixture.measure(target, *args)
        if tool == "spec-jobs":
            return spec_jobs_fixture.measure(*args, job_count, run_pair, measure_target)
        if tool == "blastospec-coverage":
            return blastospec_coverage_fixture.measure(target, *args)
        if tool == "artwork":
            return branding.exercise(target, *args)
        return execute(*TARGETS[target], OUT / f"{tool}-{target}", *args)

    results = []
    for case in plan.pop("cases"):
        values = case["inputs"]
        actual = observe(run, values)
        results.append({"id": case["id"], "inputs": values, "actual": actual})
    report = OUT / "spec" / f"{path.stem}-{target}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(dict(plan, target=target, results=results), indent=2) + "\n")
    checked = json.loads(execute(*cmd, "--results", report, "--target", target))
    if (not results or checked.get("state") != "examples-match"
            or checked.get("examples") != len(results) or checked.get("target") != target):
        raise SystemExit(f"Missing or skipped results: {checked}")
    # A launch event alone cannot show success. Check the operation's
    # measured answers first and the required direct invocations second.
    if launches is not None:
        launches.verify(arm_host.POLICIES[path.stem])
    # Some fixtures also write checksums to stdout. Finish this result before launching the next one.
    print(f"{path.name} | {target} | {len(results)} matched", flush=True)


def job_count():
    jobs = os.environ.get("BLASTO_SPEC_JOBS", "1")
    if jobs not in ("1", "2"):
        raise SystemExit("BLASTO_SPEC_JOBS must be 1 or 2")
    return int(jobs)


def measure_target(paths, target, *, check=measure):
    from contextlib import redirect_stdout
    from tempfile import TemporaryFile

    # Only the native amd64 process observes launches. Both processes still
    # validate the measured results with the checker for every operation.
    native = target == "amd64" and os.uname().machine == "x86_64"
    host = arm_host.observe(target) if native else None
    done = []
    with TemporaryFile(mode="w+", encoding="utf-8") as report, redirect_stdout(report):
        for path in paths:
            direct = host if native and path.stem in arm_host.POLICIES else None
            try:
                check(path, target, launches=direct)
            except SystemExit as error:
                raise RuntimeError(f"{path.name} on {target} stopped with {error}") from error
            done.append(path)
        report.seek(0)
        return target, done, report.read()


def run_pair(paths):
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    # Isolate process-wide fixtures, including audit hooks, patches and
    # environment variables. Each target owns its own report filenames.
    with ProcessPoolExecutor(max_workers=2, mp_context=get_context("spawn")) as pool:
        pending = {cpu: pool.submit(measure_target, paths, cpu) for cpu in TARGETS}
        try:
            results = {cpu: task.result() for cpu, task in pending.items()}
        except SystemExit as error:
            raise RuntimeError("BlastoSpec worker exited before returning its results") from error
    for cpu in TARGETS:
        target, done, _ = results[cpu]
        if target != cpu or done != paths:
            raise RuntimeError(f"Incomplete BlastoSpec checks for {cpu}")
    for _, _, output in results.values():
        print(output, end="", flush=True)


def main():
    paths = sorted((ROOT / "spec").rglob("*.blastospec"))
    required = {ROOT / "spec" / f"{name}.blastospec" for name in RUNNERS}
    if not paths or set(paths) != required:
        raise SystemExit(f"Each BlastoSpec needs a runner and vice versa: {set(paths) ^ required}")
    if not set(arm_host.POLICIES) <= set(RUNNERS):
        raise SystemExit("Missing a program check for the native ARM64 job")
    if job_count() == 2:
        run_pair(paths)
        return
    # Exercise the same observer on the ordinary x86-64 build host. Cross
    # checks under user mode emulation remain separate from the native job.
    host = arm_host.observe("amd64") if os.uname().machine == "x86_64" else None
    for path in paths:
        for target in TARGETS:
            direct = host if target == "amd64" and path.stem in arm_host.POLICIES else None
            measure(path, target, launches=direct)


if __name__ == "__main__":
    main()

"""Opt-in, read-only release check for the Desktop trial links.

No installer calls this module. No account, invitation or billing data is sent.
"""
import argparse
from dataclasses import dataclass
from html.parser import HTMLParser
import http.client
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("installer", "recovery", "apps")]
import products

PLANS = "https://blasto.dev/api/billing/plans"
TRIAL = "https://blasto.dev/trial/"
IDS = ("vibe", "bots", "pulse")
LIMIT = 512 * 1024


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Signup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.plans = 0

    def handle_starttag(self, tag, attrs):
        elements = dict(attrs)
        if tag == "form":
            self.forms.append(elements.get("id"))
        if tag == "select" and self.forms == ["account"] and elements.get("id") == "plan" and \
                elements.get("name") == "selection" and "disabled" not in elements:
            self.plans += 1

    def handle_endtag(self, tag):
        if tag == "form" and self.forms:
            self.forms.pop()


@dataclass(frozen=True)
class Catalog:
    fallback: bool
    days: int | None


def unique(items):
    fields = dict(items)
    if len(fields) != len(items):
        raise ValueError("Ambiguous catalog fields")
    return fields


def catalog(text):
    data = json.loads(text, object_pairs_hook=unique)
    if not isinstance(data, dict) or not isinstance(data.get("products"), list):
        raise ValueError("Expected a public product catalog")
    ids = []
    for row in data["products"]:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
            raise ValueError("Missing product ID")
        ids.append(row["id"])
    if len(set(ids)) != len(ids) or not set(IDS).issubset(ids):
        raise ValueError("A product with an individual signup page is missing or ambiguous")
    source = data.get("source")
    if not isinstance(source, str) or not source:
        raise ValueError("Missing catalog source")
    trial = data.get("trial", {})
    if not isinstance(trial, dict):
        raise ValueError("Invalid public trial metadata")
    days = trial.get("default_days")
    if days is not None and (type(days) is not int or days < 0):
        raise ValueError("Invalid advertised trial length")
    return Catalog(source == "fallback", days)


def read(opener, url, media_type):
    # No cookies, login, form submission or redirected requests.
    headers = {"Accept": media_type,
               "User-Agent": "BlastoOS-ReleaseCheck/1 (+https://github.com/blastoinc/os)"}
    request = urllib.request.Request(url, headers=headers, method="GET")
    with opener.open(request, timeout=15) as response:
        if response.status != 200 or response.geturl() != url or response.headers.get_content_type() != media_type:
            raise ValueError("Unexpected response to a public GET")
        body = response.read(LIMIT + 1)
        if not body or len(body) > LIMIT:
            raise ValueError("Empty or oversized public response")
        return body.decode("utf-8")


def check(arch, run, opener):
    if arch not in ("amd64", "arm64") or products.TRIAL != TRIAL or set(products.TRIAL_PAGES) != set(IDS):
        raise ValueError("Review the supported trial links before contacting the service")
    urls = [TRIAL]
    for product in IDS:
        url = run("app-choice", product, "link", "desktop", arch, "absent")
        if url != TRIAL + "?plan=" + product:
            raise ValueError("Unexpected native trial destination")
        urls.append(url)
    result = catalog(read(opener, PLANS, "application/json"))
    for url in urls:
        page = Signup()
        page.feed(read(opener, url, "text/html"))
        page.close()
        if page.plans != 1:
            raise ValueError("Missing or ambiguous plan selector on signup page")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-pages", action="store_true", required=True,
                        help="Read the public catalog and four HTTPS signup pages from blasto.dev")
    parser.parse_args()
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    if os.geteuid() == 0 or arch is None:
        parser.error("Use an ordinary account on an amd64 or arm64 Linux build host")

    def native(tool, *args):
        return subprocess.check_output([ROOT / "out" / f"{tool}-{arch}", *args],
                                       timeout=10, text=True).strip()

    try:
        result = check(arch, native, urllib.request.build_opener(Direct()))
    except urllib.error.HTTPError as error:
        sys.exit(f"Public trial check incomplete (HTTP {error.code}). Recheck service access.")
    except (ValueError, OSError, http.client.HTTPException, subprocess.SubprocessError, RecursionError) as error:
        sys.exit(f"Public trial check incomplete ({type(error).__name__}). Recheck the links and service.")
    print("Public catalog includes Vibe, Bots and Pulse. Four signup pages have plan selectors.")
    if result.fallback:
        print("The service reports a fallback catalog.")
    if result.days is not None:
        print("Service default in days at the time of this check", result.days)
    print("No signup attempted. Plan preselection, eligibility, actual duration and expiry are unverified.")


if __name__ == "__main__":
    main()

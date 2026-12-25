"""Check native trial destinations against synthetic HTTPS responses only."""
from email.message import Message
from io import BytesIO
import json
from unittest.mock import patch
import urllib.error
import urllib.request

import trial_service as service


def measure(arch, run, case):
    form = '<form id="account"><select name="selection" id="plan" required></select></form>'
    catalog = {"products": [{"id": s} for s in ("bots", "pulse", "vibe")],
               "source": "fixture", "trial": {"default_days": 7}}
    if case == 1:
        catalog["source"] = "fallback"
    if case in (2, 4, 5, 6, 7):
        catalog["trial"]["default_days"] = {2: 21, 4: 0, 5: -1, 6: True, 7: "7"}[case]
    if case == 3:
        del catalog["trial"]
    if case == 8:
        catalog["products"].pop()
    if case in (9, 10, 11):
        catalog["products"].append({9: {"id": "vibe"}, 10: {"id": "extra"}, 11: {}}[case])
    if case == 13:
        del catalog["source"]
    if case == 14:
        catalog["trial"] = []
    payload = {12: '{"source":"other",' + json.dumps(catalog)[1:], 15: "{"}.get(case, json.dumps(catalog))
    wanted = [service.PLANS, service.TRIAL] + [service.TRIAL + "?plan=" + s for s in ("vibe", "bots", "pulse")]
    calls = []

    class Opener:
        def open(self, request, timeout):
            url = request.full_url
            assert request.get_method() == "GET" and request.data is None
            assert not request.has_header("Cookie") and not request.has_header("Authorization")
            assert url == wanted[len(calls)] and 0 < timeout <= 30
            calls.append(url)
            headers = Message()
            headers["Content-Type"] = ("application/json" if len(calls) == 1 else "text/html") + "; charset=utf-8"
            body = (payload if len(calls) == 1 else form).encode()
            if len(calls) == 4:
                if case == 16:
                    url = "https://example.invalid/"
                if case == 18:
                    headers.replace_header("Content-Type", "text/plain")
                if case == 21:
                    raise ConnectionError
                if case == 30:
                    handler = service.Direct()
                    assert handler.redirect_request(request, None, 302, "", headers, "https://example.invalid/") is None
                    raise urllib.error.HTTPError(url, 302, "", headers, None)
                if case == 33:
                    raise TimeoutError
                body = {19: body + b" " * service.LIMIT, 20: b"", 22: b"<html>Error</html>",
                        23: body.replace(b"required", b"disabled"), 24: body.replace(b"account", b"billing"),
                        25: body * 2, 29: body + b"\xff"}.get(case, body)
            response = BytesIO(body)
            response.status = 503 if case == 17 and len(calls) == 4 else 200
            response.geturl = lambda: url
            response.headers = headers
            return response

    def native(*args):
        url = run(*args)
        if args[1] == "pulse":
            if case == 26:
                return "https://example.invalid/trial/?plan=pulse"
            if case == 27:
                return url + "&days=5"
        return url

    base = "http://blasto.dev/trial/" if case == 31 else service.products.TRIAL
    pages = ("vibe", "pulse") if case == 32 else service.products.TRIAL_PAGES
    with patch.multiple(service.products, TRIAL=base, TRIAL_PAGES=pages):
        try:
            data = service.check("other" if case == 28 else arch, native, Opener())
        except (ValueError, OSError):
            if case in (26, 27, 28, 31, 32):
                assert not calls
            if case in (16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 29, 30, 33):
                assert len(calls) == 4
            return 0
    assert calls == wanted and data.days == catalog.get("trial", {}).get("default_days")
    return 2 if data.fallback else 3 if data.days is None else 1

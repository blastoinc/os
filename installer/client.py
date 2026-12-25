"""Unprivileged JSON client for the live environment only."""
import json
import subprocess

BACKEND = ["/usr/bin/sudo", "-n", "--", "/usr/lib/blasto-live/action"]


def request(op, confirmation="", progress=print, apps=None, trial=False):
    result = None
    with subprocess.Popen(BACKEND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        data = {"action": op, "confirmation": confirmation, "apps": {} if apps is None else apps, "trial": trial}
        proc.stdin.write(json.dumps(data) + "\n")
        proc.stdin.close()
        for line in proc.stdout:
            response = json.loads(line)
            if "progress" in response:
                progress(response["progress"])
            elif "error" in response:
                raise RuntimeError(response["error"])
            else:
                result = response
        if proc.wait() or not result:
            raise RuntimeError("Cannot contact the live installer service.")
    return result

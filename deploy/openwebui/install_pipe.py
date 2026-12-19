"""Install or update the KYBELE · SIBiLS pipe in a running Open WebUI.

Run inside the Open WebUI container, which is inside the trust boundary:

    sudo docker cp deploy/openwebui/kybele_sibils_pipe.py kybele-open-webui:/tmp/
    sudo docker cp deploy/openwebui/install_pipe.py kybele-open-webui:/tmp/
    sudo docker exec kybele-open-webui python3 /tmp/install_pipe.py admin@kybele.local

It signs in as the admin by presenting the trusted email header to the
container directly (never through nginx), creates the function or updates it,
and makes sure it is active.
"""

import os
import sys

import httpx

FUNCTION_ID = "kybele_sibils"
SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kybele_sibils_pipe.py")
BASE = "http://localhost:8080"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: install_pipe.py <admin email>")
    header = os.environ.get("WEBUI_AUTH_TRUSTED_EMAIL_HEADER")
    if not header:
        sys.exit("WEBUI_AUTH_TRUSTED_EMAIL_HEADER is not set: trusted-header mode is off")
    origin = os.environ.get("WEBUI_URL", BASE)
    with httpx.Client(base_url=BASE, timeout=60, headers={"Origin": origin}) as c:
        r = c.post("/api/v1/auths/signin", headers={header: sys.argv[1]}, json={"email": "", "password": ""})
        r.raise_for_status()
        if r.json().get("role") != "admin":
            sys.exit(f"{sys.argv[1]} is not an admin")
        token = r.json().get("token") or c.cookies.get("token")
        c.headers["Authorization"] = f"Bearer {token}"

        content = open(SOURCE, encoding="utf-8").read()
        form = {
            "id": FUNCTION_ID,
            "name": "KYBELE · SIBiLS literature",
            "content": content,
            "meta": {"description": "SIBiLS QA answers with sources, plus a local summary of that evidence."},
        }
        existing = c.get(f"/api/v1/functions/id/{FUNCTION_ID}")
        if existing.status_code == 200 and existing.json():
            r = c.post(f"/api/v1/functions/id/{FUNCTION_ID}/update", json=form)
            action = "updated"
        else:
            r = c.post("/api/v1/functions/create", json=form)
            action = "created"
        if r.status_code >= 400:
            sys.exit(f"{action} failed: HTTP {r.status_code} {r.text[:500]}")
        fn = r.json()
        if not fn.get("is_active"):
            fn = c.post(f"/api/v1/functions/id/{FUNCTION_ID}/toggle").json()
        print(f"{action} {FUNCTION_ID}; active={fn.get('is_active')}")


if __name__ == "__main__":
    main()

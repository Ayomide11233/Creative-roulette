"""Try the review endpoints end to end without any UI.

    python -m scripts.review_api_check --email you@example.com --password '...' --project <project-uuid>

Signs in, checks that reviews can run, requests one, then polls and prints
progress until it finishes. The API must be running (uvicorn app.main:app).
"""

import argparse
import sys
import time

import httpx


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://localhost:8000/api")
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--timeout", type=int, default=900, help="seconds to wait for the review")
    args = ap.parse_args()

    with httpx.Client(base_url=args.api, timeout=30.0) as http:
        login = http.post("/auth/login", json={"email": args.email, "password": args.password})
        if login.status_code != 200:
            print("Sign-in failed:", login.json().get("detail", login.text))
            return 1
        http.headers["Authorization"] = f"Bearer {login.json()['access_token']}"

        st = http.get("/review/status").json()
        print(f"Review status: available={st['available']} model={st['model']}")
        if not st["available"]:
            print("Reason:", st["reason"])
            return 1

        resp = http.post(f"/projects/{args.project}/evaluations")
        if resp.status_code not in (200, 202):
            print(f"Request failed ({resp.status_code}):", resp.json().get("detail", resp.text))
            return 1
        ev = resp.json()
        print(f"Review {ev['id']} accepted (status: {ev['status']}, attempt {ev['attempt']})")

        last = None
        deadline = time.time() + args.timeout
        while time.time() < deadline:
            ev = http.get(f"/evaluations/{ev['id']}").json()
            line = f"{ev['status']}" + (f" · {ev['progress']}" if ev.get("progress") else "")
            if ev.get("queue_position"):
                line += f" · {ev['queue_position']} ahead"
            if line != last:
                print(" ·", line, flush=True)
                last = line
            if ev["status"] not in ("queued", "running"):
                break
            time.sleep(2)
        else:
            print("Still running after the timeout; check GET /evaluations/<id> later.")
            return 1

        if ev["status"] != "complete":
            print(f"Finished as {ev['status']}: {ev.get('error')}")
            return 1
        print(f"\n{ev['overall_score']}/100 · {ev['band_label']} · confidence {ev['confidence']} ({ev['seconds']}s)")
        for c in ev["criteria"]:
            if c["applicable"]:
                print(f"  {c['label']:<22} {c['score']:>3}  ({c['confidence']})")
        print("\nVerdict:", ev["verdict"])

        history = http.get(f"/projects/{args.project}/evaluations").json()
        print(f"\nSaved reviews for this project: {len(history)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

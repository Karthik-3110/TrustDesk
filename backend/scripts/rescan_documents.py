"""Rescan explicitly selected versions via the authenticated local API."""

import argparse
import getpass
import json
import re
from http.client import HTTPConnection, HTTPException


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("organization")
    parser.add_argument("documents", nargs="+")
    parser.add_argument(
        "--apply", action="store_true", help="Run the scans. Default is preview only."
    )
    args = parser.parse_args()
    ids = list(dict.fromkeys(args.documents))
    if len(ids) > 50 or not all(
        re.fullmatch(r"[a-zA-Z0-9_-]{1,20}", x) for x in [args.organization, *ids]
    ):
        parser.error("Use one organization ID and up to 50 document IDs.")
    headers = {
        "Authorization": "Bearer "
        + getpass.getpass("Firebase ID token for local TrustDesk: ").strip()
    }

    def request(method, path):
        conn = HTTPConnection("127.0.0.1", 8000, timeout=300)
        try:
            conn.request(method, path, headers=headers)
            response = conn.getresponse()
            if response.status != 200:
                raise SystemExit(
                    f"Stopped on HTTP {response.status}. Earlier committed scans remain in effect."
                )
            return json.load(response)
        except (OSError, HTTPException, ValueError):
            raise SystemExit(
                "API unavailable or invalid response. Check scan history before retrying."
            ) from None
        finally:
            conn.close()

    for doc in ids:
        path = f"/api/organizations/{args.organization}/documents/{doc}"
        meta = request("GET", path + "/security-report")
        print(
            doc,
            meta["version_id"],
            (meta["report"] or {}).get("final_decision", "unscanned"),
        )
        if args.apply:
            report = request("POST", path + "/rescan?version=" + meta["version_id"])
            print(doc, report["sentinel"]["model_version"], report["final_decision"])
            if report["processing_status"] in ("FAILED", "PENDING"):
                raise SystemExit("Check scanner availability before continuing.")


if __name__ == "__main__":
    main()

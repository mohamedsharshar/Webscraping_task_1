"""
Test downloading an attachment using a session (to capture cookies/form_key).
"""
import sys

import requests


def main():
    download_url = sys.argv[1]
    referer = sys.argv[2] if len(sys.argv) > 2 else "https://electric-house.com/en/"

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        }
    )

    home = session.get(referer, timeout=30)
    print("home status:", home.status_code)
    print("cookies after home:", session.cookies.get_dict())

    resp = session.get(
        download_url,
        headers={"Referer": referer},
        timeout=30,
        allow_redirects=True,
    )
    print("download status:", resp.status_code)
    print("final url:", resp.url)
    print("history:", [(r.status_code, r.headers.get("location")) for r in resp.history])
    print("content-type:", resp.headers.get("content-type"))
    if resp.headers.get("content-disposition"):
        print("content-disposition:", resp.headers["content-disposition"])
    print("first bytes:", resp.content[:200])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/download_with_session.py <url> [referer]")
        sys.exit(1)
    main()


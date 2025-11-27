"""
Fetch an attachment download URL and show the final resolved location.

Usage:
    python scripts/resolve_attachment.py <download_url> [referer_url]
"""
import sys

import requests


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/resolve_attachment.py <download_url> [referer_url]")
        sys.exit(1)

    download_url = sys.argv[1]
    referer = sys.argv[2] if len(sys.argv) > 2 else "https://electric-house.com/en/"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Referer": referer,
        "Accept": "*/*",
        "Store": "default",
    }

    resp = requests.get(
        download_url,
        headers=headers,
        timeout=30,
        allow_redirects=True,
    )

    print("status:", resp.status_code)
    print("final_url:", resp.url)
    print("content-type:", resp.headers.get("content-type"))
    disposition = resp.headers.get("content-disposition")
    if disposition:
        print("content-disposition:", disposition)
    print("history:", [(r.status_code, r.headers.get("location")) for r in resp.history])
    print("first-bytes:", resp.content[:200])


if __name__ == "__main__":
    main()


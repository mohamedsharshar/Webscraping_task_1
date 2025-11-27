"""
Simple helper to GET a URL and print the first bytes.

Usage:
    python scripts/request_url.py <url>
"""
import sys

import requests


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/request_url.py <url>")
        sys.exit(1)

    url = sys.argv[1]
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    }
    resp = requests.get(url, headers=headers, timeout=30)
    print("status:", resp.status_code)
    print("content-type:", resp.headers.get("content-type"))
    sample = resp.content[:200]
    print("body sample:", sample)


if __name__ == "__main__":
    main()


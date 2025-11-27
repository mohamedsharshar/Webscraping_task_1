"""
Fetch the amfile attachment list for a given product id.

Usage:
    python scripts/get_amfile_index.py <product_id>
"""
import json
import sys

import requests


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/get_amfile_index.py <product_id>")
        sys.exit(1)

    product_id = sys.argv[1]
    url = f"https://electric-house.com/en/amfile/file/index/product/{product_id}/"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept": "application/json,text/html",
        "Referer": f"https://electric-house.com/en/product/{product_id}/",
        "X-Requested-With": "XMLHttpRequest",
    }

    resp = requests.get(url, headers=headers, timeout=30)
    print("status:", resp.status_code)
    print("content-type:", resp.headers.get("content-type"))
    text = resp.text.strip()
    try:
        data = resp.json()
        print(json.dumps(data, indent=2))
    except ValueError:
        print("raw:", text[:500])


if __name__ == "__main__":
    main()


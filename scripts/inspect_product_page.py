"""
Quick helper to fetch a product page and list any PDF/amfile links that appear.

Usage:
    python scripts/inspect_product_page.py <product_url>
"""
import re
import sys

import requests


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/inspect_product_page.py <product_url>")
        sys.exit(1)

    url = sys.argv[1]
    resp = requests.get(url, timeout=30)
    print(f"Status: {resp.status_code}")
    if resp.status_code != 200:
        return

    html = resp.text
    lowered = html.lower()
    print(f"Contains 'amfile': {'amfile' in lowered}")

    hrefs = re.findall(r'href=["\\\']([^"\\\']+)["\\\']', html, flags=re.IGNORECASE)
    links = [
        href for href in hrefs if ".pdf" in href.lower() or "amfile" in href.lower()
    ]

    print("Attachment-like links found:")
    for link in links:
        print(" ", link)


if __name__ == "__main__":
    main()


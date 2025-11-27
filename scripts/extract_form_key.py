"""
Fetch a page and extract Magento form_key value.
"""
import re
import sys

import requests


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/extract_form_key.py <page_url>")
        sys.exit(1)

    url = sys.argv[1]
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=30)
    print("status:", resp.status_code)
    match = re.search(r'name="form_key"\s+value="([^"]+)"', resp.text)
    if match:
        print("form_key:", match.group(1))
    else:
        script_match = re.search(r'"formKey":"([^"]+)"', resp.text)
        if script_match:
            print("form_key:", script_match.group(1))
        else:
            print("form_key not found")


if __name__ == "__main__":
    main()


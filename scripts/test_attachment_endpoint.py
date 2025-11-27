import sys
import requests


def main():
    product_id = sys.argv[1] if len(sys.argv) > 1 else "63495"
    url = f"https://electric-house.com/en/amfile/file/download/file/{product_id}/"
    headers = {
        "User-Agent": "Mozilla/5.0",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://electric-house.com/en/",
    }
    resp = requests.get(url, headers=headers, timeout=30)
    print("status:", resp.status_code)
    print("content-type:", resp.headers.get("content-type"))
    text = resp.text
    print("body-preview:", text[:200])


if __name__ == "__main__":
    main()


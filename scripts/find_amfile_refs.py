import sys
import re
import requests


def main():
    url = sys.argv[1]
    resp = requests.get(url, timeout=30)
    print("status:", resp.status_code)
    matches = sorted(set(re.findall(r"amfile[^\\\"'\\s]+", resp.text)))
    for m in matches[:20]:
        print(m)
    print("total matches:", len(matches))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/find_amfile_refs.py <product_url>")
        sys.exit(1)
    main()


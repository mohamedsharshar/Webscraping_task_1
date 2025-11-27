"""
Fetch a single product via Electric House GraphQL and dump amfiles info.

Usage:
    python scripts/show_product_amfiles.py <SKU>
"""
import json
import sys

import requests

GRAPHQL_URL = "https://electric-house.com/en/graphql"

QUERY = """
query ProductBySku($sku: String!) {
  products(filter: { sku: { eq: $sku } }) {
    items {
      id
      sku
      name
      amfiles {
        file_id
        filename
        label
        url
        icon_url
        icon_alt
        size
      }
      description {
        html
      }
      short_description {
        html
      }
    }
  }
}
"""


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/show_product_amfiles.py <SKU>")
        sys.exit(1)

    sku = sys.argv[1]
    payload = {"query": QUERY, "variables": {"sku": sku}}

    resp = requests.post(
        GRAPHQL_URL,
        json=payload,
        headers={"Content-Type": "application/json", "Store": "default"},
        timeout=30,
    )
    print(f"Status: {resp.status_code}")
    data = resp.json()
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()


"""
Pull a few pages from the Electric House GraphQL endpoint and measure how
many products expose amfiles in the API response.

Usage:
    python scripts/analyze_graphql_amfiles.py [pages] [page_size]
Defaults: pages=3, page_size=100
"""
import json
import sys

import requests

GRAPHQL_URL = "https://electric-house.com/en/graphql"

QUERY = """
query GetProducts($pageSize: Int!, $currentPage: Int!) {
  products(search: "", pageSize: $pageSize, currentPage: $currentPage) {
    items {
      sku
      name
      amfiles {
        file_id
        url
      }
    }
    page_info {
      total_pages
      current_page
    }
  }
}
"""


def main():
    pages = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    page_size = int(sys.argv[2]) if len(sys.argv) > 2 else 100

    total_products = 0
    products_with_amfiles = 0

    for page in range(1, pages + 1):
        resp = requests.post(
            GRAPHQL_URL,
            json={"query": QUERY, "variables": {"pageSize": page_size, "currentPage": page}},
            headers={"Content-Type": "application/json", "Store": "default"},
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        if "errors" in data:
            print("GraphQL errors:", data["errors"])
            break

        products = data.get("data", {}).get("products")
        if not products:
            print("No products object in response:", json.dumps(data, indent=2))
            break

        items = products["items"]
        for item in items:
            total_products += 1
            if item.get("amfiles"):
                products_with_amfiles += 1

        ratio = (products_with_amfiles / total_products) if total_products else 0
        print(
            f"Fetched page {page}: {len(items)} items, "
            f"{products_with_amfiles}/{total_products} so far ({ratio:.1%})"
        )

    print("=" * 40)
    if total_products:
        summary_ratio = products_with_amfiles / total_products
        print(
            f"GraphQL coverage summary: {products_with_amfiles}/{total_products} products "
            f"({summary_ratio:.1%}) expose amfiles in the API."
        )
    else:
        print("No products fetched; cannot compute coverage.")


if __name__ == "__main__":
    main()


"""
List products whose SKU matches a LIKE pattern.

Usage:
    python scripts/list_products_like.py <pattern>
The pattern can include SQL wildcard characters (% and _).
"""
import os
import sys

import psycopg2


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/list_products_like.py <pattern>")
        sys.exit(1)

    pattern = sys.argv[1]

    conn = psycopg2.connect(
        dbname=os.getenv("DB_NAME", "scraper_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "5566"),
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
    )

    with conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, sku, product_url
                FROM products
                WHERE sku ILIKE %s
                ORDER BY sku
                LIMIT 20
                """,
                (pattern,),
            )
            rows = cur.fetchall()

    if not rows:
        print("No products matched pattern")
        return

    for row in rows:
        print(f"id={row[0]}, sku={row[1]}, url={row[2]}")


if __name__ == "__main__":
    main()


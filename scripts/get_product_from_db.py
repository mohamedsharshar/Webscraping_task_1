"""
Fetch a single product row from Postgres by SKU and print useful fields.

Usage:
    python scripts/get_product_from_db.py <SKU>
"""
import os
import sys

import psycopg2


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/get_product_from_db.py <SKU>")
        sys.exit(1)

    sku = sys.argv[1]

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
                WHERE sku = %s
                """,
                (sku,),
            )
            row = cur.fetchone()

    if not row:
        print("No product found")
    else:
        print(f"id={row[0]}, sku={row[1]}, url={row[2]}")


if __name__ == "__main__":
    main()


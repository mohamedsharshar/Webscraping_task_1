"""
List attachment URLs stored for a given SKU.

Usage:
    python scripts/list_attachments_for_sku.py <SKU>
"""
import os
import sys

import psycopg2


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/list_attachments_for_sku.py <SKU>")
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
                SELECT a.attachment_url
                FROM attachments a
                JOIN products p ON p.id = a.product_id
                WHERE p.sku = %s
                ORDER BY a.id
                """,
                (sku,),
            )
            rows = cur.fetchall()

    if not rows:
        print("No attachments found for SKU")
        return

    for url, in rows:
        print(url)


if __name__ == "__main__":
    main()


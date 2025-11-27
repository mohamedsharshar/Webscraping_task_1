"""
Utility script to inspect attachment coverage inside the Postgres DB.

Usage:
    python scripts/db_attachment_debug.py
"""
import os

import psycopg2


def get_connection():
    dbname = os.getenv("DB_NAME", "scraper_db")
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "5566")
    host = os.getenv("DB_HOST", "localhost")
    port = int(os.getenv("DB_PORT", "5432"))

    return psycopg2.connect(
        dbname=dbname,
        user=user,
        password=password,
        host=host,
        port=port,
    )


def main():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM attachments")
            total_attachments = cur.fetchone()[0]

            cur.execute("SELECT COUNT(DISTINCT attachment_url) FROM attachments")
            unique_attachments = cur.fetchone()[0]

            cur.execute("SELECT COUNT(DISTINCT product_id) FROM attachments")
            products_with_attachments = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM products")
            total_products = cur.fetchone()[0]

            cur.execute(
                """
                SELECT p.sku, COUNT(a.id) AS attachment_count
                FROM products p
                LEFT JOIN attachments a ON p.id = a.product_id
                GROUP BY p.id
                ORDER BY attachment_count DESC, p.sku
                LIMIT 10
                """
            )
            top_products = cur.fetchall()

            cur.execute(
                """
                SELECT p.sku, p.product_url
                FROM products p
                LEFT JOIN attachments a ON p.id = a.product_id
                WHERE a.id IS NULL
                LIMIT 10
                """
            )
            missing_samples = cur.fetchall()

            cur.execute(
                """
                SELECT attachment_url, COUNT(*) AS cnt
                FROM attachments
                GROUP BY attachment_url
                HAVING COUNT(*) > 1
                ORDER BY cnt DESC
                LIMIT 10
                """
            )
            duplicate_rows = cur.fetchall()

    print(f"Total attachments     : {total_attachments}")
    print(f"Unique attachment URLs: {unique_attachments}")
    if total_products:
        coverage = products_with_attachments / total_products
        print(
            f"Products with attachments: {products_with_attachments}/{total_products} "
            f"({coverage:.1%})"
        )
    print("\nTop products by attachment count:")
    for sku, cnt in top_products:
        print(f"  {sku or 'N/A'} -> {cnt}")

    print("\nSample products missing attachments:")
    for sku, url in missing_samples:
        print(f"  {sku or 'N/A'} -> {url}")

    print("\nDuplicate attachment URLs (url, count):")
    for url, cnt in duplicate_rows:
        print(f"  {cnt}x {url}")


if __name__ == "__main__":
    main()


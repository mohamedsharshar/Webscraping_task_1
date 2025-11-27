import scrapy
import json
import re
from scraper_project.items import ProductItem

class AptoolsSpider(scrapy.Spider):
    name = 'aptools'
    allowed_domains = ['api.aptools.sa', 'aptools.sa']
    
    api_headers = {
        "accept": "application/json, text/plain, */*",
        "content-type": "application/json",
        "referer": "https://aptools.sa/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    }

    def start_requests(self):
        url = "https://api.aptools.sa/getCategories"
        yield scrapy.Request(url, method='POST', headers=self.api_headers, callback=self.parse_categories)

    def parse_categories(self, response):
        self.logger.info("Parsing categories...")
        categories_data = json.loads(response.body)

        for category in categories_data:
            for subcategory in category.get("items", []):
                subcategory_slug = subcategory.get("slug")
                if subcategory_slug:
                    self.logger.info(f"Requesting products for subcategory: {subcategory_slug}")
                    products_list_url = "https://api.aptools.sa/getProductsList"
                    payload = {
                        "page": "1",
                        "limit": "99999",
                        "sort": "views",
                        "slug": subcategory_slug,
                        "filter_stock": "all"
                    }
                    yield scrapy.Request(
                        products_list_url,
                        method='POST',
                        body=json.dumps(payload),
                        headers=self.api_headers,
                        callback=self.parse_product_slugs
                    )

    def parse_product_slugs(self, response):
        products_data = json.loads(response.body)
        product_slugs = [item.get("slug") for item in products_data.get("items", [])]
        
        self.logger.info(f"Found {len(product_slugs)} product slugs. Requesting details...")

        for slug in product_slugs:
            if slug:
                product_url = "https://api.aptools.sa/getProduct"
                payload = {"slug": slug}
                yield scrapy.Request(
                    product_url,
                    method='POST',
                    body=json.dumps(payload),
                    headers=self.api_headers,
                    callback=self.parse_product_info
                )

    def clean_html(self, html_content):
        if html_content is None:
            return ""
        html_content = html_content.replace("&nbsp;", " ")
        return re.sub(r'<.*?>', '', html_content)

    def parse_product_info(self, response):
        data = json.loads(response.body)
        slug = data.get("slug")
        self.logger.info(f"Processing product: {slug}")

        item = ProductItem()
        
        imgs = data.get("imgs", [])
        desc_ar = "\n".join(data.get("bullets_ar", []) or [])
        desc_en = "\n".join(data.get("bullets_en", []) or [])
        
        # --- <<< التعديل هنا: سحب الفئات باللغتين >>> ---
        categories = data.get("categories", [])
        cat_ar = [categories[i].get("title_ar") for i in range(3) if i < len(categories)]
        cat_en = [categories[i].get("title_en") for i in range(3) if i < len(categories)]

        item['name_ar'] = self.clean_html(data.get("title_ar", ""))
        item['name_en'] = self.clean_html(data.get("title_en", ""))
        
        item['long_description_ar'] = f"{self.clean_html(data.get('desc_ar', ''))}\n{desc_ar}\n\n{data.get('specs_ar', '')}".strip()
        item['long_description_en'] = f"{self.clean_html(data.get('desc_en', ''))}\n{desc_en}\n\n{data.get('specs_en', '')}".strip()
        item['short_description_ar'] = self.clean_html(data.get("desc_ar", ""))
        item['short_description_en'] = self.clean_html(data.get("desc_en", ""))

        item['sku'] = data.get("sku", "")
        item['composite_sku'] = data.get("sku", "")

        # --- <<< التعديل هنا: تعبئة حقول الفئات والبراند الجديدة >>> ---
        item['main_category_ar'] = cat_ar[0] if len(cat_ar) > 0 else None
        item['sub_category_ar'] = cat_ar[1] if len(cat_ar) > 1 else None
        item['sub_sub_category_ar'] = cat_ar[2] if len(cat_ar) > 2 else None
        item['main_category_en'] = cat_en[0] if len(cat_en) > 0 else None
        item['sub_category_en'] = cat_en[1] if len(cat_en) > 1 else None
        item['sub_sub_category_en'] = cat_en[2] if len(cat_en) > 2 else None

        item['brand_ar'] = data.get("brand_ar", "")
        item['brand_en'] = data.get("brand_en", "")
        
        price_vat = data.get("vat")
        try:
            item['price'] = float(price_vat) if price_vat is not None else None
        except (ValueError, TypeError):
            item['price'] = None

        stock = data.get("stock")
        try:
            item['stock_quantity'] = int(stock) if stock is not None else None
        except (ValueError, TypeError):
             item['stock_quantity'] = None
        
        item['stock_status'] = "متوفر" if item.get('stock_quantity', 0) > 0 else "غير متوفر"

        item['product_url'] = f"https://aptools.sa/ar/product/{slug}"
        
        item['thumbnail_url'] = imgs[0] if imgs else None
        item['image_urls'] = imgs
        
        item['spider_name'] = self.name
        
        item['weight'] = None
        item['attachment_urls'] = None
        item['video_url'] = None

        yield item
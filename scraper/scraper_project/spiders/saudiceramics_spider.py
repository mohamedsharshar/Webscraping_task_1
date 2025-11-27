import scrapy
import json
import re
from scraper_project.items import ProductItem
from urllib.parse import urljoin

class SaudiCeramicsSpider(scrapy.Spider):
    name = 'saudiceramics'
    allowed_domains = ['shop.saudiceramics.com']
    start_urls = ['https://shop.saudiceramics.com/ar/']
    
    custom_settings = {
        'USER_AGENT': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'COOKIES_ENABLED': True,
        'DOWNLOAD_DELAY': 1,
    }

    def _parse_price(self, price_text):
        if not price_text:
            return None
        price_str = re.search(r'[\d\.]+', price_text.replace(',', ''))
        if price_str:
            try:
                return float(price_str.group(0))
            except (ValueError, TypeError):
                return None
        return None

    def _get_product_json_ld(self, response):
        json_ld_scripts = response.css('script[type="application/ld+json"]::text').getall()
        for script in json_ld_scripts:
            try:
                data = json.loads(script)
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and item.get('@type') == 'Product':
                            return item
                elif isinstance(data, dict) and data.get('@type') == 'Product':
                    return data
            except json.JSONDecodeError:
                continue
        return {}

    def _extract_images(self, response, json_ld):
        image_urls = []
        gallery_script = response.xpath('//script[contains(text(), "mage/gallery/gallery")]/text()').get()
        if gallery_script:
            try:
                gallery_json_str = re.search(r'("data":\s*)(\[.+?\])', gallery_script, re.DOTALL)
                if gallery_json_str:
                    gallery_data = json.loads(gallery_json_str.group(2))
                    for img_data in gallery_data:
                        if img_data.get('full'):
                            image_urls.append(img_data['full'])
            except:
                pass

        if not image_urls and json_ld.get('image'):
            json_images = json_ld.get('image')
            if isinstance(json_images, str):
                image_urls.append(json_images)
            elif isinstance(json_images, list):
                image_urls.extend(json_images)

        og_image = response.css('meta[property="og:image"]::attr(content)').get()
        if og_image:
            image_urls.append(og_image)
            
        if not image_urls:
            image_urls.extend(response.css('.gallery-placeholder img::attr(src)').getall())

        unique_images = []
        seen = set()
        for img_url in image_urls:
            if img_url and img_url.strip():
                clean_url = urljoin(response.url, img_url.strip())
                if clean_url not in seen:
                    seen.add(clean_url)
                    unique_images.append(clean_url)
        return unique_images

    # <<< تم استبدال الدالة القديمة بهذه النسخة الجديدة والمحسّنة
    def _extract_short_description(self, response):
        """
        Extracts a clean short description ONLY from the overview section.
        Handles <div>, <p>, <li>, ignores English-only text and product name.
        """
        # Locate the overview container
        overview = response.css('div.product.attribute.overview div.value')
        if not overview:
            return None  # no overview, return None safely

        # Collect all text types (direct text, paragraphs, and list items)
        texts = []

        # Direct text
        direct_text = overview.xpath('normalize-space(string())').get()
        if direct_text and direct_text.strip():
            texts.append(direct_text.strip())

        # Paragraphs
        paragraphs = overview.css('p::text').getall()
        texts.extend(paragraphs)

        # List items
        list_items = overview.css('li::text').getall()
        texts.extend(list_items)

        # Clean and normalize all
        clean_texts = []
        for t in texts:
            t = re.sub(r'\s+', ' ', t).strip()
            if len(t) > 1:
                clean_texts.append(t)

        # Remove duplicates
        seen = set()
        unique_texts = []
        for t in clean_texts:
            if t not in seen:
                seen.add(t)
                unique_texts.append(t)

        # Join them neatly
        if unique_texts:
            short_desc = ' '.join(unique_texts).strip()

            # Get product name for comparison
            name = self._extract_product_name(response) or ''
            # ✅ Ignore if same as product name or English-only text
            if short_desc.lower().strip() == name.lower().strip():
                return None
            if re.fullmatch(r'[A-Za-z0-9\s\-\.,]+', short_desc):
                return None

            # ✅ If text contains both English and Arabic, prefer Arabic part
            arabic_part = re.findall(r'[\u0600-\u06FF].*', short_desc)
            if arabic_part:
                short_desc = ' '.join(arabic_part).strip()

            # ✅ Ensure final length reasonable
            return short_desc if len(short_desc) > 5 else None

        return None

    def _extract_long_description(self, response):
        table = response.css('div.additional-attributes-wrapper').get()
        if table:
            return table.strip()
        table = response.css('table.additional-attributes').get()
        if table:
            return table.strip()
        table = response.css('table.data.table.additional-attributes').get()
        if table:
            return table.strip()
        table = response.css('.product.info.detailed table').get()
        if table:
            return table.strip()
        table = response.css('#additional table, #tab-additional table').get()
        if table:
            return table.strip()
        table = response.xpath('//table[.//th[contains(text(), "Brand") or contains(text(), "Color")]]').get()
        if table:
            return table.strip()
        return None

    def _extract_product_name(self, response):
        name = response.css('span.base[data-ui-id="page-title-wrapper"]::text').get()
        if name and name.strip():
            return name.strip()
        name = response.css('h1 span.base::text').get()
        if name and name.strip():
            return name.strip()
        name = response.css('.product-info-main span.base::text').get()
        if name and name.strip():
            return name.strip()
        name = response.css('span.base').xpath('string()').get()
        if name and name.strip():
            return name.strip()
        name = response.css('h1.page-title span.base::text').get()
        if name and name.strip():
            return name.strip()
        name_parts = response.css('h1.page-title').xpath('.//text()').getall()
        if name_parts:
            name = ' '.join([p.strip() for p in name_parts if p.strip()])
            if name:
                return name.strip()
        name = response.css('h1.page-title').xpath('string()').get()
        if name and name.strip():
            return name.strip()
        json_ld = self._get_product_json_ld(response)
        if json_ld and json_ld.get('name'):
            return json_ld.get('name').strip()
        name = response.css('meta[property="og:title"]::attr(content)').get()
        if name and name.strip():
            return name.strip()
        title = response.css('title::text').get()
        if title:
            name = re.sub(r'\s*[-|]\s*(Shop|Store|Saudi Ceramics|Buy).*$', '', title, flags=re.I)
            if name and name.strip() and len(name.strip()) > 3:
                return name.strip()
        return None

    def parse(self, response):
        category_links = response.css('nav.navigation a.level-top::attr(href)').getall()
        for link in category_links:
            yield response.follow(link, callback=self.parse_category)

    def parse_category(self, response):
        product_links = response.css('a.product-item-link::attr(href)').getall()
        for link in set(product_links):
            yield response.follow(link, callback=self.parse_product)

        next_page = response.css('a.action.next::attr(href)').get()
        if next_page:
            yield response.follow(next_page, callback=self.parse_category)

    def parse_product(self, response):
        self.logger.info(f"Processing Arabic page: {response.url}")
        json_ld = self._get_product_json_ld(response)
        images = self._extract_images(response, json_ld)
        
        breadcrumbs_ar = response.css('.breadcrumbs .items li:not(:first-child) *::text').getall()
        categories_ar = [cat.strip() for cat in breadcrumbs_ar if cat.strip() and len(cat.strip()) > 1][:-1]

        brand_ar = response.xpath('//th[contains(normalize-space(), "العلامة التجارية") or contains(normalize-space(), "علامة تجارية") or normalize-space()="العلامة التجارية"]/following-sibling::td/text()').get()
        
        weight_text = response.xpath('//th[contains(normalize-space(), "weight") or contains(normalize-space(), "الوزن")]/following-sibling::td/text()').get()
        if not weight_text:
            weight_data = json_ld.get('weight', {})
            if weight_data and isinstance(weight_data, dict):
                weight_value = weight_data.get('value')
                unit_text = weight_data.get('unitText')
                if weight_value and unit_text:
                    weight_text = f"{weight_value} {unit_text}"

        name_ar = self._extract_product_name(response)
        short_desc_ar = self._extract_short_description(response)
        long_desc_ar = self._extract_long_description(response)
        
        arabic_data = {
            'name_ar': name_ar,
            'long_description_ar': long_desc_ar,
            'short_description_ar': short_desc_ar,
            'sku': json_ld.get('sku'),
            'main_category_ar': categories_ar[0] if categories_ar else None,
            'sub_category_ar': categories_ar[1] if len(categories_ar) > 1 else None,
            'sub_sub_category_ar': categories_ar[2] if len(categories_ar) > 2 else None,
            'brand_ar': brand_ar.strip() if brand_ar else 'الخزف السعودي',
            'weight': weight_text.strip() if weight_text else None,
            'image_urls': images,
            'thumbnail_url': images[0] if images else None,
            'video_url': response.css('.fotorama__stage__frame[data-video-url]::attr(data-video-url)').get(),
            'product_url': response.css('link[rel="canonical"]::attr(href)').get() or response.url,
            'attachment_urls': None,
            'spider_name': self.name,
        }

        offers_data = json_ld.get('offers', {})
        offers = offers_data[0] if isinstance(offers_data, list) and offers_data else offers_data
        price = offers.get('price') if isinstance(offers, dict) else None
        if price:
            arabic_data['price'] = float(price)
        else:
            price_text = response.css('[data-price-type="finalPrice"] .price::text').get()
            arabic_data['price'] = self._parse_price(price_text)
            
        availability = offers.get('availability', '').lower() if isinstance(offers, dict) else ''
        if 'instock' in availability:
            arabic_data['stock_status'] = 'متوفر'
        elif 'outofstock' in availability:
            arabic_data['stock_status'] = 'غير متوفر'
        else:
            if response.css('.stock.unavailable'):
                arabic_data['stock_status'] = 'غير متوفر'
            else:
                arabic_data['stock_status'] = 'متوفر'
        
        arabic_data['stock_quantity'] = None
        arabic_data['composite_sku'] = arabic_data['sku']

        english_url = (
            response.css('link[rel="alternate"][hreflang*="en"]::attr(href)').get()
            or response.url.replace('/ar/', '/en/')
        )

        if english_url:
            self.logger.info(f"Following English page: {english_url}")
            yield response.follow(english_url, callback=self.parse_english_product, meta={'arabic_data': arabic_data})
        else:
            self.logger.warning(f"No English URL found for: {response.url}")
            item = ProductItem()
            for key, value in arabic_data.items():
                item[key] = value
            yield item

    def parse_english_product(self, response):
        arabic_data = response.meta['arabic_data']
        item = ProductItem()

        self.logger.info(f"Processing English page: {response.url}")

        for key, value in arabic_data.items():
            item[key] = value

        name_en = self._extract_product_name(response)
        item['name_en'] = name_en
        
        short_desc_en = self._extract_short_description(response)
        long_desc_en = self._extract_long_description(response)
        
        item['short_description_en'] = short_desc_en
        item['long_description_en'] = long_desc_en
        
        breadcrumbs_en = response.css('.breadcrumbs .items li:not(:first-child) *::text').getall()
        categories_en = [cat.strip() for cat in breadcrumbs_en if cat.strip() and len(cat.strip()) > 1][:-1]

        brand_en = response.xpath('//th[normalize-space()="Brand" or contains(normalize-space(), "Brand")]/following-sibling::td/text()').get()

        item['main_category_en'] = categories_en[0] if categories_en else None
        item['sub_category_en'] = categories_en[1] if len(categories_en) > 1 else None
        item['sub_sub_category_en'] = categories_en[2] if len(categories_en) > 2 else None
        item['brand_en'] = brand_en.strip() if brand_en else 'Saudi Ceramics'

        yield item
import scrapy
import json
import re
from scraper_project.items import ProductItem
from urllib.parse import urlparse

class AlayedhosesSpider(scrapy.Spider):
    name = 'alayedhoses'
    allowed_domains = ['alayedhoses.com']
    start_urls = ['https://alayedhoses.com/c/']

    def parse_price(self, price_text):
        if not price_text:
            return None
        price_str = re.search(r'[\d\.]+', price_text.replace(',', ''))
        if price_str:
            try:
                return float(price_str.group(0))
            except (ValueError, TypeError):
                return None
        return None

    def parse(self, response):
        category_links = response.css('.card-header-category a::attr(href)').getall()
        for link in category_links:
            yield response.follow(link, callback=self.parse_category)

    def parse_category(self, response):
        product_links = response.css('.product-item a::attr(href)').getall()
        for link in set(product_links):
            yield response.follow(link, callback=self.parse_arabic_product)

        next_page = response.css('a[rel="next"]::attr(href)').get()
        if next_page:
            yield response.follow(next_page, callback=self.parse_category)

    def populate_item_from_arabic_data(self, item, arabic_data):
        item['name_ar'] = arabic_data.get('name_ar')
        item['short_description_ar'] = arabic_data.get('short_description_ar')
        item['long_description_ar'] = arabic_data.get('long_description_ar')
        item['main_category_ar'] = arabic_data.get('main_category_ar')
        item['sub_category_ar'] = arabic_data.get('sub_category_ar')
        item['sub_sub_category_ar'] = arabic_data.get('sub_sub_category_ar')
        item['brand_ar'] = arabic_data.get('brand_ar')
        item['sku'] = arabic_data.get('sku')
        item['composite_sku'] = item['sku']
        item['weight'] = arabic_data.get('weight')
        item['price'] = arabic_data.get('price')
        item['stock_status'] = arabic_data.get('stock_status')
        item['stock_quantity'] = None
        item['thumbnail_url'] = arabic_data.get('thumbnail_url')
        item['image_urls'] = arabic_data.get('image_urls')
        item['video_url'] = arabic_data.get('video_url')
        item['product_url'] = arabic_data.get('product_url')
        item['attachment_urls'] = None
        item['spider_name'] = self.name
        return item

    def extract_images(self, response):
        image_urls = []
        main_image = response.css('.product-images-container img.carousel-img::attr(src)').get()
        if main_image:
            image_urls.append(main_image)
        slider_images = response.css('#product-images-slick img.carousel-img::attr(src)').getall()
        image_urls.extend(slider_images)
        lazy_images = response.css('#product-images-slick img::attr(data-src)').getall()
        image_urls.extend(lazy_images)
        gallery_thumbs = response.css('.product-gallery img::attr(src), .product-thumbnails img::attr(src)').getall()
        image_urls.extend(gallery_thumbs)
        all_slick_images = response.css('.slick-slide:not(.slick-cloned) img::attr(src)').getall()
        image_urls.extend(all_slick_images)
        try:
            json_str = response.css('script[type="application/ld+json"]::text').get()
            if json_str:
                product_json = json.loads(json_str)
                json_images = product_json.get('image', [])
                if isinstance(json_images, str):
                    image_urls.append(json_images)
                elif isinstance(json_images, list):
                    image_urls.extend(json_images)
        except:
            pass
        og_image = response.css('meta[property="og:image"]::attr(content)').get()
        if og_image:
            image_urls.append(og_image)
        unique_images = []
        seen = set()
        for img in image_urls:
            if img and img.strip():
                clean_img = img.strip().split('?')[0]
                if clean_img not in seen:
                    seen.add(clean_img)
                    unique_images.append(img.strip())
        return unique_images

    def extract_sku(self, response, product_json_ld):
        sku = product_json_ld.get('sku')
        if sku and sku.strip():
            return sku.strip()
        sku_div = response.css('.product-sku::text, div.product-sku::text').get()
        if sku_div:
            return sku_div.strip()
        sku_texts = response.css('*:contains("sku")::text, *:contains("SKU")::text').getall()
        for text in sku_texts:
            match = re.search(r'(?:SKU|sku)[:\s]*([A-Z0-9\-_]+)', text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        sku_data = response.css('[data-product-sku]::attr(data-product-sku), [data-sku]::attr(data-sku)').get()
        if sku_data:
            return sku_data.strip()
        sku_meta = response.css('meta[property="product:retailer_item_id"]::attr(content)').get()
        if sku_meta:
            return sku_meta.strip()
        return None

    # ----------------------------------------------------
    # 🌐 دالة الوصف العربي الجديدة والمحسّنة
    # ----------------------------------------------------
    def extract_short_description_ar(self, response):
        def clean_text(text):
            if not text:
                return None
            text = re.sub(r'(?:مزيد من المعلومات|more information)', '', text, flags=re.I).strip()
            text = ' '.join(text.split())
            if len(text) > 10:
                return text
            return None

        # 1. Primary Target: The <p> tag right after the empty descriptive one.
        desc = response.css('p.text-short-description + p').xpath('string()').get()
        if desc:
            cleaned = clean_text(desc)
            if cleaned:
                return cleaned

        # 2. Meta Tags Fallback
        meta_desc = response.css('meta[name="description"]::attr(content), meta[property="og:description"]::attr(content)').get()
        if meta_desc:
            cleaned = clean_text(meta_desc)
            if cleaned:
                return cleaned
        
        # 3. JSON-LD Fallback
        json_ld_blocks = response.css('script[type="application/ld+json"]::text').getall()
        for block in json_ld_blocks:
            try:
                data = json.loads(block)
                if isinstance(data, dict) and data.get('@type') == 'Product' and 'description' in data:
                    json_desc = data['description']
                    if isinstance(json_desc, str):
                        cleaned = clean_text(json_desc)
                        if cleaned:
                            return cleaned
            except:
                continue

        # 4. Final Fallback: First <p> in the product info column
        desc = response.css('.col-product-info p::text').get()
        if desc:
             cleaned = clean_text(desc)
             if cleaned:
                return cleaned

        return None

    # ----------------------------------------------------
    # 🇬🇧 دالة الوصف الإنجليزي الجديدة والمحسّنة
    # ----------------------------------------------------
    def extract_short_description_en(self, response):
        def clean_text(text):
            if not text:
                return None
            if not re.search(r'[a-zA-Z]', text) or len(text) < 15:
                return None
            if re.search(r'sold more than|items sold', text, flags=re.I):
                return None
            
            text = re.sub(r'(?:more information|show more|read more)', '', text, flags=re.I).strip()
            text = re.sub(r'^\s*description\s*[:]*\s*', '', text, flags=re.I).strip()
            text = ' '.join(text.split())
            return text

        # Primary Strategy: Extract all texts from the main info section and find the first valid description
        # This is robust against variations in <p>, <div>, or <span> tags.
        info_section_texts = response.css('h1 + div.product-features ~ *').xpath('string()').getall()
        
        for text in info_section_texts:
            cleaned = clean_text(text)
            if cleaned:
                # Check it's not a price
                if not re.search(r'^\s*[\d,.]+\s*$', cleaned):
                    return cleaned

        # Fallback 1: Meta Tags
        meta_desc = response.css('meta[name="description"]::attr(content), meta[property="og:description"]::attr(content)').get()
        cleaned = clean_text(meta_desc)
        if cleaned:
            return cleaned
        
        # Fallback 2: JSON-LD
        json_ld_blocks = response.css('script[type="application/ld+json"]::text').getall()
        for block in json_ld_blocks:
            try:
                data = json.loads(block)
                if isinstance(data, dict) and data.get('@type') == 'Product' and 'description' in data:
                    json_desc = data['description']
                    if isinstance(json_desc, str):
                        cleaned = clean_text(json_desc)
                        if cleaned:
                            return cleaned
            except:
                continue

        return None

    # ----------------------------------------------------
    # 📝 دالة الوصف الطويل المصححة
    # ----------------------------------------------------
    def extract_long_description(self, response):
        """
        استخراج الوصف المطول من section#product-description
        """
        # الطريقة الصحيحة: نسحب الـ HTML الكامل من داخل .description-paragrah
        long_desc = response.css('section#product-description .description-paragrah').get()
        if long_desc:
            return long_desc.strip()
        
        # Fallback: لو الـ container كان div مش section
        long_desc = response.css('div#product-description .description-paragrah').get()
        if long_desc:
            return long_desc.strip()
        
        # Fallback: نسحب الـ paragraph اللي جوا
        long_desc = response.css('#product-description .description-paragrah p').get()
        if long_desc:
            return long_desc.strip()
        
        # Fallback: نسحب كل section#product-description
        long_desc = response.css('section#product-description').get()
        if long_desc:
            return long_desc.strip()
        
        # Fallback أخير
        long_desc = response.css('div#product-description').get()
        if long_desc:
            return long_desc.strip()
        
        return None

    def parse_arabic_product(self, response):
        product_json_ld = {}
        # Fallback holder for the first 'Product' type block found
        temp_product_json_ld = {}
        try:
            json_blocks = response.css('script[type="application/ld+json"]::text').getall()
            for block in json_blocks:
                try:
                    data = json.loads(block)
                    if isinstance(data, dict) and data.get('@type') == 'Product':
                        # If it's the first 'Product' block, store it as a fallback
                        if not temp_product_json_ld:
                            temp_product_json_ld = data
                        # The best block is one with 'availability'. Use it and stop searching.
                        offers_data_check = data.get('offers', {})
                        if isinstance(offers_data_check, list):
                            if offers_data_check and 'availability' in offers_data_check[0]:
                                product_json_ld = data
                                break
                        elif isinstance(offers_data_check, dict) and 'availability' in offers_data_check:
                            product_json_ld = data
                            break
                except Exception:
                    continue
            
            # If the loop finished without finding a perfect block, use the fallback.
            if not product_json_ld:
                product_json_ld = temp_product_json_ld
        except Exception:
            pass
            
        image_urls = self.extract_images(response)
        sku = self.extract_sku(response, product_json_ld)
        short_desc_ar = self.extract_short_description_ar(response)
        long_desc_ar = self.extract_long_description(response)
        breadcrumbs_ar = response.css('.breadcrumb .breadcrumb-item:not(:first-child) a::text, .breadcrumb .breadcrumb-item.active::text').getall()
        categories_ar = [cat.strip() for cat in breadcrumbs_ar if cat.strip()]
        thumbnail_url = image_urls[0] if image_urls else None
        if not thumbnail_url:
            thumbnail_url = response.css('.product-main-image img::attr(src)').get()
        
        # تصحيح استخراج الوزن
        weight_text = response.css('.div-product-weight .product-weight::text').get()
        
        arabic_data = {
            'name_ar': product_json_ld.get('name') or response.css('h1::text').get(),
            'short_description_ar': short_desc_ar,
            'long_description_ar': long_desc_ar,
            'main_category_ar': categories_ar[0] if len(categories_ar) > 0 else None,
            'sub_category_ar': categories_ar[1] if len(categories_ar) > 1 else None,
            'sub_sub_category_ar': categories_ar[2] if len(categories_ar) > 2 else None,
            'brand_ar': product_json_ld.get('brand', {}).get('name') if product_json_ld.get('brand') else 'ليات العايد',
            'sku': sku,
            'weight': weight_text.strip() if weight_text else None,
            'thumbnail_url': thumbnail_url,
            'image_urls': image_urls,
            'video_url': response.css('.iframe-video iframe::attr(src)').get(),
            'product_url': response.css('link[rel="canonical"]::attr(href)').get() or response.url,
        }

        # ✅ Robustly handle offers whether it's a dict or a list of dicts
        offers_data = product_json_ld.get('offers')
        offers = {}
        if isinstance(offers_data, list) and offers_data:
            offers = offers_data[0]
        elif isinstance(offers_data, dict):
            offers = offers_data

        if offers.get('price'):
            arabic_data['price'] = float(offers['price'])
        else:
            price_text = response.css('h2.product-formatted-price::text, .product-price::text').get()
            arabic_data['price'] = self.parse_price(price_text)
        
        availability = offers.get('availability', '').lower()
        if not availability:
            arabic_data['stock_status'] = None
        elif 'instock' in availability:
            arabic_data['stock_status'] = 'متوفر'
        else:
            arabic_data['stock_status'] = 'غير متوفر'

        # ✅ Fallback: Check for the 'Add to Cart' button's visibility if JSON fails.
        if arabic_data['stock_status'] is None:
            # The 'product-buttons' div contains the add to cart button.
            # It is hidden with the 'd-none' class when the product is out of stock.
            if response.css('.product-buttons:not(.d-none)'):
                arabic_data['stock_status'] = 'متوفر'
            else:
                arabic_data['stock_status'] = 'غير متوفر'

        english_url = response.css('link[hreflang="en"]::attr(href)').get()
        if english_url:
            yield scrapy.Request(english_url, callback=self.parse_english_product, meta={'arabic_data': arabic_data})
        else:
            item = ProductItem()
            item = self.populate_item_from_arabic_data(item, arabic_data)
            yield item

    def parse_english_product(self, response):
        arabic_data = response.meta['arabic_data']
        short_desc_en = self.extract_short_description_en(response)
        long_desc_en = self.extract_long_description(response)
        breadcrumbs_en = response.css('.breadcrumb .breadcrumb-item:not(:first-child) a::text, .breadcrumb .breadcrumb-item.active::text').getall()
        categories_en = [cat.strip() for cat in breadcrumbs_en if cat.strip()]
        item = ProductItem()
        item = self.populate_item_from_arabic_data(item, arabic_data)
        item['name_en'] = response.css('h1::text').get()
        item['short_description_en'] = short_desc_en if short_desc_en else None
        item['long_description_en'] = long_desc_en
        item['brand_en'] = 'Alayed Hoses'
        item['main_category_en'] = categories_en[0] if len(categories_en) > 0 else None
        item['sub_category_en'] = categories_en[1] if len(categories_en) > 1 else None
        item['sub_sub_category_en'] = categories_en[2] if len(categories_en) > 2 else None
        yield item
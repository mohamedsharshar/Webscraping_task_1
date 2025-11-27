import scrapy
import json
import re
from scraper_project.items import ProductItem
from scrapy.exceptions import CloseSpider

class MadarSpider(scrapy.Spider):
    name = 'madar'
    allowed_domains = ['madar.com']
    start_urls = ['https://www.madar.com/ar_SA/']

    def parse(self, response):
        self.logger.info('Starting to parse main page to find categories.')
        category_links = response.css('nav[aria-label="Main menu"] a[href*=".html"]::attr(href)').getall()
        unique_links = sorted(list(set(category_links)))
        
        self.logger.info(f'Found {len(unique_links)} unique category links.')
        for link in unique_links:
            category_url = response.urljoin(link)
            yield scrapy.Request(category_url, callback=self.parse_category)

    def parse_category(self, response):
        self.logger.info(f'Parsing category page: {response.url}')
        product_links = response.css('a.product-item-link::attr(href)').getall()
        for link in product_links:
            product_url = response.urljoin(link)
            yield scrapy.Request(product_url, callback=self.parse_product)

        next_page = response.css('a.pages-item-next::attr(href)').get()
        if next_page:
            next_page_url = response.urljoin(next_page)
            self.logger.info(f'Found next page: {next_page_url}')
            yield scrapy.Request(next_page_url, callback=self.parse_category)

    def parse_product(self, response):
        script_text = response.xpath("//script[contains(., 'initConfigurableSwatchOptions')]/text()").get()
        
        if script_text:
            self.logger.info(f'Parsing CONFIGURABLE product page: {response.url}')
            yield from self.parse_configurable_product(response, script_text)
        else:
            self.logger.info(f'Parsing SIMPLE product page: {response.url}')
            yield from self.parse_simple_product(response)

    def parse_simple_product(self, response):
        name_ar = response.css('h1.page-title span.base::text').get('').strip()
        if not name_ar:
            self.logger.warning(f"Could not find product name on simple product page: {response.url}")
            return

        price_text = response.css('span[data-price-type="finalPrice"] .price::text').re_first(r'[\d\.,]+')
        if not price_text:
            price_text = response.css('div.price-box span.price::text').re_first(r'[\d\.,]+')
        
        brand_text_ar = response.xpath("//th[contains(text(), 'المصنع')]/following-sibling::td/text()").get('')
        brand_ar = brand_text_ar.strip() if brand_text_ar and brand_text_ar.lower().strip() not in ['madar', 'مدار'] else None

        arabic_data = {
            'base_name_ar': name_ar,
            'short_description_ar': response.css('div.product-description.prose::text').get('').strip(),
            'long_description_ar': response.css('div[data-content-type="html"] article').get(),
            'brand_ar': brand_ar,
            'sku': response.xpath("//div[contains(@class, 'attribute-sku')]//dd/text()").get('').strip(),
            'price': float(price_text.replace(',', '')) if price_text else None,
            'weight': response.xpath("//th[contains(text(), 'Size') or contains(text(), 'الحجم')]/following-sibling::td/text()").get('').strip(),
            'thumbnail_url': response.css('meta[property="og:image"]::attr(content)').get(),
            'image_urls': response.css('#gallery img::attr(src)').getall(),
            'breadcrumbs_ar': response.css('nav.breadcrumbs ol li a span::text').getall()
        }

        english_url = response.xpath('//link[@rel="alternate" and @hreflang="en-sa"]/@href').get()
        if english_url:
            yield scrapy.Request(
                english_url,
                callback=self.parse_simple_english_page,
                meta={'arabic_data': arabic_data}
            )
        else:
            yield self.create_simple_item(response, arabic_data, {})

    def parse_simple_english_page(self, response):
        arabic_data = response.meta['arabic_data']
        brand_text_en = response.xpath("//th[contains(text(), 'Manufacturer')]/following-sibling::td/text()").get('')
        brand_en = brand_text_en.strip() if brand_text_en and brand_text_en.lower().strip() != 'madar' else None

        english_data = {
            'base_name_en': response.css('h1.page-title span.base::text').get('').strip(),
            'short_description_en': response.css('div.product-description.prose::text').get('').strip(),
            'long_description_en': response.css('div[data-content-type="html"] article').get(),
            'brand_en': brand_en,
            'breadcrumbs_en': response.css('nav.breadcrumbs ol li a span::text').getall()
        }
        yield self.create_simple_item(response, arabic_data, english_data)

    def create_simple_item(self, response, arabic_data, english_data):
        item = ProductItem()
        item['name_ar'] = arabic_data['base_name_ar']
        item['name_en'] = english_data.get('base_name_en')
        item['short_description_ar'] = arabic_data['short_description_ar']
        item['long_description_ar'] = arabic_data['long_description_ar']
        item['short_description_en'] = english_data.get('short_description_en')
        item['long_description_en'] = english_data.get('long_description_en')
        item['sku'] = arabic_data['sku']
        item['composite_sku'] = arabic_data['sku']
        
        breadcrumbs_ar = arabic_data.get('breadcrumbs_ar', [])
        if len(breadcrumbs_ar) > 1:
            item['main_category_ar'] = breadcrumbs_ar[1].strip()
            item['sub_category_ar'] = breadcrumbs_ar[2].strip() if len(breadcrumbs_ar) > 2 else None
            item['sub_sub_category_ar'] = breadcrumbs_ar[3].strip() if len(breadcrumbs_ar) > 3 else None
            
        breadcrumbs_en = english_data.get('breadcrumbs_en', [])
        if len(breadcrumbs_en) > 1:
            item['main_category_en'] = breadcrumbs_en[1].strip()
            item['sub_category_en'] = breadcrumbs_en[2].strip() if len(breadcrumbs_en) > 2 else None
            item['sub_sub_category_en'] = breadcrumbs_en[3].strip() if len(breadcrumbs_en) > 3 else None

        item['brand_ar'] = arabic_data.get('brand_ar')
        item['brand_en'] = english_data.get('brand_en')
        item['price'] = arabic_data.get('price')
        item['weight'] = arabic_data.get('weight') or None
        item['stock_status'] = "متوفر"
        item['stock_quantity'] = None
        item['product_url'] = response.url.split('#')[0].replace('/en_SA/', '/ar_SA/')
        item['thumbnail_url'] = arabic_data['thumbnail_url']
        item['image_urls'] = [response.urljoin(url) for url in arabic_data.get('image_urls', []) if url]
        item['spider_name'] = self.name
        
        yield item
        
    def parse_configurable_product(self, response, script_text):
        json_match = re.search(r'initConfigurableOptions\(\s*\'\d+\',\s*(\{.*?\})\s*\);', script_text, re.DOTALL)
        if not json_match: return
        config_data = json.loads(json_match.group(1))

        gallery_thumb_urls = response.css('div[x-ref="jsThumbSlides"] img::attr(src)').getall()
        additional_full_images = []
        for thumb_url in gallery_thumb_urls:
            full_url = re.sub(r'/cache/[a-zA-Z0-9]+/[^/]+/[^/]+/', '/', thumb_url)
            additional_full_images.append(response.urljoin(full_url))

        brand_ar = None
        brand_from_json_ld = response.xpath('//script[@type="application/ld+json" and contains(., \'"@type":"Product"\')]/text()').get()
        if brand_from_json_ld:
            try:
                json_ld = json.loads(brand_from_json_ld)
                brand_name = json_ld.get('brand', {}).get('name')
                if brand_name and brand_name.lower().strip() not in ['madar', 'مدار']:
                    brand_ar = brand_name
            except: pass
        if not brand_ar:
            brand_text_ar = response.xpath("//th[contains(text(), 'المصنع')]/following-sibling::td/text()").get()
            if brand_text_ar and brand_text_ar.lower().strip() not in ['madar', 'مدار']:
                brand_ar = brand_text_ar.strip()

        arabic_data = {
            'base_name_ar': response.css('h1.page-title span.base::text').get('').strip(),
            'short_description_ar': response.css('div.product-description.prose::text').get('').strip(),
            'long_description_ar': response.css('div[data-content-type="html"] article').get(),
            'brand_ar': brand_ar,
            'config_data': config_data,
            'additional_full_images': additional_full_images,
            'breadcrumbs_ar': response.css('nav.breadcrumbs ol li a span::text').getall()
        }
        
        english_url = response.xpath('//link[@rel="alternate" and @hreflang="en-sa"]/@href').get()
        if english_url:
            yield scrapy.Request(english_url, callback=self.parse_configurable_english_page, meta={'arabic_data': arabic_data})
        else:
            self.logger.warning(f"No English version found for {response.url}. Processing with Arabic data only.")
            yield from self.process_variations(response, arabic_data, {})

    def parse_configurable_english_page(self, response):
        self.logger.info(f'Parsing English product page: {response.url}')
        arabic_data = response.meta['arabic_data']
        
        english_option_labels = {}
        script_text_en = response.xpath("//script[contains(., 'initConfigurableSwatchOptions')]/text()").get()
        if script_text_en:
            json_match_en = re.search(r'initConfigurableOptions\(\s*\'\d+\',\s*(\{.*?\})\s*\);', script_text_en, re.DOTALL)
            if json_match_en:
                try:
                    config_data_en = json.loads(json_match_en.group(1))
                    for attr_id, attr_data in config_data_en.get('attributes', {}).items():
                        for option in attr_data.get('options', []):
                            english_option_labels[option['id']] = {'label': attr_data['label'], 'value': option['label']}
                except json.JSONDecodeError:
                    self.logger.warning(f"Could not parse English JSON on {response.url}")
        
        brand_text_en = response.xpath("//th[contains(text(), 'Manufacturer')]/following-sibling::td/text()").get('')
        brand_en = brand_text_en.strip() if brand_text_en and brand_text_en.lower().strip() != 'madar' else None

        english_data = {
            'base_name_en': response.css('h1.page-title span.base::text').get('').strip(),
            'short_description_en': response.css('div.product-description.prose::text').get('').strip(),
            'long_description_en': response.css('div[data-content-type="html"] article').get(),
            'option_labels': english_option_labels,
            'brand_en': brand_en,
            'breadcrumbs_en': response.css('nav.breadcrumbs ol li a span::text').getall()
        }
        yield from self.process_variations(response, arabic_data, english_data)

    def process_variations(self, response, arabic_data, english_data):
        config_data = arabic_data['config_data']
        
        arabic_option_labels = {}
        for attr_id, attr_data in config_data.get('attributes', {}).items():
            for option in attr_data.get('options', []):
                arabic_option_labels[option['id']] = {'label': attr_data['label'], 'value': option['label']}

        product_index, sku_map, price_map, images_map = (config_data.get(k, {}) for k in ['index', 'sku', 'optionPrices', 'images'])

        if not product_index: return

        for product_id, options in product_index.items():
            item = ProductItem()
            
            ar_option_details, en_option_details = [], []
            variation_sku_parts = [sku_map.get(product_id, '')]
            
            for attr_id, option_id in options.items():
                if option_id in arabic_option_labels:
                    ar_label_info = arabic_option_labels[option_id]
                    ar_option_details.append(f"{ar_label_info['label']}: {ar_label_info['value']}")
                
                english_labels = english_data.get('option_labels', {})
                if option_id in english_labels:
                    en_label_info = english_labels[option_id]
                    en_option_details.append(f"{en_label_info['label']}: {en_label_info['value']}")
                else:
                    if option_id in arabic_option_labels:
                         en_option_details.append(arabic_option_labels[option_id]['value'])

                variation_sku_parts.append(str(option_id))
            
            item['name_ar'] = f"{arabic_data['base_name_ar']} ({' - '.join(ar_option_details)})" if ar_option_details else arabic_data['base_name_ar']
            base_name_en = english_data.get('base_name_en', arabic_data['base_name_ar'])
            item['name_en'] = f"{base_name_en} ({' - '.join(en_option_details)})" if en_option_details else base_name_en
            
            item['short_description_ar'] = arabic_data['short_description_ar']
            item['long_description_ar'] = arabic_data['long_description_ar']
            item['short_description_en'] = english_data.get('short_description_en')
            item['long_description_en'] = english_data.get('long_description_en')

            item['sku'] = sku_map.get(product_id)
            item['composite_sku'] = '-'.join(filter(None, variation_sku_parts))
            
            breadcrumbs_ar = arabic_data.get('breadcrumbs_ar', [])
            if len(breadcrumbs_ar) > 1:
                item['main_category_ar'] = breadcrumbs_ar[1].strip()
                item['sub_category_ar'] = breadcrumbs_ar[2].strip() if len(breadcrumbs_ar) > 2 else None
                item['sub_sub_category_ar'] = breadcrumbs_ar[3].strip() if len(breadcrumbs_ar) > 3 else None

            breadcrumbs_en = english_data.get('breadcrumbs_en', [])
            if len(breadcrumbs_en) > 1:
                item['main_category_en'] = breadcrumbs_en[1].strip()
                item['sub_category_en'] = breadcrumbs_en[2].strip() if len(breadcrumbs_en) > 2 else None
                item['sub_sub_category_en'] = breadcrumbs_en[3].strip() if len(breadcrumbs_en) > 3 else None

            item['brand_ar'] = arabic_data.get('brand_ar')
            item['brand_en'] = english_data.get('brand_en')
            
            price_info = price_map.get(product_id)
            item['price'] = price_info.get('finalPrice', {}).get('amount') if price_info else None
            
            item['stock_status'] = "متوفر"
            item['stock_quantity'] = None

            unique_params = '&'.join([f"{attr_id}={opt_id}" for attr_id, opt_id in options.items()])
            item['product_url'] = f"{response.url.split('#')[0].replace('/en_SA/', '/ar_SA/')}#{unique_params}"

            json_images = []
            if isinstance(images_map, dict):
                json_images = [img['full'] for img in images_map.get(product_id, [])]
            
            all_images = set(json_images + arabic_data['additional_full_images'])
            item['image_urls'] = [url for url in list(all_images) if url]
            item['thumbnail_url'] = item['image_urls'][0] if item['image_urls'] else None
            
            item['spider_name'] = self.name
            
            yield item
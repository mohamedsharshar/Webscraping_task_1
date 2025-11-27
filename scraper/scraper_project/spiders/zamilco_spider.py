import scrapy
from scraper_project.items import ProductItem
import re
from bs4 import BeautifulSoup

class ZamilcoSpider(scrapy.Spider):
    name = 'zamilco'
    allowed_domains = ['store.zamilco.com']
    start_urls = ['https://store.zamilco.com/']

    def parse(self, response):
        self.logger.info("Parsing main page for category links...")
        category_links = response.css('.container-megamenu a::attr(href)').getall()
        for link in set(category_links):
            if link and not link.startswith('#') and 'route=information' not in link and 'route=account' not in link and 'partners.zamilco' not in link:
                yield response.follow(link, callback=self.parse_category)

    def parse_category(self, response):
        self.logger.info(f"Parsing category page: {response.url}")
        product_links = response.css('.product-item-container .right-block h4 a::attr(href)').getall()
        for link in product_links:
            yield response.follow(link, callback=self.parse_product)

        next_page = response.css('ul.pagination li.active + li a::attr(href)').get()
        if next_page:
            yield response.follow(next_page, callback=self.parse_category)

    def parse_product(self, response):
        self.logger.info(f"Parsing AR product page: {response.url}")

        soup = BeautifulSoup(response.text, 'html.parser')
        long_desc_div = soup.select_one('#tab-description')
        if long_desc_div:
            download_header = long_desc_div.find('h3', string=re.compile(r'تحميل بروشور|Download'))
            if download_header:
                next_ul = download_header.find_next('ul')
                if next_ul:
                    next_ul.decompose()
                download_header.decompose()
            long_description_ar = str(long_desc_div)
        else:
            long_description_ar = None

        breadcrumbs_ar = response.css('.breadcrumb li a::text').getall()
        cats_ar = [cat.strip() for cat in breadcrumbs_ar if cat.strip() and 'fa-home' not in cat]
        
        sku_text_raw = ''.join(response.css('.model ::text').getall()).strip()
        sku = sku_text_raw.split(':')[-1].strip() if ':' in sku_text_raw else sku_text_raw
        
        stock_text_raw = ''.join(response.css('.stock ::text').getall()).strip()
        stock_text = stock_text_raw.split(':')[-1].strip() if ':' in stock_text_raw else stock_text_raw
        stock_status_ar = "متوفر" if "in stock" in stock_text.lower() or "متوفر" in stock_text else "غير متوفر"

        # --- <<< تعديل: منطق جديد وموثوق لسحب كل الصور >>> ---
        # 1. الحصول على الصورة الرئيسية عالية الدقة
        thumbnail_url = response.css('.large-image img::attr(data-zoom-image)').get() or response.css('.large-image img::attr(src)').get()
        
        # 2. إنشاء مجموعة (set) لتجنب التكرار ووضع الصورة الرئيسية فيها
        all_image_urls = set()
        if thumbnail_url:
            all_image_urls.add(thumbnail_url)
        
        # 3. الحصول على جميع الصور الإضافية من معرض الصور السفلي وإضافتها للمجموعة
        additional_images = response.css('#thumb-slider .thumbnail a::attr(data-image)').getall()
        for img in additional_images:
            all_image_urls.add(img)

        arabic_data = {
            'name_ar': response.css('.title-product h1::text').get(),
            'short_description_ar': response.css('meta[name="description"]::attr(content)').get(),
            'long_description_ar': long_description_ar,
            'sku': sku,
            'brand_ar': response.css('.brand a span::text').get(),
            'main_category_ar': cats_ar[0] if len(cats_ar) > 0 else None,
            'sub_category_ar': cats_ar[1] if len(cats_ar) > 1 else None,
            'sub_sub_category_ar': cats_ar[2] if len(cats_ar) > 2 else None,
            'stock_status': stock_status_ar,
            'thumbnail_url': thumbnail_url,
            'video_url': response.css('#tab-description iframe[src*="youtube.com"]::attr(src)').get(),
            'image_urls': list(all_image_urls), # إرسال كل الصور للـ pipeline
            'attachment_urls': self.extract_attachment_urls(response)
        }
        
        price_content = response.css('meta[property="product:price:amount"]::attr(content)').get()
        try:
            arabic_data['price'] = float(price_content) if price_content else 0.0
        except (ValueError, TypeError):
            arabic_data['price'] = 0.0

        english_url = response.css("link[rel='alternate'][hreflang='en']::attr(href)").get()
        if english_url:
            yield response.follow(
                english_url,
                callback=self.parse_english_page,
                meta={'arabic_data': arabic_data}
            )
        else:
            self.logger.warning(f"No English page found for: {response.url}")
            yield self.create_item(response, arabic_data, {})

    def parse_english_page(self, response):
        self.logger.info(f"Parsing EN product page: {response.url}")
        arabic_data = response.meta['arabic_data']

        breadcrumbs_en = response.css('.breadcrumb li a::text').getall()
        cats_en = [cat.strip() for cat in breadcrumbs_en if cat.strip() and 'fa-home' not in cat]

        soup = BeautifulSoup(response.text, 'html.parser')
        long_desc_div_en = soup.select_one('#tab-description')
        if long_desc_div_en:
            download_header = long_desc_div_en.find('h3', string=re.compile(r'تحميل بروشور|Download'))
            if download_header:
                next_ul = download_header.find_next('ul')
                if next_ul:
                    next_ul.decompose()
                download_header.decompose()
            long_description_en = str(long_desc_div_en)
        else:
            long_description_en = None

        english_data = {
            'name_en': response.css('.title-product h1::text').get(),
            'short_description_en': response.css('meta[name="description"]::attr(content)').get(),
            'long_description_en': long_description_en,
            'brand_en': response.css('.brand a span::text').get(),
            'main_category_en': cats_en[0] if len(cats_en) > 0 else None,
            'sub_category_en': cats_en[1] if len(cats_en) > 1 else None,
            'sub_sub_category_en': cats_en[2] if len(cats_en) > 2 else None,
        }

        yield self.create_item(response, arabic_data, english_data)

    def extract_attachment_urls(self, response):
        attachment_links = response.css('#tab-description a[href*=".pdf"]::attr(href)').getall()
        return [response.urljoin(link) for link in set(attachment_links)]

    def create_item(self, response, arabic_data, english_data):
        item = ProductItem()

        item['name_ar'] = arabic_data.get('name_ar', '').strip() if arabic_data.get('name_ar') else None
        item['short_description_ar'] = arabic_data.get('short_description_ar', '').strip() if arabic_data.get('short_description_ar') else None
        item['long_description_ar'] = arabic_data.get('long_description_ar', '').strip() if arabic_data.get('long_description_ar') else None
        item['sku'] = arabic_data.get('sku', '').strip() if arabic_data.get('sku') else None
        item['composite_sku'] = item['sku']
        item['brand_ar'] = arabic_data.get('brand_ar', '').strip() if arabic_data.get('brand_ar') else None
        item['main_category_ar'] = arabic_data.get('main_category_ar')
        item['sub_category_ar'] = arabic_data.get('sub_category_ar')
        item['sub_sub_category_ar'] = arabic_data.get('sub_sub_category_ar')
        item['stock_status'] = arabic_data.get('stock_status', '').strip() if arabic_data.get('stock_status') else None
        item['price'] = arabic_data.get('price')
        item['thumbnail_url'] = arabic_data.get('thumbnail_url')
        item['video_url'] = arabic_data.get('video_url')
        item['image_urls'] = arabic_data.get('image_urls', [])
        item['attachment_urls'] = arabic_data.get('attachment_urls', [])
        
        item['name_en'] = english_data.get('name_en', '').strip() if english_data.get('name_en') else None
        item['short_description_en'] = english_data.get('short_description_en', '').strip() if english_data.get('short_description_en') else None
        item['long_description_en'] = english_data.get('long_description_en', '').strip() if english_data.get('long_description_en') else None
        item['brand_en'] = english_data.get('brand_en', '').strip() if english_data.get('brand_en') else None
        item['main_category_en'] = english_data.get('main_category_en')
        item['sub_category_en'] = english_data.get('sub_category_en')
        item['sub_sub_category_en'] = english_data.get('sub_sub_category_en')
        
        arabic_url = response.css("link[rel='alternate'][hreflang='ar']::attr(href)").get()
        if arabic_url:
            item['product_url'] = arabic_url.split('?')[0]
        else:
            item['product_url'] = response.url.split('?')[0]
            
        item['weight'] = None
        item['stock_quantity'] = None
        item['spider_name'] = self.name
        
        return item
import scrapy
import json
from scraper_project.items import ProductItem
from urllib.parse import urlparse

class SikaksaSpider(scrapy.Spider):
    name = 'sikaksa'
    allowed_domains = ['sikaksa.com']
    start_urls = ['https://sikaksa.com/']

    # قائمة بالروابط التي لا نريد أن يبدأ العنكبوت منها (لأنها مكررة أو ليست أقسام منتجات)
    IGNORED_PATHS = ['/offers']

    def parse(self, response):
        """
        الخطوة 1: استخراج روابط جميع الفئات من القائمة الرئيسية بشكل شامل.
        """
        self.logger.info('بدء عملية السحب من الصفحة الرئيسية لموقع sikaksa.com')

        # المحدد الشامل الذي يجمع كل روابط المستوى الأول في القائمة الرئيسية
        category_links = response.css('ul.main-menu > li > a::attr(href)').getall()

        for link in set(category_links):
            parsed_link = urlparse(link)
            
            # نتأكد أن الرابط ليس فارغًا، وليس رابطًا داخليًا (#), وأنه ليس في قائمة التجاهل
            if link and '#' not in link and parsed_link.path and parsed_link.path not in self.IGNORED_PATHS:
                self.logger.info(f'تم العثور على قسم للمعالجة: {link}')
                yield response.follow(link, callback=self.parse_category)

    def parse_category(self, response):
        """
        الخطوة 2: استخراج روابط المنتجات من صفحة القسم الحالية، والبحث عن الصفحة التالية.
        """
        self.logger.info(f'جاري سحب المنتجات من قسم: {response.url}')
        
        # المحدد الدقيق للعثور على روابط المنتجات داخل صناديقها
        product_links = response.css('.product-box a::attr(href)').getall()
        
        # التأكد من عدم وجود روابط مكررة قبل إرسال الطلبات
        for link in set(product_links):
            yield response.follow(link, callback=self.parse_product)

        # الخطوة 3: التعامل مع الصفحات التالية (Pagination) داخل نفس القسم
        next_page = response.css('ul.pagination li.active + li a::attr(href)').get()
        if next_page:
            self.logger.info(f'تم العثور على صفحة تالية في القسم: {next_page}')
            yield response.follow(next_page, callback=self.parse_category)

    def parse_product(self, response):
        """
        الخطوة 4: استخراج البيانات التفصيلية من صفحة المنتج النهائية.
        """
        self.logger.info(f'جاري سحب بيانات المنتج: {response.url}')
        item = ProductItem()

        # --- استخلاص البيانات من JSON-LD لضمان الدقة ---
        product_json_ld = None
        scripts = response.css('script[type="application/ld+json"]::text').getall()
        for script in scripts:
            try:
                data = json.loads(script)
                if isinstance(data, dict) and data.get('@type') == 'Product':
                    product_json_ld = data
                    break
                elif isinstance(data, dict) and '@graph' in data:
                    for node in data['@graph']:
                        if node.get('@type') == 'Product':
                            product_json_ld = node
                            break
                    if product_json_ld:
                        break
            except (json.JSONDecodeError, TypeError):
                continue

        # --- تعبئة الحقول ---
        
        title_full = response.css('h1.product-details__title::text').get('').strip()
        if ' - ' in title_full:
            parts = title_full.split(' - ', 1)
            item['name_en'] = parts[0].strip()
            item['name_ar'] = parts[1].strip()
        else:
            item['name_ar'] = title_full
            item['name_en'] = None

        item['short_description_ar'] = response.css('meta[name="description"]::attr(content)').get('').strip()
        item['long_description_ar'] = response.css('.product-detials__desc').get()
        item['short_description_en'] = None
        item['long_description_en'] = None

        item['sku'] = product_json_ld.get('sku') if product_json_ld else None
        item['composite_sku'] = item['sku']

        breadcrumbs = response.css('.breadcrumb li:not(.home) a::text').getall()
        categories_ar = [cat.strip() for cat in breadcrumbs]
        item['main_category_ar'] = categories_ar[0] if len(categories_ar) > 0 else None
        item['sub_category_ar'] = categories_ar[1] if len(categories_ar) > 1 else None
        item['sub_sub_category_ar'] = categories_ar[2] if len(categories_ar) > 2 else None
        item['main_category_en'] = None
        item['sub_category_en'] = None
        item['sub_sub_category_en'] = None

        item['brand_ar'] = response.css('meta[property="product:brand"]::attr(content)').get()
        item['brand_en'] = None

        price_str = response.css('meta[property="product:price:amount"]::attr(content)').get()
        try:
            item['price'] = float(price_str) if price_str else None
        except (ValueError, TypeError):
            item['price'] = None

        stock_status_text = response.css('meta[property="product:availability"]::attr(content)').get('').lower()
        if 'instock' in stock_status_text:
            item['stock_status'] = 'متوفر'
        else:
            item['stock_status'] = 'غير متوفر'
            
        item['stock_quantity'] = None

        image_urls = response.css('.product-carousel a::attr(href)').getall()
        item['thumbnail_url'] = image_urls[0] if image_urls else None
        item['image_urls'] = image_urls
        item['video_url'] = response.css('.product-detials__desc iframe::attr(src)').get()
        
        item['product_url'] = response.css('link[rel="canonical"]::attr(href)').get()
        
        attachment_links = response.css('.product-detials__desc a[href$=".pdf"]::attr(href)').getall()
        item['attachment_urls'] = [response.urljoin(link) for link in attachment_links]

        item['weight'] = None
        item['spider_name'] = self.name

        yield item
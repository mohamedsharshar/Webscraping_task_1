import scrapy
import json
import re
from urllib.parse import urljoin

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

from scraper_project.items import ProductItem


class ElectricHouseSpider(scrapy.Spider):
    name = 'electric_house'
    allowed_domains = ['electric-house.com', 'api.electric-house.com']
    BASE_DOMAIN = 'https://electric-house.com'

    custom_settings = {
        # تقليل استهلاك الذاكرة والسرعة
        'CONCURRENT_REQUESTS': 1,  # طلب واحد في نفس الوقت
        'DOWNLOAD_DELAY': 2,  # تأخير أطول بين الطلبات
        'RETRY_ENABLED': True,
        'RETRY_TIMES': 2,  # تقليل عدد المحاولات
        'DOWNLOADER_MIDDLEWARES': {
            'scrapy_selenium.SeleniumMiddleware': None
        },
        'ITEM_PIPELINES': {
            'scraper_project.pipelines.PostgresPipeline': 300,
        },
        'LOG_LEVEL': 'INFO',
        # معالجة البيانات على دفعات صغيرة
        'CONCURRENT_ITEMS': 25,  # معالجة 25 منتج كحد أقصى في نفس الوقت
        'REACTOR_THREADPOOL_MAXSIZE': 8,  # تقليل عدد الخيوط
        # إدارة الذاكرة
        'MEMUSAGE_ENABLED': True,
        'MEMUSAGE_LIMIT_MB': 2048,  # 2GB حد أقصى
        'MEMUSAGE_WARNING_MB': 1536,  # تحذير عند 1.5GB
        'MEMUSAGE_CHECK_INTERVAL_SECONDS': 60,  # فحص كل دقيقة
        # AutoThrottle للتحكم التلقائي بالسرعة
        'AUTOTHROTTLE_ENABLED': True,
        'AUTOTHROTTLE_START_DELAY': 2,  # البداية بتأخير 2 ثانية
        'AUTOTHROTTLE_MAX_DELAY': 10,  # حد أقصى 10 ثواني
        'AUTOTHROTTLE_TARGET_CONCURRENCY': 1.0,
        'AUTOTHROTTLE_DEBUG': False,
        # تنظيف الذاكرة
        'EXTENSIONS': {
            'scrapy.extensions.memusage.MemoryUsage': 500,
        },
    }

    PRODUCTS_QUERY = """
    query GetProducts($pageSize: Int!, $currentPage: Int!) {
        products(
            search: ""
            pageSize: $pageSize
            currentPage: $currentPage
        ) {
            items {
                id
                sku
                name
                url_key
                price_range {
                    minimum_price {
                        final_price { value currency }
                        regular_price { value }
                        discount { percent_off }
                    }
                }
                stock_status
                description { html }
                short_description { html }
                meta_title
                meta_description
                categories {
                    id
                    uid
                    name
                    level
                    path
                    url_key
                    url_path
                    position
                    breadcrumbs {
                        category_id
                        category_name
                        category_level
                        category_url_key
                        category_url_path
                    }
                }
                image { url label }
                small_image { url label }
                thumbnail { url label }
                media_gallery {
                    url
                    label
                    disabled
                    position
                    ... on ProductVideo {
                        video_content {
                            media_type
                            video_provider
                            video_url
                            video_title
                            video_description
                        }
                    }
                }
                ... on PhysicalProductInterface {
                    weight
                }
                amfiles {
                    file_id
                    filename
                    url
                    label
                    size
                }
                ... on ConfigurableProduct {
                    variants {
                        product {
                            sku
                            name
                        }
                    }
                }
            }
            page_info {
                page_size
                current_page
                total_pages
            }
            total_count
        }
    }
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.page_size = 100
        self.total_products_scraped = 0
        self.total_attachments_found = 0
        self.processed_items = []
        self.fetch_product_pages = kwargs.get('fetch_pages', 'false').lower() == 'true'
        try:
            self.tax_rate = float(kwargs.get('tax_rate', 0) or 0)
        except Exception:
            self.tax_rate = 0.0

    def start_requests(self):
        self.logger.info("=" * 70)
        self.logger.info("Starting Electric House Scraper")
        self.logger.info(f"Fetch product pages: {self.fetch_product_pages}")
        self.logger.info("=" * 70)
        yield self.make_graphql_request(page=1, lang='en')

    def make_graphql_request(self, page, lang='en'):
        url = f'https://electric-house.com/{lang}/graphql'
        headers = {
            'Content-Type': 'application/json',
            'Store': 'ar' if lang == 'ar' else 'default'
        }
        payload = {
            'query': self.PRODUCTS_QUERY,
            'variables': {
                'pageSize': self.page_size,
                'currentPage': page
            }
        }
        return scrapy.Request(
            url=url,
            method='POST',
            headers=headers,
            body=json.dumps(payload),
            callback=self.parse_english_response if lang == 'en' else self.parse_arabic_response,
            meta={'page': page, 'lang': lang},
            dont_filter=True
        )

    def make_absolute_url(self, url):
        if not url:
            return ''
        url = url.strip()
        if not url:
            return ''
        if url.startswith('//'):
            return f"https:{url}"
        if url.startswith('http://') or url.startswith('https://'):
            return url
        return urljoin(f"{self.BASE_DOMAIN}/", url.lstrip('/'))

    def clean_html(self, html_content):
        if not html_content:
            return ""
        if isinstance(html_content, dict):
            html_content = html_content.get('html', '')
        if not html_content:
            return ""
        try:
            if BS4_AVAILABLE:
                soup = BeautifulSoup(html_content, 'html.parser')
                return soup.get_text(separator=' ', strip=True)
            else:
                clean = re.sub(r'<[^>]+>', ' ', html_content)
                clean = re.sub(r'\s+', ' ', clean)
                return clean.strip()
        except Exception:
            return re.sub(r'<[^>]+>', ' ', str(html_content)).strip()

    def get_description(self, product, field_name):
        field_data = product.get(field_name)
        if not field_data:
            return "", ""
        html_raw = field_data.get('html', '') if isinstance(field_data, dict) else str(field_data)
        html_raw = html_raw.strip()
        cleaned = self.clean_html(html_raw)
        return html_raw, cleaned

    def extract_categories(self, categories, product_name=None):
        if not categories:
            return None, None, None

        brand = (self.extract_brand(product_name or '') or '').strip().upper()

        all_categories = []

        for cat in categories:
            cat_name = (cat.get('name') or '').strip()
            cat_level = cat.get('level', 0)

            if not cat_name:
                continue
            if brand and cat_name.upper() == brand:
                continue

            all_categories.append({
                'name': cat_name,
                'level': cat_level,
                'id': cat.get('id'),
                'url_path': cat.get('url_path', ''),
                'path': cat.get('path', '')
            })

            breadcrumbs = cat.get('breadcrumbs') or []
            for bc in breadcrumbs:
                bc_name = (bc.get('category_name') or '').strip()
                bc_level = bc.get('category_level', 0)
                if bc_name and bc_name.upper() != brand:
                    if not any(c['name'] == bc_name for c in all_categories):
                        all_categories.append({
                            'name': bc_name,
                            'level': bc_level,
                            'id': bc.get('category_id'),
                            'url_path': bc.get('category_url_path', ''),
                            'path': ''
                        })

        sorted_cats = sorted(all_categories, key=lambda x: x['level'])
        filtered_cats = [c for c in sorted_cats if c['level'] >= 2] or sorted_cats

        main = filtered_cats[0]['name'] if len(filtered_cats) > 0 else None
        sub = filtered_cats[1]['name'] if len(filtered_cats) > 1 else None
        sub_sub = filtered_cats[2]['name'] if len(filtered_cats) > 2 else None

        return main, sub, sub_sub

    def extract_brand(self, product_name):
        if not product_name:
            return ''
        common_brands = [
            '3M', 'ABB', 'Schneider', 'SCHNEIDER', 'Siemens', 'Legrand', 'LEGRAND',
            'Panasonic', 'PANASONIC', 'Philips', 'PHILIPS', 'Osram', 'GE',
            'Samsung', 'LG', 'Bosch', 'BOSCH', 'Belden', 'BELDEN', 'Bahra',
            'BAHRA', 'Dewalt', 'DEWALT', 'Stanley', 'STANLEY', 'Scame', 'SCAME',
            'Crouse Hinds', 'ITCC', 'Esser', 'ESSER'
        ]
        upper_name = product_name.upper()
        for brand in common_brands:
            if brand.upper() in upper_name:
                return brand
        parts = product_name.split()
        return parts[0] if parts else ''

    def extract_images(self, product):
        main_image = product.get('image', {}).get('url', '')
        thumbnail = product.get('thumbnail', {}).get('url', '')

        gallery = []
        for media in product.get('media_gallery', []) or []:
            if media.get('disabled') or media.get('video_content'):
                continue
            url = (media.get('url') or '').strip()
            if url and url != main_image and url not in gallery:
                gallery.append(url)

        return main_image, thumbnail, gallery

    def extract_videos(self, product):
        videos = []
        for media in product.get('media_gallery', []) or []:
            video_content = media.get('video_content')
            if video_content:
                video_url = video_content.get('video_url', '').strip()
                if video_url:
                    videos.append({
                        'url': video_url,
                        'title': video_content.get('video_title', ''),
                        'provider': video_content.get('video_provider', ''),
                        'description': video_content.get('video_description', '')
                    })
        return videos

    def extract_weight(self, product):
        try:
            return float(product.get('weight')) if product.get('weight') else None
        except:
            return None

    def extract_pdf_urls_from_html(self, html_content):
        if not html_content:
            return []

        pdf_urls = []
        seen = set()

        patterns = [
            r'href=["\']([^"\']*\.pdf)["\']',
            r'href=["\']([^"\']amfile[^"\'])["\']',
            r'data-url=["\']([^"\']\.pdf[^"\'])["\']',
        ]

        try:
            for pattern in patterns:
                for match in re.findall(pattern, html_content, re.IGNORECASE):
                    url = self.make_absolute_url(match.strip())
                    if url not in seen:
                        seen.add(url)
                        pdf_urls.append(url)

            if BS4_AVAILABLE:
                soup = BeautifulSoup(html_content, 'html.parser')
                for t in soup.find_all('a', href=True):
                    href = self.make_absolute_url(t['href'])
                    if ('.pdf' in href or 'amfile' in href) and href not in seen:
                        seen.add(href)
                        pdf_urls.append(href)

        except Exception as e:
            self.logger.warning(f"Error extracting PDFs: {e}")

        return pdf_urls

    def extract_attachments(self, product):
        attachments = []
        seen = set()

        # From amfiles
        for f in product.get('amfiles', []) or []:
            if isinstance(f, dict):
                url = self.make_absolute_url(f.get('url') or '')
                if url and url not in seen:
                    seen.add(url)
                    attachments.append(url)

        # From long description
        desc_html = product.get('description', {}).get('html', '')
        if desc_html:
            for pdf in self.extract_pdf_urls_from_html(desc_html):
                if pdf not in seen:
                    seen.add(pdf)
                    attachments.append(pdf)

        # From short description
        short_html = product.get('short_description', {}).get('html', '')
        if short_html:
            for pdf in self.extract_pdf_urls_from_html(short_html):
                if pdf not in seen:
                    seen.add(pdf)
                    attachments.append(pdf)

        return attachments or None

    def process_product(self, product, lang):
        price_info = product.get('price_range', {}).get('minimum_price', {})
        final_price = price_info.get('final_price', {}).get('value', 0)
        price_incl_tax = round(float(final_price) * 1.15, 2) if final_price else None

        short_html, short_clean = self.get_description(product, 'short_description')
        long_html, long_clean = self.get_description(product, 'description')

        main_cat, sub_cat, sub_sub_cat = self.extract_categories(
            product.get('categories', []),
            product.get('name', '')
        )

        main_img, thumbnail, gallery = self.extract_images(product)
        videos = self.extract_videos(product)
        video_url = videos[0]['url'] if videos else None

        attachments = self.extract_attachments(product)

        url_key = product.get('url_key', '')
        product_url = f"https://electric-house.com/{url_key}.html" if url_key else None

        return {
            'product_id': product.get('id'),
            'sku': product.get('sku', ''),
            'name': product.get('name', ''),
            'short_description': short_clean,
            'short_description_html': short_html,
            'long_description': long_clean,
            'long_description_html': long_html,
            'price': price_incl_tax,
            'stock_status_raw': product.get('stock_status', ''),
            'brand': self.extract_brand(product.get('name', '')),
            'main_category': main_cat,
            'sub_category': sub_cat,
            'sub_sub_category': sub_sub_cat,
            'main_image': main_img,
            'thumbnail_url': thumbnail,
            'gallery_urls': gallery,
            'video_url': video_url,
            'weight': self.extract_weight(product),
            'product_url': product_url,
            'url_key': url_key,
            'attachments': attachments,
            'lang': lang
        }

    def parse_english_response(self, response):
        page = response.meta['page']

        try:
            data = json.loads(response.text)
        except json.JSONDecodeError:
            return

        products_en = data.get('data', {}).get('products', {}).get('items', [])
        if not products_en:
            return

        page_info = data.get('data', {}).get('products', {}).get('page_info', {})
        total_pages = page_info.get('total_pages', page)
        total_count = data.get('data', {}).get('products', {}).get('total_count', 0)

        yield scrapy.Request(
            url='https://electric-house.com/ar/graphql',
            method='POST',
            headers={'Content-Type': 'application/json', 'Store': 'ar'},
            body=json.dumps({
                'query': self.PRODUCTS_QUERY,
                'variables': {'pageSize': self.page_size, 'currentPage': page}
            }),
            callback=self.parse_arabic_response,
            meta={
                'page': page,
                'products_en': products_en,
                'total_pages': total_pages,
                'total_count': total_count
            },
            dont_filter=True
        )

    def parse_arabic_response(self, response):
        page = response.meta['page']
        products_en = response.meta['products_en']
        total_pages = response.meta['total_pages']
        total_count = response.meta['total_count']

        try:
            data = json.loads(response.text)
        except:
            if page < total_pages:
                yield self.make_graphql_request(page + 1, 'en')
            return

        products_ar = data.get('data', {}).get('products', {}).get('items', [])

        for en_prod, ar_prod in zip(products_en, products_ar):

            en_data = self.process_product(en_prod, 'en')
            ar_data = self.process_product(ar_prod, 'ar')

            product_url = en_data['product_url'] or ar_data['product_url']

            # ✔ فتح صفحة المنتج لاستخراج الروابط النهائية
            if product_url:
                yield scrapy.Request(
                    url=product_url,
                    callback=self.parse_product_page,
                    meta={'en_data': en_data, 'ar_data': ar_data},
                    dont_filter=True
                )
            else:
                yield from self.create_item(en_data, ar_data)

        if page < total_pages:
            yield self.make_graphql_request(page + 1, 'en')

    # -----------------------------------------
    # ⭐ استخراج الروابط النهائية من صفحة المنتج
    # -----------------------------------------
    def extract_real_attachments_from_product_page(self, html):
        """استخراج روابط PDF النهائية من /media/amasty/amfile/attach/..."""
        if not html:
            return []
        urls = re.findall(
            r'https:\/\/electric-house\.com\/media\/amasty\/amfile\/attach\/[A-Za-z0-9]+\.pdf',
            html
        )
        return list(set(urls))

    def parse_product_page(self, response):
        """معالجة صفحة المنتج واستخراج روابط PDF الحقيقية"""
        en_data = response.meta['en_data']
        ar_data = response.meta['ar_data']

        html = response.text
        real_attachments = self.extract_real_attachments_from_product_page(html)

        # Replace attachments with real working URLs
        if real_attachments:
            en_data['attachments'] = real_attachments
            ar_data['attachments'] = real_attachments

        yield from self.create_item(en_data, ar_data)

    def create_item(self, en, ar):
        item = ProductItem()

        item['name_en'] = en['name']
        item['name_ar'] = ar['name']

        item['short_description_en'] = en['short_description'] or en['short_description_html']
        item['short_description_ar'] = ar['short_description'] or ar['short_description_html']

        item['long_description_en'] = en['long_description'] or en['long_description_html']
        item['long_description_ar'] = ar['long_description'] or ar['long_description_html']

        item['sku'] = en['sku'] or ar['sku']
        item['composite_sku'] = en['sku']

        brand = en['brand'] or ar['brand']
        item['brand_en'] = brand
        item['brand_ar'] = brand

        item['main_category_en'] = en['main_category']
        item['sub_category_en'] = en['sub_category']
        item['sub_sub_category_en'] = en['sub_sub_category']

        item['main_category_ar'] = ar['main_category']
        item['sub_category_ar'] = ar['sub_category']
        item['sub_sub_category_ar'] = ar['sub_sub_category']

        item['price'] = en['price']

        raw_stock = str(en.get('stock_status_raw') or ar.get('stock_status_raw')).upper()
        item['stock_status'] = 'متوفر' if 'IN' in raw_stock else 'غير متوفر'
        item['stock_quantity'] = None

        item['thumbnail_url'] = en['thumbnail_url'] or ar['thumbnail_url']
        item['image_urls'] = en['gallery_urls'] or ar['gallery_urls']
        item['gallery_images'] = en['gallery_urls'] or ar['gallery_urls']

        item['video_url'] = en['video_url'] or ar['video_url']
        item['weight'] = en['weight'] or ar['weight']
        item['product_url'] = en['product_url'] or ar['product_url']

        # Attachments AFTER replacement
        item['attachment_urls'] = en.get('attachments') or ar.get('attachments')

        if item['attachment_urls']:
            self.total_attachments_found += len(item['attachment_urls'])

        self.total_products_scraped += 1
        yield item

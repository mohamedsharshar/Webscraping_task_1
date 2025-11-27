import os
import logging
import requests
import time
from datetime import datetime
from sqlalchemy.orm import sessionmaker, joinedload
from sqlalchemy import create_engine
from dashboard.db.models import Product, PublishingStatus, Site
from requests.auth import HTTPBasicAuth

# --- إعدادات الاتصال والاعتماد ---
WC_STORE_URL = os.getenv("WC_STORE_URL")
BRAND_TAXONOMY_NAME = os.getenv("BRAND_TAXONOMY_NAME", "product_brand")
ADMIN_USER = os.getenv("WP_USER")
ADMIN_APP_PASSWORD = os.getenv("WP_APP_PASSWORD")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")

SPIDER_TO_VENDOR_MAP = {
    'alayedhoses': 4, 'aptools': 5, 'electric_house': 6,
    'madar': 12, 'saudiceramics': 13, 'sikaksa': 9, 'zamilco': 10
}

# --- بناء قاموس المصادقة ---
USER_NAMES_MAP = {
    'saudiceramics': 'saudi_ceramics',
}
VENDOR_AUTH_MAP = {}
for spider_name, vendor_id in SPIDER_TO_VENDOR_MAP.items():
    username_prefix = USER_NAMES_MAP.get(spider_name, spider_name)
    env_prefix = username_prefix.upper().replace('-', '_')
    env_user_key = f"{env_prefix}_USER"
    env_pass_key = f"{env_prefix}_APP_PASSWORD"
    vendor_user = os.getenv(env_user_key)
    vendor_pass = os.getenv(env_pass_key)
    if vendor_user and vendor_pass:
        VENDOR_AUTH_MAP[vendor_id] = HTTPBasicAuth(vendor_user, vendor_pass)
        logging.info(f"Loaded credentials for vendor ID: {vendor_id} ({spider_name})")
    else:
        logging.warning(f"Could not find credentials for {spider_name}.")

class WooCommercePublisher:
    PLATFORM_NAME = "woocommerce"

    def __init__(self):
        logging.info("Initializing WooCommercePublisher (ULTIMATE FIX)...")
        if not all([WC_STORE_URL, ADMIN_USER, ADMIN_APP_PASSWORD]): 
            raise ValueError("Admin credentials missing.")
        
        self.admin_auth = HTTPBasicAuth(ADMIN_USER, ADMIN_APP_PASSWORD)
        database_url = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        self.engine = create_engine(database_url)
        self.Session = sessionmaker(bind=self.engine)
        self.session = self.Session()
        self.brand_cache = {}
        self.category_cache = {}
        self._load_existing_brands()
        logging.info("WooCommercePublisher initialized successfully.")

    def _load_existing_brands(self):
        """تحميل الماركات المعتمدة من ملف JSON"""
        try:
            import json
            if os.path.exists('brands_mapping.json'):
                with open('brands_mapping.json', 'r', encoding='utf-8') as f: 
                    self.brand_cache = json.load(f)
                logging.info(f"✅ Loaded {len(self.brand_cache)} brands from cache.")
            else:
                logging.warning("⚠️ brands_mapping.json not found!")
        except Exception as e: 
            logging.error(f"❌ Error loading brand cache: {e}")

    def _find_brand_from_cache(self, brand_name):
        """البحث عن الماركة في القائمة المعتمدة"""
        if not brand_name: 
            return None
        brand_name_lower = brand_name.lower().strip()
        if brand_name_lower in self.brand_cache: 
            brand_id = self.brand_cache[brand_name_lower]['id']
            logging.info(f"  -> ✅ Brand '{brand_name}' found (ID: {brand_id})")
            return brand_id
        logging.warning(f"  -> ⚠️ Brand '{brand_name}' not in cache")
        return None

    def _find_product_by_sku(self, sku):
        """البحث عن منتج موجود باستخدام SKU"""
        url = f"{WC_STORE_URL}/wp-json/wc/v3/products"
        try:
            response = requests.get(url, auth=self.admin_auth, params={"sku": sku}, timeout=10)
            return response.json()[0] if response.status_code == 200 and response.json() else None
        except Exception as e:
            logging.error(f"Error searching for SKU {sku}: {e}")
            return None

    def _sanitize_category_name(self, name):
        """تنظيف اسم التصنيف من الرموز الخاصة"""
        if not name:
            return None
        # إزالة الرموز الخاصة والأحرف غير المسموح بها
        sanitized = name.strip()
        # استبدال & بـ and
        sanitized = sanitized.replace('&', 'and')
        return sanitized

    def _find_or_create_category(self, name, lang, parent_id=None, translation_of=None):
        """البحث عن تصنيف أو إنشائه مع معالجة الأخطاء"""
        if not name or not name.strip():
            return None
        
        # تنظيف اسم التصنيف
        name = self._sanitize_category_name(name)
        if not name:
            return None
            
        cache_key = f"{lang}_{parent_id or 0}_{name.lower()}"
        
        # التحقق من الكاش
        if cache_key in self.category_cache:
            return self.category_cache[cache_key]
        
        url = f"{WC_STORE_URL}/wp-json/wc/v3/products/categories"
        
        # البحث عن التصنيف الموجود
        try:
            params = {'search': name, 'lang': lang, 'per_page': 100}
            if parent_id:
                params['parent'] = parent_id
            
            search_resp = requests.get(url, auth=self.admin_auth, params=params, timeout=10)
            
            if search_resp.status_code == 200:
                for cat in search_resp.json():
                    if cat['name'].lower() == name.lower():
                        if parent_id is None or cat.get('parent', 0) == parent_id:
                            self.category_cache[cache_key] = cat['id']
                            logging.info(f"  -> ✓ Found category '{name}' ({lang}): ID {cat['id']}")
                            return cat['id']
        except Exception as e:
            logging.error(f"Error searching category '{name}': {e}")

        # إنشاء التصنيف الجديد
        try:
            data = {
                'name': name,
                'lang': lang
            }
            
            if parent_id:
                data['parent'] = parent_id
            
            if translation_of:
                data['translation_of'] = translation_of
            
            logging.info(f"  -> Creating category '{name}' ({lang})...")
            create_resp = requests.post(url, auth=self.admin_auth, json=data, timeout=15)
            
            if create_resp.status_code in [200, 201]:
                cat_data = create_resp.json()
                cat_id = cat_data['id']
                self.category_cache[cache_key] = cat_id
                logging.info(f"  -> ✓ Created category '{name}': ID {cat_id}")
                time.sleep(0.3)
                return cat_id
            else:
                logging.error(f"  -> ✗ Failed to create category '{name}': {create_resp.text[:200]}")
                return None
                
        except Exception as e:
            logging.error(f"Exception creating category '{name}': {e}")
            return None

    def _handle_categories_wpml(self, product):
        """معالجة التصنيفات مع WPML - إضافة آخر مستوى فقط"""
        logging.info("  -> 📂 Processing categories...")
        
        en_cat_ids = []
        ar_cat_ids = []

        # معالجة التصنيفات الإنجليزية (إنشاء جميع المستويات)
        main_en_id = None
        if product.main_category_en:
            main_en_id = self._find_or_create_category(product.main_category_en, 'en')

        sub_en_id = None
        if product.sub_category_en and main_en_id:
            sub_en_id = self._find_or_create_category(product.sub_category_en, 'en', parent_id=main_en_id)
        
        sub_sub_en_id = None
        if product.sub_sub_category_en and sub_en_id:
            sub_sub_en_id = self._find_or_create_category(product.sub_sub_category_en, 'en', parent_id=sub_en_id)

        # معالجة التصنيفات العربية (إنشاء جميع المستويات)
        main_ar_id = None
        if product.main_category_ar and main_en_id:
            main_ar_id = self._find_or_create_category(product.main_category_ar, 'ar', translation_of=main_en_id)

        sub_ar_id = None
        if product.sub_category_ar and main_ar_id and sub_en_id:
            sub_ar_id = self._find_or_create_category(product.sub_category_ar, 'ar', parent_id=main_ar_id, translation_of=sub_en_id)
        
        sub_sub_ar_id = None
        if product.sub_sub_category_ar and sub_ar_id and sub_sub_en_id:
            sub_sub_ar_id = self._find_or_create_category(product.sub_sub_category_ar, 'ar', parent_id=sub_ar_id, translation_of=sub_sub_en_id)

        # ✅ الحل النهائي: إضافة جميع المستويات بترتيب صحيح
        # نضيف من الأعم إلى الأخص (main -> sub -> sub_sub)
        
        # للإنجليزي
        if main_en_id:
            en_cat_ids.append(main_en_id)
        if sub_en_id:
            en_cat_ids.append(sub_en_id)
        if sub_sub_en_id:
            en_cat_ids.append(sub_sub_en_id)
        
        # للعربي
        if main_ar_id:
            ar_cat_ids.append(main_ar_id)
        if sub_ar_id:
            ar_cat_ids.append(sub_ar_id)
        if sub_sub_ar_id:
            ar_cat_ids.append(sub_sub_ar_id)

        # ✅ الحل: إضافة فقط آخر مستوى (الأكثر تحديداً)
        # WooCommerce سيعرض التسلسل الهرمي الكامل تلقائياً بالترتيب الصحيح
        final_en_cats = []
        final_ar_cats = []
        
        # للإنجليزي: أضف آخر مستوى فقط
        if sub_sub_en_id:
            final_en_cats = [sub_sub_en_id]
        elif sub_en_id:
            final_en_cats = [sub_en_id]
        elif main_en_id:
            final_en_cats = [main_en_id]
        
        # للعربي: أضف آخر مستوى فقط
        if sub_sub_ar_id:
            final_ar_cats = [sub_sub_ar_id]
        elif sub_ar_id:
            final_ar_cats = [sub_ar_id]
        elif main_ar_id:
            final_ar_cats = [main_ar_id]
        
        en_categories = [{"id": cat_id} for cat_id in final_en_cats]
        ar_categories = [{"id": cat_id} for cat_id in final_ar_cats]
        
        if final_en_cats:
            logging.info(f"  -> ✓ EN: Using deepest category only: {final_en_cats}")
        if final_ar_cats:
            logging.info(f"  -> ✓ AR: Using deepest category only: {final_ar_cats}")
        
        return en_categories, ar_categories

    def _handle_images(self, product):
        """معالجة الصور"""
        image_urls = set()
        if product.thumbnail_url:
            image_urls.add(product.thumbnail_url)
        for img in product.images:
            image_urls.add(img.image_url)
        images = [{"src": url, "position": i} for i, url in enumerate(list(image_urls)[:15])]
        logging.info(f"  -> 📷 {len(images)} images prepared")
        return images

    def sync_products(self):
        """مزامنة جميع المنتجات"""
        logging.info("=" * 80)
        logging.info("🚀 Starting product sync to WooCommerce...")
        logging.info("=" * 80)
        
        local_products = self.session.query(Product).options(
            joinedload(Product.site), 
            joinedload(Product.images)
        ).all()
        
        created, updated, failed = 0, 0, 0
        
        for i, product in enumerate(local_products, 1):
            logging.info(f"\n{'='*60}")
            logging.info(f"[{i}/{len(local_products)}] {product.name_en or product.name_ar}")
            logging.info(f"  SKU: {product.composite_sku}")
            
            if not product.composite_sku:
                logging.warning("  -> ⚠️ No SKU. Skipping.")
                failed += 1
                continue
            
            try:
                existing = self._find_product_by_sku(product.composite_sku)
                if existing:
                    logging.info(f"  -> ⏭️ Already exists (ID: {existing['id']})")
                    updated += 1
                else:
                    self.create_product_full_cycle(product)
                    created += 1
                    
            except Exception as e:
                logging.error(f"  -> ❌ Failed: {e}", exc_info=True)
                failed += 1
        
        summary = f"\n{'='*80}\n📊 Summary:\n  ✅ Created: {created}\n  ⏭️ Skipped: {updated}\n  ❌ Failed: {failed}\n{'='*80}"
        logging.info(summary)
        return summary

    def create_product_full_cycle(self, product):
        """دورة إنشاء منتج كاملة"""
        vendor_id = SPIDER_TO_VENDOR_MAP.get(product.site.name)
        if not vendor_id:
            logging.warning(f"  -> ⚠️ No vendor for '{product.site.name}'")
            return

        vendor_auth = VENDOR_AUTH_MAP.get(vendor_id)
        if not vendor_auth:
            logging.error(f"  -> ❌ No credentials for vendor {vendor_id}")
            return

        api_url_wc = f"{WC_STORE_URL}/wp-json/wc/v3/products"
        api_url_wp = f"{WC_STORE_URL}/wp-json/wp/v2/products"
        api_url_custom_link = f"{WC_STORE_URL}/wp-json/custom/v1/link-translations"

        categories_en, categories_ar = self._handle_categories_wpml(product)
        images = self._handle_images(product)

        # ========== إنشاء المنتج الإنجليزي ==========
        logging.info(f"  -> 🇬🇧 Creating EN product (vendor {vendor_id})...")
        
        product_data_en = {
            "name": product.name_en or product.name_ar,
            "type": "simple",
            "sku": product.composite_sku,
            "regular_price": str(product.price) if product.price is not None else "0",
            "lang": "en",
            "status": "publish"
        }
        
        if categories_en:
            product_data_en["categories"] = categories_en
        if images:
            product_data_en["images"] = images
        if product.short_description_en:
            product_data_en["short_description"] = product.short_description_en
        if product.long_description_en:
            product_data_en["description"] = product.long_description_en
        
        try:
            resp_en = requests.post(api_url_wc, auth=vendor_auth, json=product_data_en, timeout=30)
            
            if resp_en.status_code == 400 and "lookup table" in resp_en.text.lower():
                logging.warning("  -> ⚠️ SKU already exists")
                return

            if resp_en.status_code not in [200, 201]:
                logging.error(f"  -> ❌ Failed EN: {resp_en.status_code}")
                logging.error(f"  {resp_en.text[:300]}")
                self._record_publishing_status(product.id, None, "FAILURE")
                return
            
            en_id = resp_en.json()['id']
            logging.info(f"  -> ✅ EN created: ID {en_id}")
            
        except Exception as e:
            logging.error(f"  -> ❌ Exception EN: {e}")
            self._record_publishing_status(product.id, None, "FAILURE")
            return

        # ========== إنشاء المنتج العربي ==========
        ar_id = None
        if product.name_ar:
            logging.info("  -> 🇸🇦 Creating AR product...")
            
            # ✅ الحل: عدم إرسال SKU للمنتج العربي نهائياً
            product_data_ar = {
                "name": product.name_ar,
                "type": "simple",
                # ❌ لا نرسل SKU للمنتج العربي
                "regular_price": str(product.price) if product.price is not None else "0",
                "lang": "ar",
                "status": "publish"
            }
            
            if categories_ar:
                product_data_ar["categories"] = categories_ar
            if images:
                product_data_ar["images"] = images
            if product.short_description_ar:
                product_data_ar["short_description"] = product.short_description_ar
            if product.long_description_ar:
                product_data_ar["description"] = product.long_description_ar
            
            try:
                resp_ar = requests.post(api_url_wc, auth=vendor_auth, json=product_data_ar, timeout=30)
                
                if resp_ar.status_code not in [200, 201]:
                    logging.error(f"  -> ❌ Failed AR: {resp_ar.status_code}")
                    logging.error(f"  {resp_ar.text[:300]}")
                    self._record_publishing_status(product.id, str(en_id), "PARTIAL")
                    return
                
                ar_id = resp_ar.json()['id']
                logging.info(f"  -> ✅ AR created: ID {ar_id}")
                
            except Exception as e:
                logging.error(f"  -> ❌ Exception AR: {e}")
                self._record_publishing_status(product.id, str(en_id), "PARTIAL")
                return

            # ========== ربط الترجمات ==========
            logging.info(f"  -> 🔗 Linking EN:{en_id} <-> AR:{ar_id}...")
            
            link_payload = {
                "original_id": en_id,
                "translation_id": ar_id,
                "translation_lang": "ar"
            }
            
            try:
                resp_link = requests.post(api_url_custom_link, auth=self.admin_auth, json=link_payload, timeout=15)
                
                if resp_link.status_code != 200:
                    logging.error(f"  -> ❌ WPML link failed: {resp_link.text[:200]}")
                    return
                
                logging.info("  -> ✅ WPML linked successfully")
                
            except Exception as e:
                logging.error(f"  -> ❌ Exception linking: {e}")
                return

            # ========== تحديث SKU للمنتج العربي ==========
            logging.info(f"  -> 🔄 Setting AR product SKU...")
            
            try:
                # استخدام admin auth لتحديث SKU
                update_payload = {"sku": product.composite_sku}
                resp_update = requests.post(
                    f"{api_url_wp}/{ar_id}", 
                    auth=self.admin_auth, 
                    json=update_payload, 
                    timeout=15
                )
                
                if resp_update.status_code in [200, 201]:
                    logging.info(f"  -> ✅ AR SKU updated")
                else:
                    logging.warning(f"  -> ⚠️ SKU update warning: {resp_update.status_code}")
                    
            except Exception as e:
                logging.warning(f"  -> ⚠️ SKU update exception: {e}")

        # ========== إضافة الماركة ==========
        brand_id = self._find_brand_from_cache(product.brand_en)
        if brand_id:
            logging.info(f"  -> 🏷️ Adding brand {brand_id}...")
            
            brand_payload = {BRAND_TAXONOMY_NAME: [brand_id]}
            
            try:
                resp_brand_en = requests.post(f"{api_url_wp}/{en_id}", auth=self.admin_auth, json=brand_payload, timeout=10)
                if resp_brand_en.status_code in [200, 201]:
                    logging.info(f"  -> ✅ Brand added to EN")
                
                if ar_id:
                    resp_brand_ar = requests.post(f"{api_url_wp}/{ar_id}", auth=self.admin_auth, json=brand_payload, timeout=10)
                    if resp_brand_ar.status_code in [200, 201]:
                        logging.info(f"  -> ✅ Brand added to AR")
                        
            except Exception as e:
                logging.error(f"  -> ❌ Brand error: {e}")
        else:
            if product.brand_en:
                logging.warning(f"  -> ⚠️ Brand '{product.brand_en}' not found in cache")
        
        self._record_publishing_status(product.id, str(en_id), "SUCCESS")
        logging.info(f"  -> 🎉 Completed!")

    def _record_publishing_status(self, product_id, published_id, status):
        """تسجيل حالة النشر"""
        try:
            existing = self.session.query(PublishingStatus).filter_by(
                product_id=product_id, 
                platform_name=self.PLATFORM_NAME
            ).first()
            
            if existing:
                existing.last_sync_at = datetime.utcnow()
                existing.last_sync_status = status
                if published_id:
                    existing.published_id = published_id
            else:
                self.session.add(PublishingStatus(
                    product_id=product_id,
                    platform_name=self.PLATFORM_NAME,
                    published_id=published_id or "UNKNOWN",
                    last_sync_status=status
                ))
            
            self.session.commit()
            
        except Exception as e:
            logging.error(f"  -> ❌ Status record failed: {e}")
            self.session.rollback()

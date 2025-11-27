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
        logging.warning(f"  -> ⚠️ Brand '{brand_name}' not in approved list. Skipping brand.")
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
        sanitized = name.strip().replace('&', 'and')
        return sanitized

    def _find_or_create_category(self, name, lang, parent_id=None, translation_of=None):
        """البحث عن تصنيف أو إنشائه مع معالجة الأخطاء"""
        name = self._sanitize_category_name(name)
        if not name:
            return None
            
        cache_key = f"{lang}_{parent_id or 0}_{name.lower()}"
        if cache_key in self.category_cache:
            return self.category_cache[cache_key]
        
        url = f"{WC_STORE_URL}/wp-json/wc/v3/products/categories"
        try:
            params = {'search': name, 'lang': lang, 'per_page': 100}
            if parent_id:
                params['parent'] = parent_id
            
            search_resp = requests.get(url, auth=self.admin_auth, params=params, timeout=10)
            if search_resp.status_code == 200:
                for cat in search_resp.json():
                    if cat['name'].lower() == name.lower() and (parent_id is None or cat.get('parent', 0) == parent_id):
                        self.category_cache[cache_key] = cat['id']
                        logging.info(f"  -> ✓ Found category '{name}' ({lang}): ID {cat['id']}")
                        return cat['id']
        except Exception as e:
            logging.error(f"Error searching category '{name}': {e}")

        try:
            data = {'name': name, 'lang': lang}
            if parent_id: data['parent'] = parent_id
            if translation_of: data['translation_of'] = translation_of
            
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
        """معالجة التصنيفات مع WPML - إنشاء الهرمية وإرجاع المستوى الأخير فقط."""
        logging.info("  -> 📂 Processing categories...")
        main_en_id = self._find_or_create_category(product.main_category_en, 'en') if product.main_category_en else None
        sub_en_id = self._find_or_create_category(product.sub_category_en, 'en', parent_id=main_en_id) if product.sub_category_en and main_en_id else None
        sub_sub_en_id = self._find_or_create_category(product.sub_sub_category_en, 'en', parent_id=sub_en_id) if product.sub_sub_category_en and sub_en_id else None

        main_ar_id = self._find_or_create_category(product.main_category_ar, 'ar', translation_of=main_en_id) if product.main_category_ar and main_en_id else None
        sub_ar_id = self._find_or_create_category(product.sub_category_ar, 'ar', parent_id=main_ar_id, translation_of=sub_en_id) if product.sub_category_ar and main_ar_id and sub_en_id else None
        sub_sub_ar_id = self._find_or_create_category(product.sub_sub_category_ar, 'ar', parent_id=sub_ar_id, translation_of=sub_sub_en_id) if product.sub_sub_category_ar and sub_ar_id and sub_sub_en_id else None

        final_en_cat_id = sub_sub_en_id or sub_en_id or main_en_id
        final_ar_cat_id = sub_sub_ar_id or sub_ar_id or main_ar_id
        
        en_categories = [{"id": final_en_cat_id}] if final_en_cat_id else []
        ar_categories = [{"id": final_ar_cat_id}] if final_ar_cat_id else []
        
        if en_categories: logging.info(f"  -> ✓ EN: Using deepest category ID: {final_en_cat_id}")
        if ar_categories: logging.info(f"  -> ✓ AR: Using deepest category ID: {final_ar_cat_id}")
            
        return en_categories, ar_categories

    # <<<--- START: التعديل هنا ---<<<
    def _handle_images(self, product):
        """معالجة الصور (نسخة محسنة لتجنب قيم None)"""
        image_urls = set()

        # إضافة الصورة المصغرة فقط إذا كانت نصاً صالحاً
        if product.thumbnail_url and isinstance(product.thumbnail_url, str) and product.thumbnail_url.strip():
            image_urls.add(product.thumbnail_url.strip())
        
        # إضافة بقية الصور فقط إذا كانت نصوصاً صالحة
        for img in product.images:
            if img.image_url and isinstance(img.image_url, str) and img.image_url.strip():
                image_urls.add(img.image_url.strip())
        
        # التأكد من أن القائمة النهائية لا تحتوي إلا على روابط صالحة
        valid_urls = [url for url in list(image_urls) if url]

        images = [{"src": url, "position": i} for i, url in enumerate(valid_urls[:15])]
        
        logging.info(f"  -> 📷 {len(images)} valid images prepared")
        return images
    # <<<--- END: التعديل هنا ---<<<

    def sync_products(self):
        """مزامنة جميع المنتجات"""
        logging.info("=" * 80)
        logging.info("🚀 Starting product sync to WooCommerce...")
        logging.info("=" * 80)
        
        local_products = self.session.query(Product).options(
            joinedload(Product.site), 
            joinedload(Product.images)
        ).all()
        
        created, skipped, failed = 0, 0, 0
        
        for i, product in enumerate(local_products, 1):
            logging.info(f"\n{'='*60}")
            logging.info(f"[{i}/{len(local_products)}] {product.name_en or product.name_ar} (SKU: {product.composite_sku})")
            
            if not product.composite_sku:
                logging.warning("  -> ⚠️ No SKU. Skipping.")
                failed += 1
                continue
            
            try:
                if self._find_product_by_sku(product.composite_sku):
                    logging.info("  -> ⏭️ Already exists. Skipping.")
                    skipped += 1
                else:
                    self.create_product_full_cycle(product)
                    created += 1
            except Exception as e:
                logging.error(f"  -> ❌ Failed: {e}", exc_info=True)
                failed += 1
        
        summary = f"\n{'='*80}\n📊 Summary:\n  ✅ Created: {created}\n  ⏭️ Skipped: {skipped}\n  ❌ Failed: {failed}\n{'='*80}"
        logging.info(summary)
        return summary

    def create_product_full_cycle(self, product):
        """دورة إنشاء منتج كاملة مع تأخير تعيين التصنيفات."""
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

        # الخطوة 1: جهز البيانات (الصور والتصنيفات)
        categories_en, categories_ar = self._handle_categories_wpml(product)
        images = self._handle_images(product)
        en_id, ar_id = None, None

        try:
            # ========== الخطوة 2: إنشاء المنتج الإنجليزي (بدون تصنيفات) ==========
            logging.info(f"  -> 🇬🇧 Creating EN product (vendor {vendor_id})...")
            product_data_en = {
                "name": product.name_en or product.name_ar, "type": "simple",
                "sku": product.composite_sku, "lang": "en", "status": "publish",
                "regular_price": str(product.price) if product.price is not None else "0",
                "images": images,
                "short_description": product.short_description_en or "",
                "description": product.long_description_en or ""
            }
            resp_en = requests.post(api_url_wc, auth=vendor_auth, json=product_data_en, timeout=30)
            if resp_en.status_code not in [200, 201]:
                logging.error(f"  -> ❌ Failed EN: {resp_en.status_code} - {resp_en.text[:300]}")
                self._record_publishing_status(product.id, None, "FAILURE")
                return
            en_id = resp_en.json()['id']
            logging.info(f"  -> ✅ EN created: ID {en_id}")

            # ========== الخطوة 3: إنشاء المنتج العربي (بدون تصنيفات) ==========
            if product.name_ar:
                logging.info("  -> 🇸🇦 Creating AR product...")
                product_data_ar = {
                    "name": product.name_ar, "type": "simple", "lang": "ar", "status": "publish",
                    "regular_price": str(product.price) if product.price is not None else "0",
                    "images": images,
                    "short_description": product.short_description_ar or "",
                    "description": product.long_description_ar or ""
                }
                resp_ar = requests.post(api_url_wc, auth=vendor_auth, json=product_data_ar, timeout=30)
                if resp_ar.status_code not in [200, 201]:
                    logging.error(f"  -> ❌ Failed AR: {resp_ar.status_code} - {resp_ar.text[:300]}")
                    self._record_publishing_status(product.id, str(en_id), "PARTIAL")
                    return
                ar_id = resp_ar.json()['id']
                logging.info(f"  -> ✅ AR created: ID {ar_id}")

                # ========== الخطوة 4: ربط الترجمات ==========
                logging.info(f"  -> 🔗 Linking EN:{en_id} <-> AR:{ar_id}...")
                link_payload = {"original_id": en_id, "translation_id": ar_id, "translation_lang": "ar"}
                resp_link = requests.post(api_url_custom_link, auth=self.admin_auth, json=link_payload, timeout=15)
                if resp_link.status_code != 200:
                    logging.error(f"  -> ❌ WPML link failed: {resp_link.text[:200]}")
                else:
                    logging.info("  -> ✅ WPML linked successfully")
                
                update_sku_payload = {"sku": product.composite_sku}
                requests.put(f"{api_url_wc}/{ar_id}", auth=self.admin_auth, json=update_sku_payload, timeout=15)

            # ========== الخطوة 5: تعيين التصنيفات (بعد الربط) ==========
            logging.info(f"  -> 🔄 Setting final categories...")
            if categories_en:
                resp_cat_en = requests.put(f"{api_url_wc}/{en_id}", auth=self.admin_auth, json={"categories": categories_en}, timeout=15)
                if resp_cat_en.status_code == 200: logging.info(f"  -> ✅ Set categories for EN product")
                else: logging.warning(f"  -> ⚠️ Failed to set EN categories: {resp_cat_en.status_code}")
            
            if categories_ar and ar_id:
                resp_cat_ar = requests.put(f"{api_url_wc}/{ar_id}", auth=self.admin_auth, json={"categories": categories_ar}, timeout=15)
                if resp_cat_ar.status_code == 200: logging.info(f"  -> ✅ Set categories for AR product")
                else: logging.warning(f"  -> ⚠️ Failed to set AR categories: {resp_cat_ar.status_code}")

            # ========== الخطوة 6: إضافة الماركة ==========
            brand_id = self._find_brand_from_cache(product.brand_en)
            if brand_id:
                logging.info(f"  -> 🏷️ Adding brand {brand_id} using WP Core API...")
                brand_payload = {BRAND_TAXONOMY_NAME: [brand_id]}
                
                resp_brand_en = requests.post(f"{api_url_wp}/{en_id}", auth=self.admin_auth, json=brand_payload, timeout=10)
                if resp_brand_en.status_code == 200: logging.info("  -> ✅ Brand added to EN product.")
                else: logging.error(f"  -> ❌ Failed to add brand to EN: {resp_brand_en.status_code} - {resp_brand_en.text[:100]}")

                if ar_id:
                    resp_brand_ar = requests.post(f"{api_url_wp}/{ar_id}", auth=self.admin_auth, json=brand_payload, timeout=10)
                    if resp_brand_ar.status_code == 200: logging.info("  -> ✅ Brand added to AR product.")
                    else: logging.error(f"  -> ❌ Failed to add brand to AR: {resp_brand_ar.status_code} - {resp_brand_ar.text[:100]}")
            
            self._record_publishing_status(product.id, str(en_id), "SUCCESS")
            logging.info(f"  -> 🎉 Completed!")

        except Exception as e:
            logging.error(f"  -> ❌ Exception in create_product_full_cycle: {e}", exc_info=True)
            if en_id:
                self._record_publishing_status(product.id, str(en_id), "PARTIAL" if ar_id else "FAILURE")
            else:
                self._record_publishing_status(product.id, None, "FAILURE")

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
                if published_id: existing.published_id = published_id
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
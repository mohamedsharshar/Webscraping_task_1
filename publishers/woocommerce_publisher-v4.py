import os
import logging
import requests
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

# --- القواميس المحدثة ---
SPIDER_TO_VENDOR_MAP = {
    'alayedhoses': 4,
    'aptools': 5,
    'electric_house': 6,
    'madar': 12,
    'saudiceramics': 8,
    'sikaksa': 9,
    'zamilco': 10
}

VENDOR_AUTH_MAP = {}
for spider_name, vendor_id in SPIDER_TO_VENDOR_MAP.items():
    # تعديل الأسماء لتتوافق مع .env (حروف كبيرة، واستبدال المسافات والشرطات بـ _)
    env_prefix = spider_name.upper().replace(' ', '_').replace('-', '_')
    env_user_key = f"{env_prefix}_USER"
    env_pass_key = f"{env_prefix}_APP_PASSWORD"
    
    vendor_user = os.getenv(env_user_key)
    vendor_pass = os.getenv(env_pass_key)
    
    if vendor_user and vendor_pass:
        VENDOR_AUTH_MAP[vendor_id] = HTTPBasicAuth(vendor_user, vendor_pass)
        logging.info(f"Loaded credentials for vendor ID: {vendor_id} ({spider_name})")
    else:
        logging.warning(f"Could not find credentials for {spider_name}. Missing {env_user_key} or {env_pass_key}.")

class WooCommercePublisher:
    PLATFORM_NAME = "woocommerce"

    def __init__(self):
        logging.info("Initializing WooCommercePublisher (Final Production Version)...")
        if not all([WC_STORE_URL, ADMIN_USER, ADMIN_APP_PASSWORD]):
            raise ValueError("Required admin credentials are missing.")
        if not VENDOR_AUTH_MAP:
            logging.warning("VENDOR_AUTH_MAP is empty.")

        self.admin_auth = HTTPBasicAuth(ADMIN_USER, ADMIN_APP_PASSWORD)
        database_url = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        self.engine = create_engine(database_url)
        self.Session = sessionmaker(bind=self.engine)
        self.session = self.Session()
        self.brand_cache = {}
        self._load_existing_brands()
        logging.info("WooCommercePublisher initialized successfully.")

    def _load_existing_brands(self):
        try:
            import json
            if os.path.exists('brands_mapping.json'):
                with open('brands_mapping.json', 'r', encoding='utf-8') as f: self.brand_cache = json.load(f)
                logging.info(f"Loaded {len(self.brand_cache)} brand mappings.")
        except Exception as e: logging.error(f"Error loading brand cache: {e}")

    def _find_brand_from_cache(self, brand_name):
        """
        يبحث عن البراند في الكاش فقط ولا يقوم بإنشاء براند جديد.
        """
        if not brand_name: return None
        brand_name_lower = brand_name.lower().strip()
        if brand_name_lower in self.brand_cache:
            return self.brand_cache[brand_name_lower]['id']
        
        logging.warning(f"  -> Brand '{brand_name}' not found in approved brands list (brands_mapping.json). Skipping brand assignment.")
        return None

    def _find_product_by_sku(self, sku):
        """بحث مباشر عن المنتج باستخدام صلاحيات الأدمن."""
        try:
            url = f"{WC_STORE_URL}/wp-json/wc/v3/products"
            response = requests.get(url, auth=self.admin_auth, params={"sku": sku})
            return response.json()[0] if response.status_code == 200 and response.json() else None
        except Exception as e:
            logging.error(f"Error finding product by SKU {sku}: {e}"); return None

    def sync_products(self):
        logging.info("🚀 Starting full product sync...")
        local_products = self.session.query(Product).options(joinedload(Product.site)).all()
        created, updated, failed = 0, 0, 0
        for i, product in enumerate(local_products, 1):
            logging.info(f"[{i}/{len(local_products)}] Processing SKU: {product.composite_sku}")
            if not product.composite_sku: failed += 1; continue
            
            try:
                existing_product = self._find_product_by_sku(product.composite_sku)
                if existing_product:
                    logging.info(f"  -> Product with SKU {product.composite_sku} already exists. Skipping creation.")
                    # يمكنك إضافة منطق التحديث هنا إذا أردت
                    # self.update_product(product, existing_product)
                    updated += 1
                else:
                    self.create_product_full_cycle(product)
                    created += 1
            except Exception as e:
                logging.error(f"Failed to process product {product.id}: {e}", exc_info=True); failed += 1
        
        summary = f"Sync completed: {created} created, {updated} skipped, {failed} failed."
        logging.info(summary); return summary

    def create_product_full_cycle(self, product):
        vendor_id = SPIDER_TO_VENDOR_MAP.get(product.site.name)
        if not vendor_id: logging.warning(f"  -> No vendor for site '{product.site.name}'. Skip."); return

        vendor_auth = VENDOR_AUTH_MAP.get(vendor_id)
        if not vendor_auth: logging.error(f"  -> No App Password for vendor ID {vendor_id}. Skip."); return

        api_url_wc = f"{WC_STORE_URL}/wp-json/wc/v3/products"
        api_url_wp = f"{WC_STORE_URL}/wp-json/wp/v2/products"
        api_url_custom_link = f"{WC_STORE_URL}/wp-json/custom/v1/link-translations"

        # --- إنشاء المنتج الإنجليزي (بواسطة البائع) ---
        logging.info(f"  -> 🇬🇧 Creating EN product as vendor (ID: {vendor_id})...")
        product_data_en = {
            "name": product.name_en or product.name_ar, "type": "simple", "sku": product.composite_sku,
            "regular_price": str(product.price) if product.price is not None else "0", "lang": "en"
        }
        resp_en = requests.post(api_url_wc, auth=vendor_auth, json=product_data_en)
        
        # --- معالجة خطأ "lookup table" ---
        if resp_en.status_code == 400 and "lookup table" in resp_en.text:
            logging.warning("  -> SKU already in lookup table. Attempting to find and update existing product instead.")
            existing_product = self._find_product_by_sku(product.composite_sku)
            if existing_product:
                # self.update_product(product, existing_product) # يمكنك تفعيل هذا السطر للتحديث
                logging.info("  -> Found product, skipping for now.")
            return

        if resp_en.status_code not in [200, 201]:
            logging.error(f"  -> ❌ Failed to create EN product: {resp_en.text}"); self._record_publishing_status(product.id, None, "FAILURE"); return
        en_id = resp_en.json()['id']
        logging.info(f"  -> ✅ EN product created: ID {en_id}")

        # ... (بقية الكود يبقى كما هو)
        ar_id = None
        if product.name_ar:
            logging.info("  -> 🇸🇦 Creating AR product as vendor...")
            product_data_ar = {"name": product.name_ar, "regular_price": str(product.price) if product.price is not None else "0", "lang": "ar"}
            resp_ar = requests.post(api_url_wc, auth=vendor_auth, json=product_data_ar)
            if resp_ar.status_code not in [200, 201]:
                logging.error(f"  -> ❌ Failed to create AR product: {resp_ar.text}"); self._record_publishing_status(product.id, str(en_id), "PARTIAL"); return
            ar_id = resp_ar.json()['id']
            logging.info(f"  -> ✅ AR product created: ID {ar_id}")

            logging.info(f"  -> 🔗 Linking translations ({ar_id} -> {en_id}) as admin...")
            link_payload = {"original_id": en_id, "translation_id": ar_id, "translation_lang": "ar"}
            resp_link = requests.post(api_url_custom_link, auth=self.admin_auth, json=link_payload)
            if resp_link.status_code != 200: logging.error(f"  -> ❌ WPML linking failed: {resp_link.text}"); return
            logging.info("  -> ✅ Products linked via WPML.")

        brand_id = self._find_brand_from_cache(product.brand_en) # استخدام الدالة الجديدة
        if brand_id:
            brand_payload = {BRAND_TAXONOMY_NAME: [brand_id]}
            logging.info("  -> 🏷️ Adding brand to products as admin...")
            requests.post(f"{api_url_wp}/{en_id}", auth=self.admin_auth, json=brand_payload)
            if ar_id: requests.post(f"{api_url_wp}/{ar_id}", auth=self.admin_auth, json=brand_payload)
            logging.info("  -> ✅ Brand update requests sent.")
        
        self._record_publishing_status(product.id, str(en_id), "SUCCESS")

    def _record_publishing_status(self, product_id, published_id, status):
        try:
            existing_status = self.session.query(PublishingStatus).filter_by(product_id=product_id, platform_name=self.PLATFORM_NAME).first()
            if existing_status:
                existing_status.last_sync_at = datetime.utcnow(); existing_status.last_sync_status = status
                if published_id: existing_status.published_id = published_id
            else:
                self.session.add(PublishingStatus(product_id=product_id, platform_name=self.PLATFORM_NAME, published_id=published_id or "UNKNOWN", last_sync_status=status))
            self.session.commit()
        except Exception as e:
            logging.error(f"Failed to record publishing status: {e}"); self.session.rollback()
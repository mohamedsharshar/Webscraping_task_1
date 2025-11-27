import os
import logging
from datetime import datetime
from woocommerce import API
from sqlalchemy.orm import sessionmaker, joinedload
from sqlalchemy import create_engine
from dashboard.db.models import Product, PublishingStatus, Site

# --- إعدادات الاتصال ---
WC_STORE_URL = os.getenv("WC_STORE_URL")
WC_CONSUMER_KEY = os.getenv("WC_CONSUMER_KEY")
WC_CONSUMER_SECRET = os.getenv("WC_CONSUMER_SECRET")

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")

# --- قاموس ربط المواقع بمعرفات البائعين في Dokan ---
SPIDER_TO_VENDOR_MAP = {
    'alayedhoses': 4,
    'aptools': 5,
    'electric_house': 6,
    'madar': 7,
    'saudiceramics': 8,
    'sikaksa': 9,
    'zamilco': 10
}

# --- إعدادات البراند ---
BRAND_METHOD = os.getenv("BRAND_METHOD", "attribute")
BRAND_TAXONOMY_NAME = os.getenv("BRAND_TAXONOMY_NAME", "product_brand")
BRAND_ATTRIBUTE_SLUG = os.getenv("BRAND_ATTRIBUTE_SLUG", "pa_brand")
BRAND_ATTRIBUTE_NAME = os.getenv("BRAND_ATTRIBUTE_NAME", "Brand")
BRAND_ATTRIBUTE_ID = os.getenv("BRAND_ATTRIBUTE_ID", None)

class WooCommercePublisher:
    PLATFORM_NAME = "woocommerce"

    def __init__(self):
        logging.info("Initializing WooCommercePublisher...")
        required_env_vars = {
            "WC_STORE_URL": WC_STORE_URL,
            "WC_CONSUMER_KEY": WC_CONSUMER_KEY,
            "WC_CONSUMER_SECRET": WC_CONSUMER_SECRET,
            "DB_USER": DB_USER,
            "DB_PASSWORD": DB_PASSWORD,
            "DB_HOST": DB_HOST,
            "DB_NAME": DB_NAME
        }
        missing_vars = [key for key, value in required_env_vars.items() if not value]
        if missing_vars:
            error_message = f"Missing required environment variables: {', '.join(missing_vars)}."
            logging.error(error_message)
            raise ValueError(error_message)
        
        self.wcapi = API(
            url=WC_STORE_URL,
            consumer_key=WC_CONSUMER_KEY,
            consumer_secret=WC_CONSUMER_SECRET,
            version="wc/v3",
            timeout=60
        )
        
        database_url = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        self.engine = create_engine(database_url)
        self.Session = sessionmaker(bind=self.engine)
        self.session = self.Session()
        
        self.category_cache = {}
        self.translation_cache = {}
        self.brand_cache = {}
        
        # تحميل البراندات الموجودة من الملف
        self._load_existing_brands()
        
        # اكتشاف معرف Brand Attribute تلقائياً إذا لم يكن محدداً
        self.brand_attribute_id = None
        if BRAND_METHOD == "attribute":
            self._auto_detect_brand_attribute()
        
        logging.info(f"WooCommerce API initialized. Brand method: {BRAND_METHOD}")
        if self.brand_cache:
            logging.info(f"Loaded {len(self.brand_cache)} existing brands from cache")

    def _load_existing_brands(self):
        """تحميل البراندات الموجودة من ملف brands_mapping.json"""
        try:
            import json
            import os
            
            mapping_file = 'brands_mapping.json'
            
            if os.path.exists(mapping_file):
                with open(mapping_file, 'r', encoding='utf-8') as f:
                    self.brand_cache = json.load(f)
                logging.info(f"✅ Loaded {len(self.brand_cache)} brands from {mapping_file}")
            else:
                logging.warning(f"⚠️  Brand mapping file not found: {mapping_file}")
                logging.warning("   Run 'python advanced_brand_detection.py' first to generate it")
                
        except Exception as e:
            logging.error(f"Error loading brand cache: {e}")
            self.brand_cache = {}

    def _auto_detect_brand_attribute(self):
        """اكتشاف معرف Brand Attribute تلقائياً"""
        global BRAND_ATTRIBUTE_ID
        
        if BRAND_ATTRIBUTE_ID:
            try:
                self.brand_attribute_id = int(BRAND_ATTRIBUTE_ID)
                logging.info(f"Using Brand Attribute ID from .env: {self.brand_attribute_id}")
                return
            except:
                pass
        
        try:
            logging.info("Auto-detecting Brand Attribute...")
            response = self.wcapi.get("products/attributes").json()
            
            if response and isinstance(response, list):
                for attr in response:
                    if attr.get('slug') == BRAND_ATTRIBUTE_SLUG or 'brand' in attr.get('name', '').lower():
                        self.brand_attribute_id = attr['id']
                        logging.info(f"✅ Brand Attribute detected: ID={self.brand_attribute_id}, Name={attr['name']}, Slug={attr['slug']}")
                        return
                
                logging.warning(f"⚠️  Brand Attribute with slug '{BRAND_ATTRIBUTE_SLUG}' not found.")
            else:
                logging.warning("Could not retrieve attributes list")
                
        except Exception as e:
            logging.error(f"Error auto-detecting Brand Attribute: {e}")
        
        self.brand_attribute_id = None

    def _find_product_by_sku(self, sku):
        """البحث عن منتج بواسطة SKU في جميع اللغات"""
        try:
            response = self.wcapi.get("products", params={"sku": sku}).json()
            
            if response and len(response) > 0:
                for product in response:
                    translations = self._get_translation_info(product['id'])
                    if not translations or product.get('lang') == 'en':
                        return product
                return response[0]
            
            response_en = self.wcapi.get("products", params={"sku": sku, "lang": "en"}).json()
            if response_en and len(response_en) > 0:
                return response_en[0]
            
            response_ar = self.wcapi.get("products", params={"sku": sku, "lang": "ar"}).json()
            if response_ar and len(response_ar) > 0:
                ar_product = response_ar[0]
                translations = self._get_translation_info(ar_product['id'])
                if translations and 'en' in translations:
                    en_id = translations['en']['id']
                    en_product = self.wcapi.get(f"products/{en_id}").json()
                    if en_product and 'id' in en_product:
                        return en_product
                return ar_product
            
            return None
            
        except Exception as e:
            logging.error(f"Error searching for product with SKU {sku}: {e}")
            return None

    def _get_translation_info(self, object_id, object_type='post'):
        """الحصول على معلومات الترجمة لمنتج أو فئة"""
        cache_key = f"{object_type}_{object_id}"
        if cache_key in self.translation_cache:
            return self.translation_cache[cache_key]
        
        try:
            endpoint = f"wpml/v1/translations/{object_type}/{object_id}"
            response = self.wcapi.get(endpoint).json()
            if response and 'translations' in response:
                self.translation_cache[cache_key] = response['translations']
                return response['translations']
        except Exception as e:
            logging.debug(f"Could not get translation info for {object_type} {object_id}: {e}")
        
        return {}

    def _find_or_create_brand_taxonomy(self, brand_name, lang):
        """البحث عن براند في الكاش أو إنشائه كـ Taxonomy"""
        if not brand_name or not brand_name.strip():
            return None
        
        brand_name_lower = brand_name.lower().strip()
        
        if brand_name_lower in self.brand_cache:
            cached_brand = self.brand_cache[brand_name_lower]
            logging.info(f"✅ Found brand '{brand_name}' in cache with ID: {cached_brand['id']}")
            return cached_brand['id']
        
        slug = brand_name.lower().replace(' ', '-').replace('_', '-').strip()
        if slug in self.brand_cache:
            cached_brand = self.brand_cache[slug]
            logging.info(f"✅ Found brand '{brand_name}' in cache by slug with ID: {cached_brand['id']}")
            return cached_brand['id']
        
        try:
            logging.info(f"🔍 Searching for brand '{brand_name}' via API...")
            
            endpoint = f"{BRAND_TAXONOMY_NAME}"
            search_params = {"slug": slug, "per_page": 10}
            
            response = self.wcapi.get(endpoint, params=search_params)
            
            if response.status_code != 200:
                logging.error(f"❌ API returned status {response.status_code}")
                return None
            
            result = response.json()
            
            if isinstance(result, dict) and 'message' in result:
                logging.error(f"❌ API error: {result.get('message', 'Unknown error')}")
                return None
            
            if isinstance(result, list) and len(result) > 0:
                for term in result:
                    if term.get('slug') == slug or term.get('name', '').lower() == brand_name_lower:
                        brand_id = term['id']
                        
                        self.brand_cache[brand_name_lower] = {
                            'id': brand_id,
                            'name': term['name'],
                            'slug': term['slug']
                        }
                        
                        logging.info(f"✅ Found existing brand '{brand_name}' with ID: {brand_id}")
                        return brand_id
            
            logging.info(f"🔨 Creating new brand '{brand_name}'...")
            data = {
                "name": brand_name,
                "slug": slug
            }
            
            create_response = self.wcapi.post(endpoint, data)
            
            if create_response.status_code not in [200, 201]:
                logging.error(f"❌ Failed to create brand: {create_response.status_code}")
                return None
            
            created = create_response.json()
            
            if created and 'id' in created:
                brand_id = created['id']
                
                self.brand_cache[brand_name_lower] = {
                    'id': brand_id,
                    'name': created['name'],
                    'slug': created['slug']
                }
                
                logging.info(f"✅ Created brand '{brand_name}' with ID: {brand_id}")
                return brand_id
            else:
                logging.error(f"❌ Failed to create brand '{brand_name}': Invalid response")
                return None
                
        except Exception as e:
            logging.error(f"❌ Error handling brand '{brand_name}': {e}", exc_info=True)
            return None

    def _find_or_create_brand_term(self, brand_name, lang='en'):
        """البحث عن أو إنشاء Brand Term في Attribute"""
        if not brand_name or not brand_name.strip() or not self.brand_attribute_id:
            return None
        
        cache_key = f"{lang}_{brand_name.lower()}"
        if cache_key in self.brand_cache:
            return self.brand_cache[cache_key]
        
        try:
            slug = brand_name.lower().replace(' ', '-').replace('_', '-').strip()
            
            endpoint = f"products/attributes/{self.brand_attribute_id}/terms"
            search_params = {"slug": slug, "per_page": 100}
            
            response = self.wcapi.get(endpoint, params=search_params).json()
            
            if response and len(response) > 0:
                for term in response:
                    if term['slug'] == slug:
                        self.brand_cache[cache_key] = term['name']
                        logging.info(f"Found existing brand term '{brand_name}' with slug: {slug}")
                        return term['name']
            
            logging.info(f"Creating brand term '{brand_name}'")
            data = {
                "name": brand_name,
                "slug": slug
            }
            
            create_response = self.wcapi.post(endpoint, data).json()
            
            if create_response and 'id' in create_response:
                self.brand_cache[cache_key] = create_response['name']
                logging.info(f"Created brand term '{brand_name}' with ID: {create_response['id']}")
                return create_response['name']
            else:
                logging.error(f"Failed to create brand term '{brand_name}': {create_response.get('message', 'Unknown error')}")
                return None
                
        except Exception as e:
            logging.error(f"Error handling brand term '{brand_name}': {e}")
            return None

    def _handle_brand(self, product, lang='en'):
        """معالجة البراند - نستخدم فقط brand_en"""
        brand_name = product.brand_en
        
        if not brand_name or not brand_name.strip():
            return None
        
        logging.info(f"🏷️  Processing brand: '{brand_name}'")
        
        if BRAND_METHOD == "taxonomy":
            brand_id = self._find_or_create_brand_taxonomy(brand_name, 'en')
            if brand_id:
                return {
                    "type": "taxonomy",
                    "data": {BRAND_TAXONOMY_NAME: [{"id": brand_id}]}
                }
            else:
                logging.warning(f"⚠️  Could not process brand '{brand_name}'")
                return None
        
        elif BRAND_METHOD == "attribute":
            if not self.brand_attribute_id:
                logging.warning(f"Brand Attribute ID not configured. Skipping brand '{brand_name}'")
                return None
            
            brand_term = self._find_or_create_brand_term(brand_name, lang)
            
            if brand_term:
                return {
                    "type": "attribute",
                    "data": {
                        "id": self.brand_attribute_id,
                        "name": BRAND_ATTRIBUTE_NAME,
                        "option": brand_term,
                        "visible": True
                    }
                }
        
        elif BRAND_METHOD == "meta":
            return {
                "type": "meta",
                "data": {
                    "key": "_brand",
                    "value": brand_name
                }
            }
        
        return None

    def _find_or_create_category(self, name, lang, parent_id=None, translation_of=None):
        """البحث عن فئة أو إنشاؤها مع دعم كامل لـ WPML"""
        if not name or not name.strip():
            return None
        
        cache_key = f"{lang}_{name.lower()}_{parent_id or 0}_{translation_of or 0}"
        if cache_key in self.category_cache:
            return self.category_cache[cache_key]
        
        try:
            slug = name.lower().replace(' ', '-').replace('_', '-').strip()
            
            search_params = {"slug": slug, "lang": lang, "per_page": 10}
            if parent_id:
                search_params["parent"] = parent_id
            
            response = self.wcapi.get("products/categories", params=search_params)
            
            if response.status_code == 200:
                result = response.json()
                
                if isinstance(result, list) and len(result) > 0:
                    for cat in result:
                        if cat.get('parent', 0) == (parent_id or 0):
                            cat_info = {
                                'id': cat['id'],
                                'slug': cat['slug']
                            }
                            self.category_cache[cache_key] = cat_info
                            logging.info(f"Found existing category '{name}' (lang: {lang}) with ID: {cat_info['id']}")
                            return cat_info
            
            logging.info(f"Creating category '{name}' in lang '{lang}'")
            data = {
                "name": name,
                "slug": slug,
                "lang": lang
            }
            
            if parent_id:
                data["parent"] = parent_id
            
            if translation_of:
                data["translation_of"] = translation_of
            
            create_response = self.wcapi.post("products/categories", data)
            
            if create_response.status_code in [200, 201]:
                created = create_response.json()
                
                if created and 'id' in created:
                    cat_info = {
                        'id': created['id'],
                        'slug': created['slug']
                    }
                    self.category_cache[cache_key] = cat_info
                    logging.info(f"Created category '{name}' with ID: {cat_info['id']}")
                    return cat_info
            
            retry_response = self.wcapi.get("products/categories", params=search_params)
            if retry_response.status_code == 200:
                retry_result = retry_response.json()
                if isinstance(retry_result, list) and len(retry_result) > 0:
                    for cat in retry_result:
                        if cat.get('parent', 0) == (parent_id or 0):
                            cat_info = {
                                'id': cat['id'],
                                'slug': cat['slug']
                            }
                            self.category_cache[cache_key] = cat_info
                            logging.info(f"Found category '{name}' on retry with ID: {cat_info['id']}")
                            return cat_info
            
            logging.error(f"Failed to create/find category '{name}'")
            return None
                
        except Exception as e:
            logging.error(f"Error handling category '{name}': {e}", exc_info=True)
            return None

    def _handle_categories_wpml(self, product):
        """معالجة الفئات باستخدام WPML بشكل صحيح"""
        category_ids_en = []
        category_ids_ar = []
        
        parent_id_en = None
        main_cat_id_en = None
        sub_cat_id_en = None
        
        if product.main_category_en:
            main_cat_info = self._find_or_create_category(product.main_category_en, 'en')
            if main_cat_info:
                category_ids_en.append(main_cat_info['id'])
                main_cat_id_en = main_cat_info['id']
                parent_id_en = main_cat_info['id']
                
                if product.sub_category_en:
                    sub_cat_info = self._find_or_create_category(
                        product.sub_category_en,
                        'en',
                        parent_id=parent_id_en
                    )
                    if sub_cat_info:
                        category_ids_en.append(sub_cat_info['id'])
                        sub_cat_id_en = sub_cat_info['id']
                        parent_id_en = sub_cat_info['id']
                        
                        if product.sub_sub_category_en:
                            sub_sub_cat_info = self._find_or_create_category(
                                product.sub_sub_category_en,
                                'en',
                                parent_id=parent_id_en
                            )
                            if sub_sub_cat_info:
                                category_ids_en.append(sub_sub_cat_info['id'])
        
        parent_id_ar = None
        
        if product.main_category_ar and main_cat_id_en:
            main_cat_info_ar = self._find_or_create_category(
                product.main_category_ar,
                'ar',
                translation_of=main_cat_id_en
            )
            if main_cat_info_ar:
                category_ids_ar.append(main_cat_info_ar['id'])
                parent_id_ar = main_cat_info_ar['id']
                
                if product.sub_category_ar and sub_cat_id_en:
                    sub_cat_info_ar = self._find_or_create_category(
                        product.sub_category_ar,
                        'ar',
                        parent_id=parent_id_ar,
                        translation_of=sub_cat_id_en
                    )
                    if sub_cat_info_ar:
                        category_ids_ar.append(sub_cat_info_ar['id'])
                        parent_id_ar = sub_cat_info_ar['id']
                        
                        if product.sub_sub_category_ar:
                            sub_sub_cat_info_ar = self._find_or_create_category(
                                product.sub_sub_category_ar,
                                'ar',
                                parent_id=parent_id_ar,
                                translation_of=category_ids_en[-1] if len(category_ids_en) > 2 else None
                            )
                            if sub_sub_cat_info_ar:
                                category_ids_ar.append(sub_sub_cat_info_ar['id'])
        
        return [{"id": cat_id} for cat_id in category_ids_en], [{"id": cat_id} for cat_id in category_ids_ar]

    def _handle_images(self, product):
        """معالجة الصور"""
        images_data = []
        image_urls_set = set()
        
        if product.thumbnail_url:
            image_urls_set.add(product.thumbnail_url)
        
        for image_obj in product.images[:10]:
            image_urls_set.add(image_obj.image_url)
        
        for i, url in enumerate(list(image_urls_set)):
            images_data.append({"src": url, "position": i})
        
        return images_data
    
    def sync_products(self):
        """مزامنة جميع المنتجات مع WooCommerce"""
        logging.info("Starting full product sync with WooCommerce...")
        
        local_products = self.session.query(Product).options(
            joinedload(Product.images),
            joinedload(Product.site)
        ).all()
        
        total = len(local_products)
        logging.info(f"Found {total} products in the local database to sync.")
        
        success_count = 0
        update_count = 0
        fail_count = 0
        
        for i, product in enumerate(local_products):
            logging.info(f"[{i+1}/{total}] Processing product ID: {product.id}, SKU: {product.composite_sku}")
            
            if not product.composite_sku:
                logging.warning(f"  -> Skipping product ID {product.id} due to missing composite_sku.")
                fail_count += 1
                continue
            
            try:
                existing_wc_product = self._find_product_by_sku(product.composite_sku)
                
                if existing_wc_product:
                    self.update_product(product, existing_wc_product)
                    update_count += 1
                else:
                    self.create_product_wpml(product)
                    success_count += 1
                    
            except Exception as e:
                logging.error(f"  -> Unhandled error syncing product ID {product.id}: {e}", exc_info=True)
                self.session.rollback()
                fail_count += 1
        
        self.session.close()
        
        summary = (
            f"Sync completed: {total} total products | "
            f"{success_count} created | {update_count} updated | {fail_count} failed"
        )
        logging.info(summary)
        return summary

    def create_product_wpml(self, product):
        """إنشاء منتج متعدد اللغات في WooCommerce - مع إصلاح مشكلة البراند"""
        logging.info(f"  -> Creating new multilingual product for SKU: {product.composite_sku}")
        
        vendor_id = SPIDER_TO_VENDOR_MAP.get(product.site.name)
        if not vendor_id:
            logging.warning(f"  -> No vendor mapping for site '{product.site.name}'. Skipping.")
            return

        categories_en, categories_ar = self._handle_categories_wpml(product)
        images = self._handle_images(product)
        
        # معالجة البراند للغة الإنجليزية
        brand_en_info = self._handle_brand(product, 'en')
        
        # بناء الـ payload الأساسي للمنتج الإنجليزي
        product_data_en = {
            "name": product.name_en or product.name_ar,
            "lang": "en",
            "type": "simple",
            "sku": product.composite_sku,
            "regular_price": str(product.price) if product.price is not None else "0",
            "description": product.long_description_en or "",
            "short_description": product.short_description_en or "",
            "categories": categories_en,
            "images": images,
            "manage_stock": True,
            "stock_quantity": product.stock_quantity if product.stock_quantity is not None else 0,
            "stock_status": "instock" if product.stock_status == "متوفر" else "outofstock",
            "author": vendor_id,
            "meta_data": [
                {"key": "_dokan_vendor_id", "value": str(vendor_id)}
            ]
        }
        
        ################################################
        # BRAND FIX - SECTION 1: English Product Creation
        ################################################
        if brand_en_info:
            brand_type = brand_en_info.get("type")
            brand_data = brand_en_info.get("data")
            
            logging.info(f"  -> Adding brand with method: {brand_type}")
            
            if brand_type == "taxonomy":
                # تغيير الصيغة: من [{"id": 323}] إلى [323]
                taxonomy_name = list(brand_data.keys())[0]
                brand_ids = [item["id"] for item in brand_data[taxonomy_name]]
                product_data_en[taxonomy_name] = brand_ids
                logging.info(f"  -> Brand added as taxonomy: {taxonomy_name} = {brand_ids}")
                
            elif brand_type == "attribute":
                if "attributes" not in product_data_en:
                    product_data_en["attributes"] = []
                product_data_en["attributes"].append(brand_data)
                logging.info(f"  -> Brand added as attribute: {brand_data.get('name')}")
                
            elif brand_type == "meta":
                product_data_en["meta_data"].append(brand_data)
                logging.info(f"  -> Brand added as meta: {brand_data.get('key')}")
        else:
            logging.warning(f"  -> No brand information available for product")
        ################################################
        # END BRAND FIX - SECTION 1
        ################################################
        
        # إرسال المنتج الإنجليزي
        logging.info(f"  -> Sending product data: {product_data_en.get('name')}")
        response_en = self.wcapi.post("products", product_data_en).json()
        
        if not (response_en and 'id' in response_en):
            error_msg = response_en.get('message', 'Unknown error')
            logging.error(f"  -> FAILED to create English product: {error_msg}")
            
            if 'SKU' in error_msg or 'lookup table' in error_msg:
                logging.info(f"  -> SKU conflict detected. Attempting to find and update existing product...")
                existing = self._find_product_by_sku(product.composite_sku)
                if existing:
                    self.update_product(product, existing)
                    return
            
            self._record_publishing_status(product.id, None, "FAILURE")
            return
        
        wc_id_en = response_en['id']
        logging.info(f"  -> ✅ English product created with ID: {wc_id_en}, vendor: {vendor_id}")
        
        # إنشاء الترجمة العربية
        if product.name_ar:
            product_data_ar = {
                "name": product.name_ar,
                "lang": "ar",
                "translation_of": wc_id_en,
                "type": "simple",
                "regular_price": str(product.price) if product.price is not None else "0",
                "manage_stock": True,
                "stock_quantity": product.stock_quantity if product.stock_quantity is not None else 0,
                "stock_status": "instock" if product.stock_status == "متوفر" else "outofstock",
                "categories": categories_ar,
                "images": images,
                "description": product.long_description_ar or "",
                "short_description": product.short_description_ar or "",
                "author": vendor_id,
                "meta_data": [
                    {"key": "_dokan_vendor_id", "value": str(vendor_id)}
                ]
            }
            
            ################################################
            # BRAND FIX - SECTION 2: Arabic Product Creation
            ################################################
            if brand_en_info:
                brand_type = brand_en_info.get("type")
                brand_data = brand_en_info.get("data")
                
                if brand_type == "taxonomy":
                    taxonomy_name = list(brand_data.keys())[0]
                    brand_ids = [item["id"] for item in brand_data[taxonomy_name]]
                    product_data_ar[taxonomy_name] = brand_ids
                    
                elif brand_type == "attribute":
                    if "attributes" not in product_data_ar:
                        product_data_ar["attributes"] = []
                    product_data_ar["attributes"].append(brand_data)
                    
                elif brand_type == "meta":
                    product_data_ar["meta_data"].append(brand_data)
            ################################################
            # END BRAND FIX - SECTION 2
            ################################################
            
            response_ar = self.wcapi.post("products", product_data_ar).json()
            
            if not (response_ar and 'id' in response_ar):
                logging.error(f"  -> FAILED to create Arabic translation: {response_ar.get('message', 'Unknown error')}")
                self._record_publishing_status(product.id, str(wc_id_en), "PARTIAL_SUCCESS")
                return
            
            wc_id_ar = response_ar['id']
            logging.info(f"  -> ✅ Arabic translation created with ID: {wc_id_ar}")
        
        self._record_publishing_status(product.id, str(wc_id_en), "SUCCESS")

    def update_product(self, product, existing_wc_product):
        """تحديث منتج موجود في WooCommerce - مع إصلاح مشكلة البراند"""
        wc_id_en = existing_wc_product['id']
        logging.info(f"  -> Updating existing WC product ID: {wc_id_en}")
        
        brand_en_info = self._handle_brand(product, 'en')
        
        update_data = {
            "regular_price": str(product.price) if product.price is not None else "0",
            "stock_quantity": product.stock_quantity if product.stock_quantity is not None else 0,
            "stock_status": "instock" if product.stock_status == "متوفر" else "outofstock",
        }
        
        ################################################
        # BRAND FIX - SECTION 3: English Product Update
        ################################################
        if brand_en_info:
            brand_type = brand_en_info.get("type")
            brand_data = brand_en_info.get("data")
            
            logging.info(f"  -> Updating brand with method: {brand_type}")
            
            if brand_type == "taxonomy":
                taxonomy_name = list(brand_data.keys())[0]
                brand_ids = [item["id"] for item in brand_data[taxonomy_name]]
                update_data[taxonomy_name] = brand_ids
                logging.info(f"  -> Brand updated as taxonomy: {taxonomy_name} = {brand_ids}")
                
            elif brand_type == "attribute":
                if "attributes" not in update_data:
                    update_data["attributes"] = []
                update_data["attributes"].append(brand_data)
                logging.info(f"  -> Brand updated as attribute")
                
            elif brand_type == "meta":
                if "meta_data" not in update_data:
                    update_data["meta_data"] = []
                update_data["meta_data"].append(brand_data)
                logging.info(f"  -> Brand updated as meta")
        ################################################
        # END BRAND FIX - SECTION 3
        ################################################
        
        response = self.wcapi.put(f"products/{wc_id_en}", update_data).json()
        
        if 'id' in response:
            logging.info(f"  -> ✅ English product {wc_id_en} updated successfully")
        else:
            logging.error(f"  -> ❌ Failed to update product: {response.get('message', 'Unknown error')}")
        
        # تحديث الترجمة العربية
        translations = self._get_translation_info(wc_id_en)
        if 'ar' in translations:
            wc_id_ar = translations['ar']['id']
            
            update_data_ar = {
                "regular_price": str(product.price) if product.price is not None else "0",
                "stock_quantity": product.stock_quantity if product.stock_quantity is not None else 0,
                "stock_status": "instock" if product.stock_status == "متوفر" else "outofstock",
            }
            
            ################################################
            # BRAND FIX - SECTION 4: Arabic Product Update
            ################################################
            if brand_en_info:
                brand_type = brand_en_info.get("type")
                brand_data = brand_en_info.get("data")
                
                if brand_type == "taxonomy":
                    taxonomy_name = list(brand_data.keys())[0]
                    brand_ids = [item["id"] for item in brand_data[taxonomy_name]]
                    update_data_ar[taxonomy_name] = brand_ids
                    
                elif brand_type == "attribute":
                    if "attributes" not in update_data_ar:
                        update_data_ar["attributes"] = []
                    update_data_ar["attributes"].append(brand_data)
                    
                elif brand_type == "meta":
                    if "meta_data" not in update_data_ar:
                        update_data_ar["meta_data"] = []
                    update_data_ar["meta_data"].append(brand_data)
            ################################################
            # END BRAND FIX - SECTION 4
            ################################################
            
            response_ar = self.wcapi.put(f"products/{wc_id_ar}", update_data_ar).json()
            
            if 'id' in response_ar:
                logging.info(f"  -> ✅ Arabic product {wc_id_ar} updated successfully")
            else:
                logging.error(f"  -> ❌ Failed to update Arabic product: {response_ar.get('message', 'Unknown error')}")
        
        self._record_publishing_status(product.id, str(wc_id_en), "SUCCESS")

    def _record_publishing_status(self, product_id, published_id, status):
        """تسجيل حالة النشر في قاعدة البيانات"""
        try:
            existing_status = self.session.query(PublishingStatus).filter_by(
                product_id=product_id,
                platform_name=self.PLATFORM_NAME
            ).first()
            
            if existing_status:
                existing_status.last_sync_at = datetime.utcnow()
                existing_status.last_sync_status = status
                if published_id:
                    existing_status.published_id = published_id
            else:
                new_status = PublishingStatus(
                    product_id=product_id,
                    platform_name=self.PLATFORM_NAME,
                    published_id=published_id or "UNKNOWN",
                    last_sync_status=status
                )
                self.session.add(new_status)
            
            self.session.commit()
        except Exception as e:
            logging.error(f"Failed to record publishing status: {e}")
            self.session.rollback()
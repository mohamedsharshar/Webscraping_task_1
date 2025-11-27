# scraper/scraper_project/ai_pipeline.py

import os
import logging
import json
import re
import requests
import traceback
from dotenv import load_dotenv # <<<--- إضافة هنا
from itemadapter import ItemAdapter
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine
from dashboard.db.models import Product

load_dotenv() # <<<--- إضافة هنا

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"

DB_USER = os.getenv("DB_USER", "scraper_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "scraper_password")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "scraper_db")
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

def load_categories_structure():
    try:
        file_path = os.path.join(os.path.dirname(__file__), '..', '..', 'categories_structure.txt')
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            return f.read()
    except FileNotFoundError:
        logging.error("Category structure file 'categories_structure.txt' not found!")
        return ""

def load_brands_list():
    try:
        file_path = os.path.join(os.path.dirname(__file__), '..', '..', 'brands_list.txt')
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            return [line.strip() for line in f.readlines() if line.strip()]
    except FileNotFoundError:
        logging.warning("Brands list file 'brands_list.txt' not found!")
        return []

CATEGORIES_STRUCTURE = load_categories_structure()
BRANDS_LIST = load_brands_list()

class AIPipeline:
    def __init__(self):
        if not DEEPSEEK_API_KEY:
            raise ValueError("DEEPSEEK_API_KEY not found in environment variables.")
        if not CATEGORIES_STRUCTURE:
            raise ValueError("Category structure is empty. AI pipeline cannot proceed.")

        self.api_headers = {"Content-Type": "application/json", "Authorization": f"Bearer {DEEPSEEK_API_KEY}"}
        self.engine = create_engine(DATABASE_URL, echo=False)
        self.Session = sessionmaker(bind=self.engine)
        logging.info("AIPipeline: تم الاتصال بقاعدة البيانات")

    def open_spider(self, spider):
        self.session = self.Session()
        logging.info("AIPipeline: Session بدأت")

    def close_spider(self, spider):
        if hasattr(self, 'session') and self.session:
            self.session.close()
            logging.info("AIPipeline: Session أغلقت")

    def process_item(self, item, spider):
        adapter = ItemAdapter(item)
        product_id = adapter.get('product_id')

        if adapter.get('database_save_failed'):
            logging.warning(f"AIPipeline: تخطي المنتج {product_id} بسبب فشل في الحفظ")
            return item

        if not product_id:
            logging.error(f"AIPipeline: ✗ product_id غير موجود للمنتج: {adapter.get('name_ar', 'Unknown')}")
            return item

        try:
            product_in_db = self.session.query(Product).filter_by(id=product_id).first()
            if not product_in_db:
                logging.error(f"AIPipeline: ✗ المنتج {product_id} غير موجود في قاعدة البيانات!")
                return item
            
            brand_corrected = self.correct_brand_spelling(product_in_db.brand_en)
            if brand_corrected and brand_corrected != product_in_db.brand_en:
                logging.info(f"AIPipeline: 🔧 تصحيح البراند من '{product_in_db.brand_en}' إلى '{brand_corrected}'")
                product_in_db.brand_en = brand_corrected
                self.session.commit()
            
            if product_in_db.main_category_ar or product_in_db.main_category_en:
                logging.info(f"AIPipeline: المنتج {product_id} مصنف مسبقاً. تخطي التصنيف.")
                return item

            logging.info(f"AIPipeline: معالجة المنتج {product_id} للتصنيف...")
            text_to_classify = (
                f"Arabic Name: {adapter.get('name_ar', '')}\n"
                f"English Name: {adapter.get('name_en', '')}\n"
                f"Arabic Description: {self.clean_text(adapter.get('short_description_ar', ''))}\n"
                f"English Description: {self.clean_text(adapter.get('short_description_en', ''))}"
            )
            prompt = self.create_prompt(text_to_classify)
            payload = {
                "model": "deepseek-chat",
                "messages": [
                    {"role": "system", "content": "You are an expert product categorizer for a building materials store. Your response must be in JSON format only."},
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": 200, "temperature": 0.1, "response_format": {"type": "json_object"}
            }
            response = requests.post(DEEPSEEK_API_URL, headers=self.api_headers, json=payload, timeout=60)
            response.raise_for_status()
            
            result_content = response.json()['choices'][0]['message']['content']
            categories = json.loads(result_content)

            product_in_db.main_category_ar = categories.get("main_category_ar")
            product_in_db.main_category_en = categories.get("main_category_en")
            product_in_db.sub_category_ar = categories.get("sub_category_ar")
            product_in_db.sub_category_en = categories.get("sub_category_en")
            product_in_db.sub_sub_category_ar = categories.get("sub_sub_category_ar")
            product_in_db.sub_sub_category_en = categories.get("sub_sub_category_en")
            self.session.commit()
            logging.info(f"AIPipeline: ✓ تم تصنيف المنتج {product_id} بنجاح")
            
        except requests.exceptions.RequestException as e:
            logging.error(f"AIPipeline: ✗ خطأ شبكة أثناء طلب الـ AI للمنتج {product_id}: {e}")
            self.session.rollback()
        except json.JSONDecodeError as e:
            logging.error(f"AIPipeline: ✗ خطأ في تحليل JSON للمنتج {product_id}")
            self.session.rollback()
        except Exception as e:
            logging.error(f"AIPipeline: ✗ خطأ غير متوقع للمنتج {product_id}: {e}", exc_info=True)
            self.session.rollback()

        return item

    def correct_brand_spelling(self, brand_en):
        if not brand_en or not brand_en.strip() or not BRANDS_LIST:
            return brand_en
        
        brand_en_clean = brand_en.strip().lower()
        for correct_brand in BRANDS_LIST:
            if brand_en_clean == correct_brand.lower():
                return correct_brand
        
        best_match, best_score = None, 0.80 # Set a minimum threshold
        for correct_brand in BRANDS_LIST:
            score = self.similarity_score(brand_en_clean, correct_brand.lower())
            if score > best_score:
                best_score = score
                best_match = correct_brand
        
        return best_match if best_match else brand_en

    def similarity_score(self, str1, str2):
        if str1 == str2: return 1.0
        if not str1 or not str2: return 0.0
        
        str1_set, str2_set = set(str1), set(str2)
        intersection = len(str1_set & str2_set)
        union = len(str1_set | str2_set)
        if union == 0: return 0.0
        
        jaccard = intersection / union
        len_ratio = min(len(str1), len(str2)) / max(len(str1), len(str2))
        return (jaccard + len_ratio) / 2

    def clean_text(self, text):
        if not text: return ""
        text = re.sub(r'<.*?>', ' ', text)
        return re.sub(r'\s+', ' ', text).strip()

    def create_prompt(self, product_info: str) -> str:
        return f"""
Based on the provided category structure and the product information, classify the product into the most appropriate three-level category.

**Category Structure:**
{CATEGORIES_STRUCTURE}
---
**Product Information:**
{product_info}
---
**Instructions:**
Return a JSON object with the exact Arabic and English names for the main, sub, and sub-sub-category. If a level does not exist, the value should be null. Choose ONLY from the provided structure.

**Required JSON Format:**
{{
  "main_category_ar": "...", "main_category_en": "...",
  "sub_category_ar": "...", "sub_category_en": "...",
  "sub_sub_category_ar": "...", "sub_sub_category_en": "..."
}}
"""
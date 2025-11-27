# scraper/scraper_project/pipelines.py

import os
import logging
import traceback
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from dotenv import load_dotenv

# Load .env from project root (2 levels up from this file)
env_path = os.path.join(os.path.dirname(__file__), '..', '..', '.env')
load_dotenv(dotenv_path=env_path)

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError, DataError
from dashboard.db.models import Base, Product, Site, Image, Attachment

DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "5566")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "scraper_db")
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"


class PostgresPipeline:
    def __init__(self):
        self.engine = create_engine(DATABASE_URL, echo=False)
        self.Session = sessionmaker(bind=self.engine)
        logging.info("PostgresPipeline: تم الاتصال بقاعدة البيانات بنجاح")
        self.site_id = None

    def open_spider(self, spider):
        Base.metadata.create_all(self.engine)
        self.session = self.Session()
        logging.info("PostgresPipeline: Session بدأت والجداول تم إعادة إنشاؤها")
        
        site = self.session.query(Site).filter_by(name=spider.name).first()
        if not site:
            site_url = spider.start_urls[0] if hasattr(spider, 'start_urls') and spider.start_urls else 'http://example.com'
            site = Site(name=spider.name, url=site_url)
            self.session.add(site)
            self.session.commit()
            logging.info(f"PostgresPipeline: تم إنشاء موقع جديد: {spider.name}")
        
        self.site_id = site.id
        logging.info(f"PostgresPipeline: Site ID: {self.site_id}")
        
    def close_spider(self, spider):
        if hasattr(self, 'session') and self.session:
            self.session.close()
            logging.info("PostgresPipeline: Session أغلقت")

    def process_item(self, item, spider):
        logging.info(f"تم استقبال المنتج في pipeline: SKU={item.get('sku', 'بدون SKU')}, Name={item.get('name_ar', 'بدون اسم')}")
        
        try:
            product = self.session.query(Product).filter_by(product_url=item['product_url']).first()
            
            safe_fields = {
                'name_ar': item.get('name_ar'),
                'name_en': item.get('name_en'),
                'short_description_ar': item.get('short_description_ar'),
                'short_description_en': item.get('short_description_en'),
                'long_description_ar': item.get('long_description_ar'),
                'long_description_en': item.get('long_description_en'),
                'sku': item.get('sku'),
                'composite_sku': item.get('composite_sku'),
                'brand_ar': item.get('brand_ar'),
                'brand_en': item.get('brand_en'),
                'weight': item.get('weight'),
                'price': item.get('price'),
                'stock_quantity': item.get('stock_quantity'),
                'stock_status': item.get('stock_status'),
                'thumbnail_url': item.get('thumbnail_url'),
            }
            
            if product:
                logging.info(f"PostgresPipeline: تحديث منتج موجود ID={product.id}")
                for key, value in safe_fields.items():
                    if value is not None:
                        setattr(product, key, value)
            else:
                logging.info(f"PostgresPipeline: إضافة منتج جديد: {item.get('name_ar')}")
                product_data = {
                    'product_url': item['product_url'],
                    'site_id': self.site_id
                }
                product_data.update({k: v for k, v in safe_fields.items() if v is not None})
                product = Product(**product_data)
                self.session.add(product)
            
            self.session.flush()
            item['product_id'] = product.id 

            if 'image_urls' in item and item['image_urls']:
                self.session.query(Image).filter(Image.product_id == product.id).delete()
                for image_url in set(item['image_urls']):
                    if image_url and image_url.strip():
                        self.session.add(Image(product_id=product.id, image_url=image_url.strip()))

            if 'attachment_urls' in item and item['attachment_urls']:
                self.session.query(Attachment).filter(Attachment.product_id == product.id).delete()
                for pdf_url in set(item['attachment_urls']):
                    if pdf_url and pdf_url.strip():
                        self.session.add(Attachment(product_id=product.id, attachment_url=pdf_url.strip()))

            self.session.commit()
            logging.info(f"تم حفظ المنتج {product.id} بنجاح")
            logging.info(f"PostgresPipeline: تم حفظ المنتج {product.id} بنجاح")
            
        except (IntegrityError, DataError) as e:
            self.session.rollback()
            logging.error(f"PostgresPipeline: خطأ في قاعدة البيانات: {str(e.orig)}")
            logging.error(f"خطأ قاعدة البيانات: {str(e.orig)}")
            
        except Exception as e:
            self.session.rollback()
            logging.error(f"PostgresPipeline: خطأ غير متوقع: {str(e)}")
            logging.error(f"PostgresPipeline: {traceback.format_exc()}")
            logging.error(f"خطأ: {str(e)}")
            
        return item

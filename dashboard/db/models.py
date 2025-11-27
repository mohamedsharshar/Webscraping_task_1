from sqlalchemy import create_engine, Column, Integer, String, Float, Text, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

# هذا هو الأساس الذي سترث منه كل نماذجنا
Base = declarative_base()

class Site(Base):
    __tablename__ = 'sites'
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    url = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    last_task_id = Column(String, nullable=True) # لتخزين معرف آخر مهمة تم تشغيلها

    # علاقة: الموقع الواحد لديه العديد من المنتجات
    products = relationship("Product", back_populates="site")

class Product(Base):
    __tablename__ = 'products'
    id = Column(Integer, primary_key=True, index=True)
    site_id = Column(Integer, ForeignKey('sites.id'), nullable=False)
    
    name_ar = Column(String, nullable=False, index=True)
    name_en = Column(String, nullable=True, index=True)
    
    short_description_ar = Column(Text, nullable=True)
    short_description_en = Column(Text, nullable=True)
    long_description_ar = Column(Text, nullable=True)
    long_description_en = Column(Text, nullable=True)
    
    sku = Column(String, nullable=True, index=True)
    composite_sku = Column(String, nullable=True, index=True, unique=True) # <-- هام: يجب أن يكون فريداً
    
    main_category_ar = Column(String, nullable=True, index=True)
    main_category_en = Column(String, nullable=True, index=True)
    sub_category_ar = Column(String, nullable=True, index=True)
    sub_category_en = Column(String, nullable=True, index=True)
    sub_sub_category_ar = Column(String, nullable=True, index=True)
    sub_sub_category_en = Column(String, nullable=True, index=True)
    
    brand_ar = Column(String, nullable=True, index=True)
    brand_en = Column(String, nullable=True, index=True)
    
    weight = Column(String, nullable=True)
    price = Column(Float, nullable=True)
    stock_quantity = Column(Integer, nullable=True)
    stock_status = Column(String, nullable=True)
    
    thumbnail_url = Column(String, nullable=True)
    video_url = Column(String, nullable=True)

    product_url = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # علاقات
    site = relationship("Site", back_populates="products")
    images = relationship("Image", back_populates="product", cascade="all, delete-orphan")
    attachments = relationship("Attachment", back_populates="product", cascade="all, delete-orphan")
    
    # <<<--- تعديل هنا: إضافة علاقة بحالات النشر ---<<<
    publishing_statuses = relationship("PublishingStatus", back_populates="product", cascade="all, delete-orphan")


class Image(Base):
    __tablename__ = 'images'
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey('products.id'), nullable=False)
    image_url = Column(String, nullable=False)
    
    product = relationship("Product", back_populates="images")

class Attachment(Base):
    __tablename__ = 'attachments'
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey('products.id'), nullable=False)
    attachment_url = Column(String, nullable=False)
    
    product = relationship("Product", back_populates="attachments")

# <<<--- تعديل هنا: إضافة النموذج الجديد ---<<<
class PublishingStatus(Base):
    __tablename__ = 'publishing_status'
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey('products.id'), nullable=False)
    
    platform_name = Column(String, nullable=False, index=True) # e.g., "woocommerce"
    published_id = Column(String, nullable=False, index=True)  # Product ID on the external platform
    last_sync_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_sync_status = Column(String, nullable=True) # "SUCCESS", "FAILURE"
    
    product = relationship("Product", back_populates="publishing_statuses")
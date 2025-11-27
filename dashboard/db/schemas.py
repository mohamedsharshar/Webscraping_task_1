from pydantic import BaseModel
from datetime import datetime

class ProductBase(BaseModel):
    # --- تحديث الحقول لتتوافق مع الموديل الجديد ---
    name_ar: str
    name_en: str | None = None
    short_description_ar: str | None = None
    short_description_en: str | None = None
    long_description_ar: str | None = None
    long_description_en: str | None = None
    sku: str | None = None
    composite_sku: str | None = None
    
    # --- <<< التعديل هنا: إضافة الحقول الجديدة مزدوجة اللغة >>> ---
    main_category_ar: str | None = None
    main_category_en: str | None = None
    sub_category_ar: str | None = None
    sub_category_en: str | None = None
    sub_sub_category_ar: str | None = None
    sub_sub_category_en: str | None = None
    brand_ar: str | None = None
    brand_en: str | None = None
    
    weight: str | None = None
    price: float | None = None
    stock_quantity: int | None = None
    stock_status: str | None = None
    thumbnail_url: str | None = None
    video_url: str | None = None
    product_url: str

class Product(ProductBase):
    id: int
    site_id: int
    created_at: datetime

    class Config:
        from_attributes = True # orm_mode = True for pydantic v1
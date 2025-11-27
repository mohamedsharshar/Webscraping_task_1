"""
سكريبت تصحيح البراندات بشكل جماعي
يصحح brand_en لكل المنتجات الموجودة في قاعدة البيانات
"""

import os
import sys
from datetime import datetime

# إضافة المسار للـ project root
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, project_root)

from dotenv import load_dotenv
load_dotenv()

from dashboard.db.models import Product
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# إعدادات قاعدة البيانات
DB_USER = os.getenv("DB_USER", "scraper_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "scraper_password")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "scraper_db")
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"


def load_brands_list():
    """تحميل قائمة البراندات من الملف"""
    try:
        file_path = os.path.join(project_root, 'brands_list.txt')
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            brands = [line.strip() for line in f.readlines() if line.strip()]
            return brands
    except FileNotFoundError:
        print("✗ خطأ: ملف brands_list.txt غير موجود في جذر المشروع!")
        return []


def similarity_score(str1, str2):
    """حساب نسبة التشابه بين نصين"""
    if str1 == str2:
        return 1.0
    
    if not str1 or not str2:
        return 0.0
    
    str1_set = set(str1)
    str2_set = set(str2)
    
    intersection = len(str1_set & str2_set)
    union = len(str1_set | str2_set)
    
    if union == 0:
        return 0.0
    
    jaccard = intersection / union
    len_ratio = min(len(str1), len(str2)) / max(len(str1), len(str2))
    
    return (jaccard + len_ratio) / 2


def correct_brand_spelling(brand_en, brands_list):
    """تصحيح أخطاء الإملاء في اسم البراند"""
    if not brand_en or not brand_en.strip():
        return None
    
    if not brands_list:
        return brand_en
    
    brand_en_clean = brand_en.strip().lower()
    
    # البحث عن تطابق دقيق
    for correct_brand in brands_list:
        if brand_en_clean == correct_brand.lower():
            return correct_brand
    
    # البحث عن تطابق تقريبي
    best_match = None
    best_score = 0
    
    for correct_brand in brands_list:
        score = similarity_score(brand_en_clean, correct_brand.lower())
        
        if score > 0.80 and score > best_score:
            best_score = score
            best_match = correct_brand
    
    if best_match:
        return best_match
    
    return brand_en


def bulk_correct_brands(dry_run=True):
    """
    تصحيح البراندات لكل المنتجات
    
    Args:
        dry_run (bool): لو True، يعرض التغييرات بدون ما يحفظها
    """
    
    print("\n" + "="*70)
    print("🔧 سكريبت تصحيح البراندات بشكل جماعي")
    print("="*70)
    print(f"⏰ الوقت: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"🗄️ قاعدة البيانات: {DB_NAME}@{DB_HOST}")
    
    if dry_run:
        print("⚠️  وضع التجربة (Dry Run): لن يتم حفظ أي تغييرات")
    else:
        print("✅ وضع التنفيذ: سيتم حفظ التغييرات في قاعدة البيانات")
    
    print("="*70 + "\n")
    
    # تحميل قائمة البراندات
    print("📋 تحميل قائمة البراندات...")
    brands_list = load_brands_list()
    
    if not brands_list:
        print("✗ فشل التحميل! تأكد من وجود ملف brands_list.txt")
        return
    
    print(f"✓ تم تحميل {len(brands_list)} براند")
    print(f"  البراندات: {', '.join(brands_list[:5])}{'...' if len(brands_list) > 5 else ''}\n")
    
    # الاتصال بقاعدة البيانات
    print("🔌 الاتصال بقاعدة البيانات...")
    try:
        engine = create_engine(DATABASE_URL, echo=False)
        Session = sessionmaker(bind=engine)
        session = Session()
        print("✓ تم الاتصال بنجاح\n")
    except Exception as e:
        print(f"✗ فشل الاتصال: {str(e)}")
        return
    
    # جلب كل المنتجات
    print("📦 جلب المنتجات من قاعدة البيانات...")
    try:
        products = session.query(Product).all()
        total_products = len(products)
        print(f"✓ تم جلب {total_products} منتج\n")
    except Exception as e:
        print(f"✗ خطأ في جلب المنتجات: {str(e)}")
        session.close()
        return
    
    if total_products == 0:
        print("⚠️  لا توجد منتجات في قاعدة البيانات!")
        session.close()
        return
    
    # معالجة المنتجات
    print("="*70)
    print("🔄 بدء معالجة المنتجات...")
    print("="*70 + "\n")
    
    # إحصائيات
    stats = {
        'total': total_products,
        'empty': 0,           # براند فاضي
        'corrected': 0,       # تم التصحيح
        'already_correct': 0, # صحيح أصلاً
        'not_in_list': 0,     # مش في القائمة
        'errors': 0           # أخطاء
    }
    
    corrections = []  # قائمة التصحيحات للعرض
    
    for i, product in enumerate(products, 1):
        try:
            original_brand = product.brand_en
            
            # حالة البراند الفاضي
            if not original_brand or not original_brand.strip():
                stats['empty'] += 1
                continue
            
            # محاولة التصحيح
            corrected_brand = correct_brand_spelling(original_brand, brands_list)
            
            # البراند مش موجود في القائمة
            if corrected_brand == original_brand and corrected_brand.lower() not in [b.lower() for b in brands_list]:
                stats['not_in_list'] += 1
                continue
            
            # البراند صحيح أصلاً
            if corrected_brand == original_brand:
                stats['already_correct'] += 1
                continue
            
            # البراند تم تصحيحه
            stats['corrected'] += 1
            corrections.append({
                'id': product.id,
                'name': product.name_ar or product.name_en or f"Product {product.id}",
                'original': original_brand,
                'corrected': corrected_brand
            })
            
            # حفظ التصحيح في قاعدة البيانات
            if not dry_run:
                product.brand_en = corrected_brand
            
            # طباعة التقدم كل 100 منتج
            if i % 100 == 0:
                print(f"⏳ تم معالجة {i}/{total_products} منتج...")
        
        except Exception as e:
            stats['errors'] += 1
            print(f"✗ خطأ في معالجة المنتج {product.id}: {str(e)}")
    
    # حفظ التغييرات
    if not dry_run and stats['corrected'] > 0:
        print("\n💾 حفظ التغييرات في قاعدة البيانات...")
        try:
            session.commit()
            print("✓ تم الحفظ بنجاح!")
        except Exception as e:
            session.rollback()
            print(f"✗ فشل الحفظ: {str(e)}")
            session.close()
            return
    
    session.close()
    
    # عرض النتائج
    print("\n" + "="*70)
    print("📊 تقرير التصحيحات")
    print("="*70 + "\n")
    
    print(f"📦 إجمالي المنتجات: {stats['total']}")
    print(f"✅ براندات صحيحة: {stats['already_correct']}")
    print(f"🔧 تم التصحيح: {stats['corrected']}")
    print(f"⚪ براندات فاضية: {stats['empty']}")
    print(f"⚠️  براندات غير موجودة في القائمة: {stats['not_in_list']}")
    print(f"❌ أخطاء: {stats['errors']}")
    
    # عرض التصحيحات
    if corrections:
        print("\n" + "="*70)
        print(f"📝 قائمة التصحيحات ({len(corrections)} تصحيح)")
        print("="*70 + "\n")
        
        # عرض أول 20 تصحيح
        display_limit = 20
        for i, correction in enumerate(corrections[:display_limit], 1):
            print(f"{i:3d}. [{correction['id']}] {correction['name'][:40]}")
            print(f"     قبل: '{correction['original']}' → بعد: '{correction['corrected']}'")
        
        if len(corrections) > display_limit:
            print(f"\n     ... و {len(corrections) - display_limit} تصحيح آخر")
    
    # ملخص نهائي
    print("\n" + "="*70)
    if dry_run:
        print("⚠️  هذه كانت تجربة (Dry Run)")
        print("   لتنفيذ التصحيحات فعلياً، شغل السكريبت مع dry_run=False")
    else:
        print("✅ تم تنفيذ التصحيحات وحفظها في قاعدة البيانات")
    print("="*70 + "\n")


def show_brand_statistics():
    """عرض إحصائيات البراندات الموجودة"""
    
    print("\n" + "="*70)
    print("📊 إحصائيات البراندات في قاعدة البيانات")
    print("="*70 + "\n")
    
    try:
        engine = create_engine(DATABASE_URL, echo=False)
        Session = sessionmaker(bind=engine)
        session = Session()
        
        # جلب كل البراندات الفريدة
        products = session.query(Product).all()
        
        brands_count = {}
        empty_count = 0
        
        for product in products:
            if not product.brand_en or not product.brand_en.strip():
                empty_count += 1
            else:
                brand = product.brand_en.strip()
                brands_count[brand] = brands_count.get(brand, 0) + 1
        
        # ترتيب البراندات حسب العدد
        sorted_brands = sorted(brands_count.items(), key=lambda x: x[1], reverse=True)
        
        print(f"📦 إجمالي المنتجات: {len(products)}")
        print(f"🏷️  عدد البراندات الفريدة: {len(sorted_brands)}")
        print(f"⚪ منتجات بدون براند: {empty_count}")
        print("\n" + "-"*70)
        print("أكثر البراندات شيوعاً:")
        print("-"*70 + "\n")
        
        for i, (brand, count) in enumerate(sorted_brands[:20], 1):
            print(f"{i:2d}. {brand:30s} ({count:4d} منتج)")
        
        if len(sorted_brands) > 20:
            print(f"\n    ... و {len(sorted_brands) - 20} براند آخر")
        
        print("\n" + "="*70 + "\n")
        
        session.close()
        
    except Exception as e:
        print(f"✗ خطأ: {str(e)}")


if __name__ == "__main__":
    print("\n" + "="*70)
    print("🚀 سكريبت تصحيح البراندات")
    print("="*70 + "\n")
    
    print("اختر العملية:")
    print("1. عرض إحصائيات البراندات الحالية")
    print("2. تجربة التصحيح (Dry Run - بدون حفظ)")
    print("3. تنفيذ التصحيح (سيتم الحفظ في قاعدة البيانات)")
    print("4. خروج")
    
    choice = input("\nاختيارك (1-4): ").strip()
    
    if choice == "1":
        show_brand_statistics()
    
    elif choice == "2":
        print("\n⚠️  وضع التجربة: سيتم عرض التصحيحات بدون حفظها")
        confirm = input("هل تريد المتابعة؟ (y/n): ").strip().lower()
        if confirm == 'y':
            bulk_correct_brands(dry_run=True)
    
    elif choice == "3":
        print("\n⚠️  تحذير: سيتم تعديل قاعدة البيانات!")
        print("⚠️  يُنصح بعمل نسخة احتياطية (backup) أولاً")
        confirm = input("\nهل أنت متأكد؟ (yes/no): ").strip().lower()
        
        if confirm == 'yes':
            bulk_correct_brands(dry_run=False)
        else:
            print("تم الإلغاء")
    
    elif choice == "4":
        print("وداعاً! 👋")
    
    else:
        print("اختيار غير صحيح!")
    
    print("\n✅ انتهى البرنامج")

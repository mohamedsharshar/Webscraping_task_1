# Script to reset database tables
import os
import sys
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# Load environment variables
load_dotenv()

DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "5566")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "scraper_db")
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

def reset_database():
    """حذف جميع البيانات من الجداول"""
    try:
        engine = create_engine(DATABASE_URL, echo=False)
        
        with engine.connect() as conn:
            # حذف البيانات بالترتيب الصحيح (الجداول التابعة أولاً)
            print("🗑️  جاري حذف البيانات القديمة...")
            
            conn.execute(text("DELETE FROM attachments"))
            conn.commit()
            print("✅ تم حذف جدول المرفقات")
            
            conn.execute(text("DELETE FROM images"))
            conn.commit()
            print("✅ تم حذف جدول الصور")
            
            conn.execute(text("DELETE FROM products"))
            conn.commit()
            print("✅ تم حذف جدول المنتجات")
            
            # لا نحذف جدول Sites لأنه يحتوي على معلومات المواقع
            # conn.execute(text("DELETE FROM sites"))
            
        print("\n🎉 تم حذف جميع البيانات القديمة بنجاح!")
        print("📝 يمكنك الآن تشغيل السبايدر لسحب البيانات المحدثة")
        
    except Exception as e:
        print(f"❌ خطأ في حذف البيانات: {e}")
        sys.exit(1)

if __name__ == "__main__":
    confirm = input("⚠️  هل أنت متأكد من حذف جميع البيانات؟ (yes/no): ")
    if confirm.lower() in ['yes', 'y', 'نعم']:
        reset_database()
    else:
        print("تم الإلغاء")

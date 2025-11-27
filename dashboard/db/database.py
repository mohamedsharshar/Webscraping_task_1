# dashboard/db/database.py

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Read full DATABASE_URL if provided (allows using SQLite for local dev)
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    # --- التعديل هنا: قراءة الإعدادات من متغيرات البيئة (.env) ---
    DB_USER = os.getenv("DB_USER", "postgres")
    DB_PASS = os.getenv("DB_PASSWORD", "5566")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "5432")
    DB_NAME = os.getenv("DB_NAME", "scraper_db")
    DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Support sqlite local file URLs by adding connect_args when needed
if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# دالة مساعدة للحصول على جلسة قاعدة بيانات لكل طلب API
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
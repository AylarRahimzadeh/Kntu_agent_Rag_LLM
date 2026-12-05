# مستندات فنی ویژگی‌های جدید و ارتقای UI/UX سامانه RAG دانشگاه خواجه نصیر

**تاریخ:** آبان ۱۴۰۵ (اکتبر ۲۰۲۶)  
**نسخه:** v1.2.0  
**موضوع:** مستندسازی سیستم اطلاعیه‌های مهم، انیمیشن‌های پیشرفته فرانت‌اند و ارتقای تجربی کاربری  

---

## ۱. سیستم مدیریت اطلاعیه‌های مهم (Important Announcements System)

به‌منظور اطلاع‌رسانی سریع اخبار، تغییرات آیین‌نامه‌ای و تقویم آموزشی دانشگاه به دانشجویان، سیستم پویا و قابل مدیریت «اطلاعیه‌های مهم» به سامانه اضافه شد.

### ۱.۱. لایه پایگاه داده (`backend/models.py`)
جدول جدید `announcements` در پایگاه داده SQLite با ساختار زیر تعریف گردید:

```python
class Announcement(Base):
    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)        # تیتر خبر
    content: Mapped[str] = mapped_column(Text, nullable=False)              # متن خبر
    badge_text: Mapped[Optional[str]] = mapped_column(String(64), nullable=True) # برچسب (مثلاً "فوری")
    priority: Mapped[str] = mapped_column(String(16), default="medium")     # "high" | "medium" | "low"
    display_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
```

- **مایگریشن خودکار:** این جدول در تابع `ensure_schema()` در `database.py` ثبت شد تا بدون آسیب به داده‌های موجود به‌صورت افزایشی ساخته شود.

---

### ۱.۲. سرویس بک‌اند و REST API ها

۱. **سرویس `backend/services/announcement_service.py`:**
   - `list_active(db)`: بازگرداندن اطلاعیه‌های فعال جهت نمایش عمومی در هوم‌پيج.
   - `list_all(db)`: بازگرداندن کلیه اطلاعیه‌ها جهت پنل مدیریت آموزش.
   - `create()`, `update()`, `delete()`: عملیات CRUD کامل.

۲. **اندپوینت‌های API (`backend/main.py` و `backend/routers/admin.py`):**
   - `GET /api/announcements/active` (عمومی): استعلام زنده اخبار فعال برای بنر صفحه اصلی.
   - `GET /api/admin/announcements` (نیازمند دسترسی admin): دریافت لیست اخبار.
   - `POST /api/admin/announcements` (نیازمند دسترسی admin): ثبت خبر جدید.
   - `PATCH /api/admin/announcements/{id}` (نیازمند دسترسی admin): ویرایش یا تغییر سریع وضعیت نمایش (`is_active`).
   - `DELETE /api/admin/announcements/{id}` (نیازمند دسترسی admin): حذف خبر.

---

### ۱.۳. بخش‌های فرانت‌اند و پنل مدیریت

۱. **بنر اسلایدی در هوم‌پيج (`src/components/home/AnnouncementsBanner.jsx`):**
   - قرارگیری در صفحه اصلی بین بخش Hero و قابلیت‌های سامانه.
   - **طراحی برجسته:** کادر بزرگ با حاشیه ۲ پیکسلی، آیکون متحرک بلندگو، سایه عمیق و فونت برجسته (`text-xl font-extrabold`).
   - **اسلایدر خودکار (Auto Carousel):** تعویض خودکار اخبار هر ۴.۵ ثانیه یک‌بار با انیمیشن افقی نرم (`AnimatePresence`).
   - **نشانگرهای دکمه‌ای (Dot Indicators):** امکان سوئیچ دستی بین اخبار فعال.

۲. **صفحه مدیریت ادمین (`/admin/announcements`):**
   - جدول مدیریت اخبار با امکان ثبت، ویرایش، حذف و کلید فعال/غیرفعال‌سازی سریع (Toggle).
   - مودال اختصاصی ثبت و ویرایش خبر (`AnnouncementFormModal.jsx`).
   - دیالوگ تایید حذف ایمن (`ConfirmDialog.jsx`).

---

## ۲. ارتقای تجربی کاربری و انیمیشن‌ها (UI/UX & Motion)

### ۲.۱. انیمیشن تایپ زنده تکرارشونده (`TypewriterText.jsx`)
- پیاده‌سازی کامپوننت بومی تایپ زنده متون در تیتر هوم‌پيج.
- **ویژگی لوپ بی‌نهایت:** تایپ حرف‌به‌حرف متن $\rightarrow$ مکث ۲.۲ ثانیه‌ای $\rightarrow$ پاک شدن حرف‌به‌حرف $\rightarrow$ تکرار مجدد.

### ۲.۲. بازچینی و استانداردسازی هدر (`LandingPage.jsx`)
- **سمت راست هدر:** دکمه «ورود به سامانه» / «ورود به پنل کاربری».
- **وسط هدر:** لینک‌های ناوبری سریع و دکمه تغییر تم تاریک/روشن.
- **چپ‌ترین قسمت هدر:** لوگوی رسمی دانشگاه خواجه نصیر همراه با عنوان کامل دانشگاه.

### ۲.۳. انیمیشن‌های هاور و تعاملات کارت‌ها
- **۴ کارت بخش «نحوه کارکرد سامانه»:**
  - حرکت عمودی ۶ پیکسلی به سمت بالا و بزرگ‌نمایی نرم هنگام هاور (`whileHover={{ y: -6, scale: 1.02 }}`).
  - درخشش رنگی حاشیه متناسب با آیکون مرحله (آبی، سبز، نارنجی) و ایجاد سایه عمیق (`shadow-xl`).
  - بزرگ‌نمایی آیکون‌ها و تغییر رنگ شماره مراحل هنگام قرار گرفتن موس.
- **کارت‌های پرسش‌های متداول (`SuggestedQuestions.jsx`):**
  - انیمیشن فیزیکی کلیک (`whileTap`) و ظهور پله‌ای کارت‌ها (`staggerChildren`).
- **پروفایل دانشجو (`StudentFactsCard.jsx`):**
  - انیمیشن خروج نرم کارت‌های حافظه هنگام حذف با `AnimatePresence`.

---

## ۳. تست و اعتبارسنجی خودکار (Automated Verification)

### ۳.۱. تست‌های خودکار بک‌اند (`backend/tests/test_announcements.py`)
فایل تست اختصاصی ایجاد گردید که موارد زیر را اعتبارسنجی می‌کند:
1. `test_student_forbidden_from_admin_announcements`: بازگرداندن خطای 403 به کاربر غیر مجاز.
2. `test_admin_create_announcement`: ثبت موفق خبر توسط مدیر.
3. `test_public_gets_only_active_announcements`: دریافت تنها اخبار فعال در اندپوینت عمومی.
4. `test_admin_update_and_delete_announcement`: ویرایش و حذف کامل خبر.

**نتیجه اجرای تست‌های بک‌اند:**
```text
✓ test_student_forbidden_from_admin_announcements PASSED
✓ test_admin_create_announcement PASSED
✓ test_public_gets_only_active_announcements PASSED
✓ test_admin_update_and_delete_announcement PASSED
ALL ANNOUNCEMENTS TESTS PASSED SUCCESSFULLY!
```

### ۳.۲. تست ساخت فرانت‌اند (Production Build)
دستور `npm run build` اجرا شد و کلیه کامپوننت‌های جدید بدون هیچ خطایی کمپایل شدند:
```text
✓ 1231 modules transformed.
✓ built in 4.01s
```

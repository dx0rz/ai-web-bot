# dx0rx

تطبيق ويب احترافي مبني بـ FastAPI يحافظ على قدرات البوت الأصلي ويضيف:

- مصادقة آمنة + دعوات (Invitation Codes)
- شات AI مع Streaming Responses
- ذاكرة منفصلة لكل مستخدم على MongoDB
- جلسة دردشة خاصة واحدة لكل مستخدم
- رفع صور وملفات متعددة (بما فيها Multi-PDF Context)
- نظام Credits يومي لكل مستخدم
- لوحة Admin لإدارة المستخدمين، الدعوات، التكاليف، والإحصائيات

## 1) المتطلبات

- Python 3.10+
- MongoDB

## 2) التثبيت

```bash
pip install -r requirements.txt
```

## 3) ملف البيئة `.env`

انسخ ملف المثال ثم عدّل القيم:

```bash
cp .env.example .env
```

```env
MONGO_URI=mongodb://localhost:27017
MONGO_DB_NAME=ai_assistant

OPENAI_API_KEY=YOUR_KEY
OPENAI_BASE_URL=https://models.inference.ai.azure.com
OPENAI_MODEL=gpt-4o

JWT_SECRET=CHANGE_THIS_TO_LONG_RANDOM_SECRET
ACCESS_TOKEN_EXPIRE_HOURS=24
COOKIE_SECURE=false
APP_ENV=development

DEFAULT_DAILY_LIMIT=50
MAX_CONTEXT_CHARS=14000

# Optional
ALLOW_SELF_INVITE_CREATE=true
ADMIN_BOOTSTRAP_EMAIL=your@email.com

# Optional pricing for cost monitoring
COST_INPUT_PER_1K=0.005
COST_OUTPUT_PER_1K=0.015
```

## 4) أول تشغيل

```bash
python main.py
```

يفتح السيرفر على:

`http://127.0.0.1:8000`

للإنتاج استخدم `APP_ENV=production` مع `COOKIE_SECURE=true` وخلف Reverse Proxy يدعم HTTPS.

## 5) إنشاء أول كود دعوة

إذا وضعت `ALLOW_SELF_INVITE_CREATE=true` ولم يوجد أي مستخدم بعد:

```bash
curl -X POST http://127.0.0.1:8000/api/admin/bootstrap-invite
```

ثم استخدم الكود في صفحة التسجيل.

## 6) المسارات الرئيسية

- `/` تسجيل الدخول
- `/register` إنشاء حساب بكود دعوة
- `/chat` واجهة الشات
- `/admin` لوحة الأدمن

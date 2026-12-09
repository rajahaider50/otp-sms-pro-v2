# Railway پر OTP SMS PRO v2 deploy کرنے کی درست configuration

Railway کا error اس لیے آیا کیونکہ `gunicorn` command غلطی سے **Build Command** اور **Start Command** دونوں میں درج ہے۔ Railway میں دونوں commands ایک جیسی نہیں ہو سکتیں۔

## 1. Service settings درست کریں

Railway میں اپنی service کھولیں:

```text
Service → Settings → Deploy
```

### Builder

```text
Railpack
```

### Build Command

یہ box مکمل خالی کر دیں:

```text
خالی چھوڑیں
```

Build Command میں `gunicorn` یا کوئی دوسری command نہ لکھیں۔ Railway کا Railpack `requirements.txt` دیکھ کر dependencies install کر دے گا۔

### Start Command

صرف اس box میں یہ command رکھیں:

```bash
gunicorn app:app --workers 1 --threads 4 --timeout 60 --bind 0.0.0.0:$PORT
```

### Root Directory

خالی چھوڑیں، کیونکہ `app.py` اور `requirements.txt` repository کے root میں ہیں۔

## 2. Environment Variables

Railway میں:

```text
Variables → New Variable
```

یہ values ایک ایک کر کے شامل کریں:

### ADMIN_PASSWORD

```text
KEY: ADMIN_PASSWORD
VALUE: اپنا نیا مضبوط admin password
```

مثال:

```text
MyStrongPanelPassword_2026!
```

یہ صرف format کی مثال ہے۔ اپنا الگ password استعمال کریں۔

### DATABASE_URL

```text
KEY: DATABASE_URL
VALUE: Supabase Session Pooler کی مکمل PostgreSQL URI
```

URI Supabase میں یہاں سے لیں:

```text
Supabase → Connect → Session pooler → URI → Copy
```

اس کی شکل تقریباً ایسی ہوتی ہے:

```text
postgresql://postgres.PROJECT_REF:PASSWORD@aws-0-REGION.pooler.supabase.com:5432/postgres
```

`PASSWORD` کو manually نہ بدلیں اگر Supabase نے مکمل URI copy کرنے کا option دیا ہو۔ اگر password میں `@`، `#`، `/` یا space ہو تو URI خراب ہو سکتی ہے؛ اس صورت میں Supabase کا Copy button استعمال کریں۔

### DB_SCHEMA

```text
KEY: DB_SCHEMA
VALUE: otp_sms
```

### APP_NAME

```text
KEY: APP_NAME
VALUE: OTP SMS PRO
```

### SECRET_KEY

```text
KEY: SECRET_KEY
VALUE: Railway کا Generate Value استعمال کریں
```

اگر Generate Value button موجود ہو تو اسے دبائیں۔ اپنی بنائی ہوئی secret value کسی کو نہ دکھائیں۔ اسے deploy کے بعد تبدیل نہ کریں، ورنہ saved gateway passwords decrypt نہیں ہوں گے۔

## 3. Deploy دوبارہ چلائیں

1. Variables save کریں۔
2. Settings میں جا کر Build Command خالی ہونے کی تصدیق کریں۔
3. Start Command میں صرف Gunicorn command رہنے دیں۔
4. **Deployments** tab کھولیں۔
5. **Redeploy** یا **Deploy Latest Commit** دبائیں۔

Expected settings:

```text
Build command: خالی
Start command: gunicorn app:app --workers 1 --threads 4 --timeout 60 --bind 0.0.0.0:$PORT
Builder: Railpack
```

## 4. Public URL بنائیں

Deploy successful ہونے کے بعد:

```text
Settings → Networking → Public Networking → Generate Domain
```

پھر browser میں یہ URL کھولیں:

```text
https://YOUR-RAILWAY-DOMAIN/healthz
```

اگر response `ok` آئے تو app live ہے۔ Main URL پر admin panel کھولیں اور `ADMIN_PASSWORD` استعمال کریں۔

## 5. اگر اگلا error آئے

- `No module named ...`: `requirements.txt` repository کے root میں موجود ہونے کی تصدیق کریں۔
- `DATABASE_URL` error: Supabase کی مکمل Session Pooler URI دوبارہ copy کریں۔
- `password authentication failed`: Supabase database password reset کر کے نئی URI Railway میں update کریں۔
- `Application failed to respond`: Start Command میں `$PORT` اور `0.0.0.0` بالکل اسی طرح رہنے دیں۔
- `Build command and start command cannot be the same`: Build Command دوبارہ خالی کریں۔

`DATABASE_URL`، Supabase password، `ADMIN_PASSWORD` اور `SECRET_KEY` کو GitHub، screenshot یا chat میں ظاہر نہ کریں۔

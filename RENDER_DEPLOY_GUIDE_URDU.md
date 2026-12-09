# OTP SMS PRO v2 کو Render پر live کرنے کی مکمل گائیڈ

GitHub کی public repository تیار ہے:

**Repository:** https://github.com/rajahaider50/otp-sms-pro-v2

اس repository میں پہلے ہی `render.yaml` موجود ہے۔ اس لیے Render پر عام Web Service کے بجائے **Blueprint** کے ذریعے deploy کرنا آسان رہے گا۔

## 1. پہلے database تیار کریں

یہ app live data کے لیے PostgreSQL استعمال کرتی ہے۔ Render کی ephemeral filesystem پر SQLite data رکھنا مناسب نہیں۔ اس project کے لیے موجودہ free Supabase project `Evira Commerce Backend` میں الگ `otp_sms` schema تیار کیا گیا ہے، اس لیے دوسرے project tables متاثر نہیں ہوتے۔

1. Supabase Dashboard میں project کھولیں اور **Connect** سے PostgreSQL connection string لیں۔
2. Connection string copy کریں۔ یہ عموماً اس شکل میں ہوگی:

```text
postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require
```

3. Connection string کسی public file، GitHub commit یا chat میں paste نہ کریں۔
4. Render میں `DATABASE_URL` کے ساتھ `DB_SCHEMA=otp_sms` بھی رکھیں۔ موجودہ `render.yaml` یہ value خود set کرتا ہے۔

## 2. Render میں GitHub connect کریں

1. [Render Dashboard](https://dashboard.render.com) کھولیں اور GitHub سے sign in کریں۔
2. **New** پر کلک کریں، پھر **Blueprint** منتخب کریں۔
3. Repository list میں `rajahaider50/otp-sms-pro-v2` تلاش کریں۔
4. اس repository کے سامنے **Connect** دبائیں۔
5. Branch میں `main` منتخب کریں۔
6. Blueprint path کو `render.yaml` رہنے دیں۔ یہ file repository کے root میں موجود ہے۔
7. Render کا plan review کریں۔ اس میں `otp-sms-pro` نام کی Python web service بنے گی۔
8. **Deploy Blueprint** دبائیں۔

Render repository کے `render.yaml` کو پڑھ کر build اور start commands خود لے گا۔ اس project کے commands یہ ہیں:

```text
Build: pip install -r requirements.txt
Start: gunicorn app:app --workers 1 --threads 4 --timeout 60 --bind 0.0.0.0:$PORT
Health check: /healthz
```

## 3. Render کے secret variables مکمل کریں

Blueprint میں دو values `sync: false` ہیں۔ Deploy کے دوران Render ان کے values مانگے گا۔ اگر form نہ آئے تو service کھول کر **Environment** میں جائیں، **Edit** اور پھر **Add variable** دبائیں۔

یہ variables شامل کریں:

```text
ADMIN_PASSWORD = panel کے لیے نیا اور مضبوط password
DATABASE_URL = PostgreSQL provider کی مکمل connection string
DB_SCHEMA = otp_sms
APP_NAME = اپنی app کا نام
```

`SECRET_KEY` کو خود generate ہونے دیں۔ اسے بعد میں تبدیل نہ کریں، کیونکہ app اسی key سے saved gateway passwords decrypt کرتی ہے۔

`ADMIN_PASSWORD` کو GitHub میں commit نہ کریں۔ `.env` پہلے ہی `.gitignore` میں شامل ہے۔ Render environment variables secrets کو source code سے الگ رکھتے ہیں۔ Values محفوظ کرنے کے بعد **Save, rebuild, and deploy** منتخب کریں۔

## 4. Deployment کا نتیجہ چیک کریں

1. Render کے service page پر **Events** یا **Logs** کھولیں۔
2. Build مکمل ہونے کا انتظار کریں۔
3. Deploy successful ہونے پر Render آپ کو URL دے گا، مثال:

```text
https://otp-sms-pro.onrender.com
```

4. Browser میں یہ URL کھولیں۔
5. Health check کے لیے یہ URL کھولیں:

```text
https://YOUR-SERVICE.onrender.com/healthz
```

اگر app صحیح چل رہی ہو تو health endpoint response دے گا۔ Admin panel کے لیے main URL کھول کر Render میں دیا ہوا `ADMIN_PASSWORD` استعمال کریں۔

## 5. Phone SMS Gateway connect کریں

1. Android phone پر SMS Gateway app install اور open کریں۔
2. اس app میں **Cloud server** enable کریں۔
3. Gateway app جو cloud username اور password دے، اسے copy کریں۔
4. OTP SMS PRO panel میں login کریں اور **Add phone** کھولیں۔
5. Mode میں **Cloud** منتخب کریں۔
6. Gateway username اور password درج کریں۔
7. Phone کو internet، power اور SMS Gateway app کے ساتھ online رکھیں۔
8. ایک محدود test number پر SMS بھیج کر connection check کریں۔

Gateway password صرف panel میں درج کریں۔ اسے GitHub، README، frontend JavaScript یا کسی public issue میں نہ لکھیں۔ App database میں gateway password encrypted شکل میں رکھتی ہے۔

## 6. API key بنائیں

1. Panel میں **Create API** کھولیں۔
2. API key کے لیے نام اور متعلقہ phone منتخب کریں۔
3. Key کو فوراً copy کر کے محفوظ جگہ پر رکھیں۔ یہ key دوبارہ مکمل شکل میں دکھائی نہیں جائے گی۔
4. API key کو frontend یا mobile app میں نہ رکھیں۔ اسے صرف اپنے backend/server سے استعمال کریں۔

## 7. Render service کو دوبارہ deploy ہونے سے بچانے کے لیے

Render free service idle ہونے پر sleep کر سکتی ہے۔ اس project میں `/healthz` endpoint موجود ہے۔ بہتر نتیجے کے لیے UptimeRobot میں monitor بنائیں:

```text
Monitor type: HTTP(s)
URL: https://YOUR-SERVICE.onrender.com/healthz
Interval: 5 minutes
```

Repository میں GitHub Actions کا backup workflow بھی موجود ہے۔ اسے استعمال کرنے کے لیے GitHub repository میں:

1. **Settings > Secrets and variables > Actions** کھولیں۔
2. **New repository secret** دبائیں۔
3. Name میں `APP_URL` لکھیں۔
4. Value میں service کا base URL لکھیں، مثلاً `https://otp-sms-pro.onrender.com`۔
5. Workflow کو **Actions** tab سے manually run کر کے check کریں۔

Free plan کی availability اور sleep limits Render کے موجودہ plan پر depend کرتی ہیں۔ یہ app ایک وقت میں ایک free web service کے لیے configured ہے۔

## 8. آئندہ code update کیسے live ہوگا

Local project میں تبدیلی کے بعد:

```bash
git add .
git commit -m "Update OTP SMS Pro"
git push origin main
```

Render میں repository کی `main` branch connect ہونے کے بعد نئے push پر auto-deploy شروع ہو جائے گا۔ Deploy کے بعد Logs دیکھیں اور `/healthz` دوبارہ check کریں۔

## 9. اہم safety checks

- `ADMIN_PASSWORD`، `DATABASE_URL`، gateway password اور API keys GitHub میں نہ ڈالیں۔
- `SECRET_KEY` کو live database استعمال کرنے کے بعد تبدیل نہ کریں۔
- پہلے `DRY_RUN=1` کے ساتھ test کریں، پھر اصل SMS gateway enable کریں۔
- API key صرف backend میں رکھیں۔
- اگر live deploy fail ہو تو Render Logs میں آخری error دیکھیں؛ عام طور پر مسئلہ missing environment variable، database connection string یا build dependency ہوتا ہے۔

## موجودہ verification

Repository کا موجودہ commit `3c67897` ہے۔ Local self-test کے تمام checks pass ہوئے ہیں، جن میں health endpoint، login، encrypted gateway password، API key، SMS limits اور OTP flow شامل ہیں۔

## References

[1]: https://render.com/docs/infrastructure-as-code "Render Blueprints"
[2]: https://render.com/docs/deploy-flask "Deploy a Flask App on Render"
[3]: https://render.com/docs/configure-environment-variables "Render Environment Variables and Secrets"

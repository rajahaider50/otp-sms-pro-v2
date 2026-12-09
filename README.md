# OTP SMS PRO v2 (Render + Database + API)

Website me 3 option: **Add phone** (sender SIM) | **Create API** (`sk_live_...` keys) | **Chat** (direct SMS).
AI guide: `/guide` (copy karke kisi bhi AI ko dein).

## Live karne ke 5 qadam
1. **GitHub**: is folder ko public repo `rajahaider50/otp-sms-pro-v2` me push kiya gaya hai.
2. **Free database (data na ude)**: Supabase ke free project me `otp_sms` schema aur is app ke tables banaye gaye hain.
   Supabase ka PostgreSQL `Connection string` Render me `DATABASE_URL` ke طور پر set karein.
3. **Render**: New > Blueprint (ya Web Service) > repo chunein. Environment Variables:
   - `ADMIN_PASSWORD` = panel ka mazboot password
   - `DATABASE_URL` = Supabase wali string
   - `DB_SCHEMA` = `otp_sms` (render.yaml khud set karta hai)
   - `SECRET_KEY` = (render.yaml khud bana deta hai; baad me badalna nahi, warna saved gateway passwords nahi khulenge)
   - `APP_NAME` = aapki app ka naam (SMS me nazar aata hai)
4. **Phone par SMS Gateway app**: *Cloud server* ON karein, wahan jo username/password milay woh panel ke
   **Add phone** me dalen (Mode = Cloud). Phone on + internet + app chalti rahe.
5. **Sleep roakna** (15 minute rule): uptimerobot.com par free monitor banayen, URL `https://AAPKA-APP.onrender.com/healthz`,
   interval 5 minute. Extra backup: app khud har 10 min ping karti hai, aur `.github/workflows/keepalive.yml`
   (repo secret `APP_URL`). `/healthz` database/storage ko touch nahi karta.
   Note: ek free service ko 24/7 chalane me ~744 ghante lagte hain, yani 750 ghante wali limit me ek hi service rakhein.

## Limits (SMS package bachane ke liye)
- Har phone: rozana + mahana limit (panel me Limits button)
- Har API key: ghante + rozana limit
- Har number: 5 SMS/ghanta, OTP resend gap 60 sec, OTP 3 koshish, 5 min expiry
- Optional: `ALLOWED_RECIPIENTS=03xx...,03xx...` se API sirf manzoor numbers ko SMS bhejegi
- Sab defaults Environment Variables se badal sakte hain (`.env.example` dekhein)

## Safety
- Gateway passwords database me encrypted, API keys sirf hash ho kar save (key sirf ek baar dikhti hai)
- Panel login par 5 ghalat koshish ke baad 15 minute lock
- **Purana gateway password (`10zPXCCv`) zip me tha: SMS Gateway app me naya password bana lein.**
- API key website/app ke frontend me kabhi na rakhein, sirf apne backend se call karein (guide me likha hai)

## Local test
```
pip install -r requirements.txt
python selftest.py                       # phone ke baghair poora test
DRY_RUN=1 ADMIN_PASSWORD=abc python app.py   # http://127.0.0.1:5000
```

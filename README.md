# Omad — Telegram bot + Mini App

Stack: aiogram 3 (webhook) · FastAPI · PostgreSQL (SQLAlchemy async + Alembic) · vanilla JS Mini App.

## Render'ga deploy
1. Loyihani GitHub'ga push qiling.
2. Render → New → Blueprint → repo'ni tanlang (render.yaml avtomatik o'qiladi).
3. Environment: `BOT_TOKEN` va `ADMIN_IDS` (vergul bilan Telegram ID lar) ni kiriting.
   `DATABASE_URL` avtomatik ulanadi, `WEBAPP_URL` uchun Render'ning `RENDER_EXTERNAL_URL` ishlatiladi.
4. Deploy tugagach botga /start yuboring; adminlar /admin ochadi.

## Sozlash tartibi (admin)
- Vazifalar → kanal qo'shish (bot kanalda ADMIN bo'lishi shart).
- Bot hech qaysi kanalga post yozmaydi (faqat vazifa uchun obunani tekshiradi).
- Pul yechish oyiga bir marta: standart — har oyning 30-kuni 20:00 da ochiladi va 6 soatdan keyin (31-kuni 02:00) yopiladi.
  Admin → Sozlamalar orqali kun, soat va davomiylik o'zgartiriladi. Qisqa oylarda (fevral) oxirgi kun olinadi.
  Har foydalanuvchi bitta oynada bitta so'rov yuboradi (rad etilsa qayta yuborishi mumkin).
- Mukofotlar: 500 dan 300 000 so'mgacha (Admin → Mukofotlar orqali narx va tushish og'irligi o'zgartiriladi).

## Lokal ishga tushirish
`pip install -r requirements.txt`, `.env.example` dagi o'zgaruvchilarni export qiling (WEBAPP_URL — https tunnel),
`alembic upgrade head && uvicorn app.main:app --port 10000`.

## v3 yangiliklar
- **Kafolatli katta yutuqlar** (Admin → Mukofotlar, "kafolat har N ta"): 200 000 → har 10 ta, 300 000 → har 15 ta, 1 000 000 → har 200 ta aylantirishda. Jackpot 💎 — butun bot bo'yicha oyiga 1 marta (ehtimol: Sozlamalar → Jackpot ehtimoli).
- **Himoya**: bir qurilmadan ko'p akkaunt → referal hisoblanmaydi, yechish bloklanadi (Admin → foydalanuvchi kartasi'da tozalash tugmasi).
- **Admin**: 📢 Xabar (hammaga/tanlanganlarga, oddiy yoki xatolik), 🎟 Promokodlar, 🎨 Emoji (premium), bot xatolari adminga keladi.
- **Reyting** 🏆: oy bo'yicha top yutganlar va top takliflar; oyna ochilganda top-3 ga sovg'a balansga tushadi. Eslatma: oyna ochilishidan 1 soat oldin, ochilganda va yopilganda — foydalanuvchilarga bot orqali.
- Aylantirish manbalari: vazifa, referal (1 ta faol do'st = 1 aylantirish), promokod. Kunlik bonus o'chirilgan.
- Premium emoji: botdagi matn va tugmalarga avtomatik qo'llanadi (Telegram Premium egasi/Fragment username talab qilinishi mumkin; rad etilsa oddiy emoji ko'rinadi).

## Isbot kanal + premium emoji
- /admin → 🧾 Isbot kanal → kanalni ulang (@nom, t.me havolasi yoki yopiq kanal taklif havolasi). Botda va Mini Appda «🧾 Isbot kanal» tugmasi chiqadi. Bot kanalga hech narsa yozmaydi.
- /admin → 🎨 Emoji → ➕ → premium emojilarni yuboring: ular botdagi xabar va tugmalarda ishlatiladi. Telegram bot uchun premium emojiga ruxsat bermasa, oddiy emoji ko'rinadi.
- /admin javob bermasa: botga /id yuboring va chiqqan raqamni Render'dagi ADMIN_IDS ga yozing.

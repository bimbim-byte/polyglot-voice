"""Template kredensial bot Telegram.

Cara pakai:
1. Salin file ini menjadi ``API_token.py``::

       copy API_token.example.py API_token.py

2. Isi token bot dan id chat admin di bawah ini.

   - Token bot didapat dari @BotFather (https://t.me/BotFather).
   - ID admin bisa dicek lewat @userinfobot.

Jangan commit ``API_token.py`` ke repositori publik — sudah di-ignore lewat
`.gitignore`. Sebagai alternatif, set environment variable ``BOT_TOKEN`` dan
``ADMIN_ID`` (dipakai oleh Docker image).
"""

TOKEN = "ISI_TOKEN_BOT_KAMU"
ID_ADMIN = "ISI_ID_CHAT_ADMIN"
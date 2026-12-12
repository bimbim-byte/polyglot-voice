<div align="center">

# 🌐 Polyglot Voice

**Translate + Text-to-Speech dalam satu paket** — tersedia sebagai bot Telegram, CLI, dan GUI desktop.

*Google Translate untuk teks · gTTS untuk suara · python-telegram-bot untuk chat*

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-29-2496ED?style=flat&logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

---

## ✨ Fitur

- **Terjemah 63 bahasa** — deteksi otomatis bahasa sumber.
- **Text-to-Speech** — ubah teks jadi suara mp3 (17 aksen Google TLD).
- **3 antarmuka** — sama-sama memakai satu inti (`translator_core.py`):
  - 🤖 **Bot Telegram** (`main.py`)
  - ⌨️ **CLI interaktif** (`translate.py`)
  - 🖥️ **GUI desktop** Tkinter (`gui.py`)
- **Pengaturan lengkap** — bahasa target, domain/aksen, kecepatan suara, mode output, folder suara, auto-play.
- **Docker-ready** — image headless untuk bot, token di-inject lewat env.
- **26 test** (24 offline + 2 live) memakai `unittest` standar, tanpa `pytest`.

---

## 🚀 Instalasi lokal

```bash
# 1. Buat & aktifkan virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows PowerShell: .venv\Scripts\Activate.ps1

# 2. Install dependensi
pip install -r requirements.txt

# 3. Siapkan kredensial bot (hanya untuk main.py)
copy API_token.example.py API_token.py
# lalu isi TOKEN dan ID_ADMIN di API_token.py
```

> `API_token.py` berisi rahasia — file ini **sudah dimasukkan ke `.gitignore`** dan tidak akan ikut ter-upload ke GitHub.

---

## ▶️ Cara menjalankan

### 🤖 Bot Telegram

```bash
python main.py
```

Atau lewat environment variable (untuk Docker / CI):

```bash
BOT_TOKEN=... ADMIN_ID=... python main.py
```

**Perintah bot:**

| Perintah | Fungsi |
|---|---|
| `/start` | Mulai & inisialisasi pengaturan |
| `/help` | Bantuan singkat |
| `/setting` | Buka menu pengaturan (tombol inline) |
| `/list` | Daftar bahasa yang didukung |
| `/trans <lang> <teks>` | Terjemah langsung, mis. `/trans id hello world` |
| `/speech <lang> <teks>` | Ubah teks jadi voice note |
| `/delete` | Reset pengaturan (deep-link) |
| `/feedback <pesan>` | Kirim feedback ke admin |

Cukup kirim **teks biasa** → bot langsung menerjemah / menyuarakan sesuai mode output Anda.

### ⌨️ CLI

```bash
python translate.py
```

| Perintah | Fungsi |
|---|---|
| ketik teks biasa | terjemah / suara sesuai pengaturan |
| `/setting` | buka menu pengaturan |
| `/trans id halo` | terjemah langsung ke bahasa tertentu |
| `/speech id halo` | buat suara langsung |
| `/quit` / `/exit` / `/q` | keluar |

### 🖥️ GUI

```bash
python gui.py
```

Pilih bahasa & domain di dropdown, tempel teks, klik **Terjemahkan** / **Suara**. Hasil bisa disalin ke clipboard dan suara otomatis diputar bila opsi aktif.

---

## ⚙️ Pengaturan

| Opsi | Nilai |
|---|---|
| `Language` | kode bahasa target (63 bahasa) |
| `Domain` | TLD Google untuk aksen suara (17 domain) |
| `VoiceSpeed` | `fast` / `slow` |
| `Output` | `translate` · `voice` · `translate+voice` |
| `VoicePath` | folder penyimpanan mp3 |
| `VoicePlay` | putar suara otomatis `true` / `false` |

Pengaturan disimpan di [`translate_config.json`](translate_config.json).

---

## 🐳 Docker

Image untuk menjalankan bot secara headless — token **tidak** ikut terbake ke image.

```bash
# siapkan kredensial
copy docker\env.example docker\.env    # edit isinya

# jalankan
cd docker
docker compose up -d
docker compose logs -f
docker compose down
```

Panduan lengkap: [`docker/README.md`](docker/README.md).

---

## 🧪 Menjalankan test

```bash
# test offline (default)
python -m unittest discover -s tests -v

# semuanya termasuk live (terjemah + TTS, butuh internet)
SKIP_LIVE=0 python -m unittest discover -s tests -v
```

---

## 📁 Struktur proyek

```
├── main.py                  # 🤖 Bot Telegram (python-telegram-bot v22, async)
├── translate.py             # ⌨️ CLI interaktif
├── gui.py                   # 🖥️ GUI Tkinter
├── translator_core.py       # ⚙️ Inti: config, translate (HTTP + fallback), TTS, clipboard, audio
├── dataObject.py            # 📦 Loader data kompatibel (dipanggil bot & test)
├── chuckSpliter.py          # ✂️ Util chunk list
├── pageLangDom.py           # 🔢 Pagination keyboard inline Telegram
│
├── language_list.txt        # data: kode bahasa -> nama
├── domain_list.txt          # data: negara -> TLD Google
├── translate_list.txt       # data: kode bahasa -> nama inggris (untuk TTS)
├── translate_utilities.json # data gabungan ketiganya (dipakai runtime)
├── translate_config.json    # konfigurasi pengguna
│
├── requirements.txt         # dependensi
├── docker/                  # 🐳 Dockerfile, compose, env.example, README
├── tests/                   # 🧪 unittest (offline + live)
└── API_token.example.py     # 🔑 template kredensial (jangan commit API_token.py)
```

---

## 🔒 Catatan keamanan

- Jangan pernah commit [`API_token.py`](API_token.py) — file ini berisi token bot & id admin.
- Di Docker, kredensial dikirim lewat `BOT_TOKEN` / `ADMIN_ID` saat runtime, bukan dibakar ke image.
- Folder `output/` berisi build lama (`.exe`) dan **tidak digunakan** oleh kode utama — bisa diabaikan.

---

## 📋 Lisensi

Didistribusikan di bawah lisensi **MIT**. Lihat [`LICENSE`](LICENSE).

---

<div align="center">

Dibuat dengan ❤️ untuk penerjemah iseng & pembelajar bahasa.

</div>
# Docker image: translate-bot

Image untuk menjalankan **bot Telegram** (`main.py`) di dalam container.
Token **tidak ikut terbake** ke image — selalu di-inject lewat env var saat runtime.

## Build (dari root workspace)

```bash
docker build -f docker/Dockerfile -t translate-bot:latest .
```

## Menyiapkan kredensial

Salin `docker/env.example` menjadi `docker/.env` lalu isi:

```
BOT_TOKEN=token_bot_kamu
ADMIN_ID=id_chat_admin
```

## Menjalankan dengan docker compose (disarankan)

```bash
cd docker
docker compose up -d
docker compose logs -f        # lihat log
docker compose down           # hentikan
```

Pengaturan per-user disimpan di volume `bot-data` (file `conversationbot`), jadi
tidak hilang walau container di-restart.

## Menjalankan manual

```bash
docker run -d --name translate-bot \
  --env-file docker/.env \
  -v translate-bot-data:/app/data \
  translate-bot:latest

docker logs -f translate-bot
docker stop translate-bot && docker rm translate-bot
```

## Verifikasi cepat di dalam container

```bash
# test suite offline (26 test)
docker run --rm translate-bot:latest python -m unittest discover -s tests

# smoke test terjemahan langsung (butuh internet)
docker run --rm --env-file docker/.env translate-bot:latest \
  python -c "from translator_core import translate_text; print(translate_text('hello','id'))"

# bot langsung (polling)
docker run --rm --env-file docker/.env translate-bot:latest
```

## Struktur

| File | Fungsi |
|---|---|
| `Dockerfile` | image `python:3.13-slim`, non-root user, healthcheck |
| `Dockerfile.dockerignore` | exclude `API_token.py`, `output/`, cache, dll dari build context |
| `docker-compose.yml` | run + volume persistensi |
| `env.example` | contoh variabel kredensial |

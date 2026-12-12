"""Telegram bot for translation and text-to-speech.

Rewritten for **python-telegram-bot v22+** (async API).  All translation and
TTS work runs through :mod:`translator_core`, so the bot shares the same
robust HTTP fallback logic as the CLI and the GUI.

Run::

    conda activate xmypro
    python main.py
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackContext,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PicklePersistence,
    filters,
)
from telegram.helpers import create_deep_linked_url

try:  # optional: the Docker image injects credentials via env vars instead
    import API_token as key
except ImportError:  # pragma: no cover - only when API_token.py is absent
    key = None
import dataObject as data
import pageLangDom
import translator_core as core

# --------------------------------------------------------------------------- #
# logging & constants
# --------------------------------------------------------------------------- #
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Prefer environment variables (used by the Docker image / compose) and fall
# back to API_token.py so the existing local workflow keeps working unchanged.
API_TOKEN = os.environ.get("BOT_TOKEN") or (key.TOKEN if key else "")
ID_ADMIN = os.environ.get("ADMIN_ID") or (key.ID_ADMIN if key else "")

# Where the bot keeps its per-user settings; overridable for Docker volumes.
PERSISTENCE_FILE = os.environ.get("PERSISTENCE_FILE", "conversationbot")

# Languages supported by both the language table and the TTS source table.
_auto_lang = list(set(data.language_dict).intersection(set(data.trans_dict)))
language_dict = {k: v for k, v in data.language_dict.items() if k in _auto_lang}

# Inline keyboard for the /setting command
SETTINGS_KEYBOARD = InlineKeyboardMarkup(
    [
        [
            InlineKeyboardButton("Language", callback_data="/language"),
            InlineKeyboardButton("Domain", callback_data="/domain"),
        ],
        [
            InlineKeyboardButton("VoiceSpeed", callback_data="/voicespeed"),
            InlineKeyboardButton("Output", callback_data="/output"),
        ],
    ]
)

# Regex for the /trans and /speech commands: /cmd <lang> | text  OR  /cmd <lang> text
_INLINE_RE = re.compile(r"^([a-zA-Z\-]{2,5})\s+(?:\|\s+)?(.+)$", re.DOTALL)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _ensure_defaults(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Initialise per-user settings if missing."""
    ud = context.user_data
    ud.setdefault("Language", "en")
    ud.setdefault("Domain", "com")
    ud.setdefault("VoiceSpeed", "slow")
    ud.setdefault("Output", "translate+voice")


def _facts_to_str(ud: dict[str, Any]) -> str:
    lang = ud.get("Language", "en")
    dom = ud.get("Domain", "com")
    lang_name = language_dict.get(lang, data.language_dict.get(lang, "?"))
    dom_name = data.domain_dict.get(dom, "?")
    facts = [
        f"\U0001F30E Language : {lang} ({lang_name})",
        f"\U0001F310 Domain : {dom} ({dom_name})",
        f"\U0001F5E3 VoiceSpeed : {ud.get('VoiceSpeed', 'slow')}",
        f"\U0001F4E3 Output : {ud.get('Output', 'translate+voice')}",
    ]
    return "\n".join(facts).join(["\n", "\n"])


async def _reply_setting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _ensure_defaults(context)
    reply_text = f"<b>YOUR SETTING :</b>\n{_facts_to_str(context.user_data)}"
    target = update.callback_query if update.callback_query else update.message
    if update.callback_query:
        await update.callback_query.edit_message_text(
            reply_text, parse_mode="HTML", reply_markup=SETTINGS_KEYBOARD
        )
    else:
        await update.message.reply_text(reply_text, parse_mode="HTML", reply_markup=SETTINGS_KEYBOARD)


async def _send_voice(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
    lang: str,
    domain: str,
    slow: bool,
) -> None:
    """Synthesize speech and send it as a voice message, cleaning up afterwards."""
    import asyncio  # local import keeps the module import cheap

    voice_path = await asyncio.to_thread(
        core.synthesize_voice, text, lang, domain, slow, core.default_voice_dir()
    )

    try:
        with open(voice_path, "rb") as fh:
            await context.bot.send_voice(chat_id=update.effective_chat.id, voice=fh)
    finally:
        try:
            os.remove(voice_path)
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# command handlers
# --------------------------------------------------------------------------- #
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _ensure_defaults(context)
    user = update.effective_user
    text = (
        f"\U0001F44B Hello {user.first_name}!\n"
        "This BOT can translate any language to any language and turn text to speech.\n"
        "Send your text to me, I will translate it for you.\n\n"
        "\U0001F4A1 To know how to use me check /help.\n"
        "\U0001F4A1 To see supported languages /list."
    )
    await update.message.reply_text(text)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "First, set your configuration using /setting\n"
        "Then send me any text that you need to translate or convert to speech.\n\n"
        "<i>Output will be adjusted by your settings.</i>\n\n"
        "Commands:\n"
        "  /setting - open settings menu\n"
        "  /trans <lang> <text> - translate text (e.g. /trans id hello)\n"
        "  /speech <lang> <text> - speech only (e.g. /speech id hello)\n"
        "  /list - show supported languages\n"
        "  /feedback <text> - send feedback\n"
        "  /delete - reset your settings"
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def setting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply_setting(update, context)


async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    reply = "<b>Supported languages:</b>"
    for lang_code, name in language_dict.items():
        reply += f"\n \u2705 {name} ({lang_code})"
    # Telegram message limit is 4096 chars; split if needed
    if len(reply) <= 4000:
        await update.message.reply_text(reply, parse_mode="HTML")
    else:
        for i in range(0, len(reply), 4000):
            await update.message.reply_text(reply[i : i + 4000], parse_mode="HTML")


async def delete_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    reply_text = "<b>Are you sure you want to reset your settings?</b>"
    url = create_deep_linked_url(context.bot.username, "start_over")
    keyboard = InlineKeyboardMarkup.from_button(
        InlineKeyboardButton(text="YES, I'M SURE", url=url)
    )
    await update.message.reply_text(reply_text, parse_mode="HTML", reply_markup=keyboard)


async def feedback_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    args = context.args
    if not args:
        reply_text = "Error : Wrong format\n\n<b>Format</b>:\n/feedback (your opinion)"
        await update.message.reply_text(reply_text, parse_mode="HTML")
        return

    feedback_text = " ".join(args)
    name = user.username or user.first_name
    msg = f"<b>Feedback from @{name} ({user.id}) :</b>\n<code>{feedback_text}</code>"
    await context.bot.send_message(ID_ADMIN, msg, parse_mode="HTML", protect_content=True)
    await update.message.reply_text("Thanks for your feedback, enjoy your day :)")


async def start_over(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.clear()
    _ensure_defaults(context)
    user = update.effective_user
    text = (
        f"\U0001F44B Hello {user.first_name}! Your settings have been reset.\n"
        "This BOT can translate any language to any language and turn text to speech.\n"
        "Send your text to me, I will translate it for you.\n\n"
        "\U0001F4A1 To know how to use me check /help.\n"
        "\U0001F4A1 To see supported languages /list."
    )
    await update.message.reply_text(text)


# --------------------------------------------------------------------------- #
# callback query handlers (settings)
# --------------------------------------------------------------------------- #
async def setting_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = pageLangDom.language_page(1, language_dict)
    await query.edit_message_text("\U0001F30E Choose your language:", reply_markup=InlineKeyboardMarkup(keyboard))


async def setting_language_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    parts = str(query.data).split("_")
    position = parts[0]
    page = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1

    if position == "right":
        page += 1
    elif position == "left":
        page -= 1
    else:
        await query.answer("This button does nothing")
        return

    await query.answer()
    keyboard = pageLangDom.language_page(page, language_dict)
    await query.edit_message_text(
        "\U0001F30E Choose your language:", reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def setting_language_fix(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    context.user_data["Language"] = str(query.data)
    await query.answer(f"Language: {query.data}")
    await _reply_setting(update, context)


async def setting_domain(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = pageLangDom.domainPage(1, data.domain_dict)
    await query.edit_message_text("\U0001F310 Choose your domain:", reply_markup=InlineKeyboardMarkup(keyboard))


async def setting_domain_page(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    parts = str(query.data).split("_")
    position = parts[0]
    page = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1

    if position == "right":
        page += 1
    elif position == "left":
        page -= 1
    else:
        await query.answer("This button does nothing")
        return

    await query.answer()
    keyboard = pageLangDom.domainPage(page, data.domain_dict)
    await query.edit_message_text(
        "\U0001F310 Choose your domain:", reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def setting_domain_fix(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    context.user_data["Domain"] = str(query.data)
    await query.answer(f"Domain: {query.data}")
    await _reply_setting(update, context)


async def setting_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = [
        [
            InlineKeyboardButton("Fast", callback_data="voice_fast"),
            InlineKeyboardButton("Slow", callback_data="voice_slow"),
        ]
    ]
    await query.edit_message_text(
        "\U0001F5E3 Choose your voice speed:", reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def setting_voice_fix(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    parts = str(query.data).split("_")
    if len(parts) != 2:
        await query.answer("Error!")
        return
    context.user_data["VoiceSpeed"] = parts[1]
    await query.answer(f"VoiceSpeed: {parts[1]}")
    await _reply_setting(update, context)


async def setting_output(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("Translate + Voice", callback_data="translate+voice")],
        [
            InlineKeyboardButton("Translate", callback_data="translate"),
            InlineKeyboardButton("Voice", callback_data="voice"),
        ],
    ]
    await query.edit_message_text(
        "\U0001F4E3 Choose your output:", reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def setting_output_fix(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    context.user_data["Output"] = str(query.data)
    await query.answer(f"Output: {query.data}")
    await _reply_setting(update, context)


# --------------------------------------------------------------------------- #
# message handler
# --------------------------------------------------------------------------- #
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _ensure_defaults(context)
    ud = context.user_data
    lang = ud["Language"]
    dom = ud["Domain"]
    slow = ud["VoiceSpeed"] == "slow"
    output = ud["Output"]
    your_text = update.message.text

    try:
        result = await core.translate_text_async(your_text, lang, dom)
    except Exception as exc:  # noqa: BLE001
        logger.error("translate failed: %s", exc)
        await update.message.reply_text(f"[ERROR] Translation failed: {exc}")
        return

    if output == "translate":
        await update.message.reply_text(f"<code>{result.text}</code>", parse_mode="HTML")

    elif output == "voice":
        # Speak the original text in the detected source language
        from_lang = core.resolve_source_language(result.source_language, lang)
        await _send_voice(update, context, your_text, from_lang, dom, slow)

    else:  # translate+voice
        await update.message.reply_text(f"<code>{result.text}</code>", parse_mode="HTML")
        target = core.resolve_source_language(result.target_language, lang)
        await _send_voice(update, context, result.text, target, dom, slow)


async def trans_only(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _ensure_defaults(context)
    args = context.args
    if not args or len(args) < 2:
        text = (
            "Error : Wrong format\n\n<b>Format</b>:\n"
            "/trans (language-code) (any text)\n"
            "or\n"
            "/trans (language-code) | (any text)"
        )
        await update.message.reply_text(text, parse_mode="HTML")
        return

    joined = " ".join(args)
    match = _INLINE_RE.match(joined)
    if not match:
        await update.message.reply_text("Error : Wrong format", parse_mode="HTML")
        return

    lang = match.group(1)
    text = match.group(2).strip()

    if lang not in language_dict:
        await update.message.reply_text(
            "Language not supported, see /list for supported languages.", parse_mode="HTML"
        )
        return

    try:
        result = await core.translate_text_async(text, lang)
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"[ERROR] Translation failed: {exc}")
        return

    await update.message.reply_text(f"<code>{result.text}</code>", parse_mode="HTML")


async def speech_only(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    _ensure_defaults(context)
    dom = context.user_data["Domain"]
    slow = context.user_data["VoiceSpeed"] == "slow"
    args = context.args

    if not args or len(args) < 2:
        text = (
            "Error : Wrong format\n\n<b>Format</b>:\n"
            "/speech (language-code) (any text)\n"
            "or\n"
            "/speech (language-code) | (any text)"
        )
        await update.message.reply_text(text, parse_mode="HTML")
        return

    joined = " ".join(args)
    match = _INLINE_RE.match(joined)
    if not match:
        await update.message.reply_text("Error : Wrong format", parse_mode="HTML")
        return

    lang = match.group(1)
    text = match.group(2).strip()

    if lang not in language_dict:
        await update.message.reply_text(
            "Language not supported, see /list for supported languages.", parse_mode="HTML"
        )
        return

    try:
        await _send_voice(update, context, text, lang, dom, slow)
    except Exception as exc:  # noqa: BLE001
        await update.message.reply_text(f"[ERROR] Speech failed: {exc}")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Exception while handling update:", exc_info=context.error)


# --------------------------------------------------------------------------- #
# application bootstrap
# --------------------------------------------------------------------------- #
def build_application() -> Application:
    persistence = PicklePersistence(filepath=PERSISTENCE_FILE)
    app = ApplicationBuilder().token(API_TOKEN).persistence(persistence).build()

    # Language pagination
    app.add_handler(CallbackQueryHandler(setting_language, pattern=r"^/language$"))
    app.add_handler(CallbackQueryHandler(setting_language_page, pattern=r"^(none|right|left)_\d+_lang$"))
    app.add_handler(CallbackQueryHandler(setting_language_fix, pattern=f"^({data.pattern_language})$"))

    # Domain pagination
    app.add_handler(CallbackQueryHandler(setting_domain, pattern=r"^/domain$"))
    app.add_handler(CallbackQueryHandler(setting_domain_page, pattern=r"^(none|right|left)_\d+_dom$"))
    app.add_handler(CallbackQueryHandler(setting_domain_fix, pattern=f"^({data.pattern_domain})$"))

    # Voice speed
    app.add_handler(CallbackQueryHandler(setting_voice, pattern=r"^/voicespeed$"))
    app.add_handler(CallbackQueryHandler(setting_voice_fix, pattern=r"^voice_(fast|slow)$"))

    # Output
    app.add_handler(CallbackQueryHandler(setting_output, pattern=r"^/output$"))
    app.add_handler(CallbackQueryHandler(setting_output_fix, pattern=r"^(translate\+voice|translate|voice)$"))

    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("start", start_over, filters=filters.Regex("start_over")))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("setting", setting))
    app.add_handler(CommandHandler("list", list_cmd))
    app.add_handler(CommandHandler("trans", trans_only))
    app.add_handler(CommandHandler("speech", speech_only))
    app.add_handler(CommandHandler("delete", delete_cmd))
    app.add_handler(CommandHandler("feedback", feedback_cmd))

    # Plain text message handler
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    app.add_error_handler(error_handler)
    return app


def main() -> None:
    if not API_TOKEN:
        raise SystemExit(
            "BOT_TOKEN is not set. Export BOT_TOKEN (and ADMIN_ID) or restore API_token.py."
        )
    logger.info("Starting Bot...")
    app = build_application()
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

"""Interactive CLI translator / text-to-speech tool.

Commands (typed at the prompt):

* ``/setting``  - open the settings menu
* ``/trans <lang> <text>``  - translate *text* into *lang* (ignores saved output)
* ``/speech <lang> <text>``  - generate speech for *text* in *lang*
* anything else  - translated / spoken according to the current ``Output`` setting
* ``/quit`` or ``/exit``  - exit

All translation/TTS logic is delegated to :mod:`translator_core` so the CLI
stays a thin presentation layer.
"""

from __future__ import annotations

import sys

import translator_core as core


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def prompt(message: str) -> str:
    """Read input, handling EOF / Ctrl-C gracefully."""
    try:
        return input(message)
    except (EOFError, KeyboardInterrupt):
        print()  # newline after the interrupt
        return "/quit"


def parse_inline_command(text: str, command: str) -> tuple[str, str]:
    """Extract ``(lang, remaining_text)`` from ``/<command> <lang> <text>``."""
    prefix = f"/{command} "
    stripped = text[len(prefix):].strip()
    parts = stripped.split(maxsplit=1)
    if len(parts) < 2:
        return "", ""
    return parts[0].strip(), parts[1].strip()


# --------------------------------------------------------------------------- #
# action handlers
# --------------------------------------------------------------------------- #
def do_translate(settings: core.Settings, dest: str, text: str) -> None:
    """Translate *text* into *dest* and print/copy the result."""
    try:
        result = core.translate_text(text, dest, settings.domain)
    except Exception as exc:  # noqa: BLE001
        print(f"[ERROR] Translation failed: {exc}")
        return

    print(f"Translate ({result.source_language} -> {result.target_language}) :")
    print(result.text)
    if core.copy_to_clipboard(result.text):
        print("--- copied to clipboard ---")


def do_speech(settings: core.Settings, lang: str, text: str) -> None:
    """Synthesize speech for *text* in *lang* and optionally play it."""
    try:
        audio = core.synthesize_voice(text, lang, settings.domain, settings.slow, settings.voice_path)
    except Exception as exc:  # noqa: BLE001
        print(f"[ERROR] Speech synthesis failed: {exc}")
        return

    print(f"Voice saved: {audio}")
    if core.copy_to_clipboard(str(audio)):
        print("--- path copied ---")
    if settings.voice_play:
        core.play_audio(audio)


def do_default(settings: core.Settings, text: str) -> None:
    """Handle plain text according to the saved Output setting."""
    output = settings.output
    if output == "translate":
        do_translate(settings, settings.language, text)
    elif output == "voice":
        # Translate first to get the source language, then speak the original text.
        try:
            result = core.translate_text(text, settings.language, settings.domain)
            from_lang = core.resolve_source_language(result.source_language, settings.language)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] Translation failed: {exc}")
            return
        do_speech(settings, from_lang, text)
    elif output == "translate+voice":
        try:
            result = core.translate_text(text, settings.language, settings.domain)
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] Translation failed: {exc}")
            return
        print(f"Translate ({result.source_language} -> {result.target_language}) :")
        print(result.text)
        if core.copy_to_clipboard(result.text):
            print("--- copied to clipboard ---")
        target = core.resolve_source_language(result.target_language, settings.language)
        do_speech(settings, target, result.text)
    else:
        print(f"[ERROR] Unknown output mode: {output}")


# --------------------------------------------------------------------------- #
# settings menu
# --------------------------------------------------------------------------- #
def _menu_language(settings: core.Settings) -> None:
    languages, _, _ = core.load_utilities()
    items = list(languages.items())
    for no, (key, value) in enumerate(items, 1):
        print(f"  {no:>3}) {value} ({key})")
    raw = prompt("Pilihanmu\t: ").strip()
    try:
        idx = int(raw) - 1
    except ValueError:
        print("Input tidak valid.")
        return
    if 0 <= idx < len(items):
        settings.language = items[idx][0]
        settings.save()
        print(f"Language set to {settings.language}")


def _menu_domain(settings: core.Settings) -> None:
    _, domains, _ = core.load_utilities()
    items = list(domains.items())
    for no, (key, value) in enumerate(items, 1):
        print(f"  {no:>3}) {value} ({key})")
    raw = prompt("Pilihanmu\t: ").strip()
    try:
        idx = int(raw) - 1
    except ValueError:
        print("Input tidak valid.")
        return
    if 0 <= idx < len(items):
        settings.domain = items[idx][0]
        settings.save()
        print(f"Domain set to {settings.domain}")


def _menu_voice_speed(settings: core.Settings) -> None:
    print("  1) Fast\n  2) Slow")
    raw = prompt("Pilihanmu\t: ").strip()
    if raw in {"1", "fast"}:
        settings.voice_speed = "fast"
    elif raw in {"2", "slow"}:
        settings.voice_speed = "slow"
    else:
        print("Input tidak valid.")
        return
    settings.save()
    print(f"VoiceSpeed set to {settings.voice_speed}")


def _menu_output(settings: core.Settings) -> None:
    print("  1) Translate + Voice\n  2) Translate\n  3) Voice")
    raw = prompt("Pilihanmu\t: ").strip()
    mapping = {"1": "translate+voice", "2": "translate", "3": "voice"}
    if raw in mapping:
        settings.output = mapping[raw]
        settings.save()
        print(f"Output set to {settings.output}")
    else:
        print("Input tidak valid.")


def _menu_voice_path(settings: core.Settings) -> None:
    from pathlib import Path

    raw = prompt("New voice path: ").strip()
    if not raw:
        return
    path = Path(raw.replace("\\", "/").rstrip("/"))
    if path.is_dir():
        settings.voice_path = path
        settings.save()
        print(f"VoicePath set to {settings.voice_path}")
    else:
        print(f"Path does not exist: {path}")


def _menu_voice_play(settings: core.Settings) -> None:
    print("  1) Yes\n  2) No")
    raw = prompt("Pilihanmu\t: ").strip()
    if raw == "1":
        settings.voice_play = True
    elif raw == "2":
        settings.voice_play = False
    else:
        print("Input tidak valid.")
        return
    settings.save()
    print(f"VoicePlay set to {'Yes' if settings.voice_play else 'No'}")


MENU_ACTIONS = {
    "1": _menu_language,
    "2": _menu_domain,
    "3": _menu_voice_speed,
    "4": _menu_output,
    "5": _menu_voice_path,
    "6": _menu_voice_play,
}


def show_settings(settings: core.Settings) -> None:
    print("YOUR SETTING :")
    print(settings.facts_to_str())


def do_setting_menu(settings: core.Settings) -> None:
    while True:
        show_settings(settings)
        print("\nMenu:")
        print("  1) Language   2) Domain   3) VoiceSpeed")
        print("  4) Output    5) VoicePath  6) VoicePlay")
        print("  9) Back")
        choice = prompt("Pilihanmu\t: ").strip()
        if choice == "9":
            core.clear_console()
            break
        action = MENU_ACTIONS.get(choice)
        if action is None:
            print("Unknown choice. Type '9' to go back.")
            continue
        action(settings)
        # small pause so the user can read the result
        try:
            input("\nPress Enter to continue...")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        core.clear_console()


# --------------------------------------------------------------------------- #
# main loop
# --------------------------------------------------------------------------- #
def main() -> None:
    core.setup_logging()
    settings = core.Settings.load()

    # Warn if the saved voice path was missing.
    if settings.voice_path_fallback:
        print(f"[INFO] Saved VoicePath was invalid; using {settings.voice_path}")

    show_settings(settings)

    while True:
        text = prompt("\nType your text\t: ").strip()
        if not text:
            continue
        if text in {"/quit", "/exit", "/q"}:
            print("Bye!")
            break
        if text == "/setting":
            do_setting_menu(settings)
            continue
        if text.startswith("/trans "):
            lang, rest = parse_inline_command(text, "trans")
            if not lang or not rest:
                print("Format: /trans <language-code> <text>")
                continue
            do_translate(settings, lang, rest)
            continue
        if text.startswith("/speech "):
            lang, rest = parse_inline_command(text, "speech")
            if not lang or not rest:
                print("Format: /speech <language-code> <text>")
                continue
            do_speech(settings, lang, rest)
            continue
        if text.startswith("/"):
            print(f"Unknown command: {text}")
            print("Available: /setting, /trans, /speech, /quit")
            continue
        do_default(settings, text)


if __name__ == "__main__":
    main()

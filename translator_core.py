"""Core translation / text-to-speech logic.

Single source of truth shared by the CLI (``translate.py``), the desktop GUI
(``gui.py``) and the Telegram bot (``main.py``).

Design notes
------------
* Every path is resolved against this file's directory, so the modules work no
  matter what the current working directory is.
* Translation uses the plain Google ``translate_a/single`` endpoint through
  ``requests`` (fast, synchronous, thread-safe).  ``googletrans`` is kept as a
  fallback because the installed release is async-only and occasionally
  returns ``403`` for the per-TLD hosts.
* Nothing in this module raises on import: missing optional dependencies
  (``vlc``, ``pyperclip``, ``gtts``) are detected lazily so a broken install
  cannot stop the CLI or the bot from starting.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent

UTILITIES_JSON = BASE_DIR / "translate_utilities.json"
CONFIG_JSON = BASE_DIR / "translate_config.json"
LANGUAGE_TXT = BASE_DIR / "language_list.txt"
DOMAIN_TXT = BASE_DIR / "domain_list.txt"
TRANS_TXT = BASE_DIR / "translate_list.txt"

DEFAULT_VOICE_DIR = BASE_DIR / "voice"

#: Host that Google still answers without a `client=` dance.
FALLBACK_TRANSLATE_HOST = "translate.googleapis.com"

OUTPUT_CHOICES: Tuple[str, ...] = ("translate+voice", "translate", "voice")
VOICE_SPEED_CHOICES: Tuple[str, ...] = ("fast", "slow")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "Language": "en",
    "Domain": "com",
    "VoiceSpeed": "slow",
    "Output": "translate+voice",
    "VoicePath": "",
    "VoicePlay": False,
}

REQUEST_TIMEOUT = 20.0

#: Remembers which per-TLD hosts are known to answer (``False`` = never retry).
_host_health: Dict[str, bool] = {}
_host_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# data files
# --------------------------------------------------------------------------- #
def _read_lines(path: Path) -> List[str]:
    """Return meaningful lines of *path* (blank lines and ``#`` comments dropped)."""
    if not path.exists():
        logger.warning("data file not found: %s", path)
        return []

    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            raw = path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - latin-1 never fails
        return []

    lines: List[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
    return lines


def _parse_pairs(lines: Iterable[str], separator: str) -> Dict[str, str]:
    """Split ``key<sep>value`` lines on the **first** separator only."""
    result: Dict[str, str] = {}
    for line in lines:
        if separator not in line:
            logger.warning("skipping malformed line: %r", line)
            continue
        key, value = line.split(separator, 1)
        key, value = key.strip(), value.strip()
        if key and value:
            result[key] = value
    return result


def _load_from_json() -> Optional[Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]]:
    if not UTILITIES_JSON.exists():
        return None
    try:
        with UTILITIES_JSON.open(encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("cannot read %s (%s); falling back to .txt files", UTILITIES_JSON.name, exc)
        return None

    if not isinstance(payload, list) or len(payload) < 3:
        logger.warning("%s has an unexpected shape; falling back to .txt files", UTILITIES_JSON.name)
        return None

    language, domain, trans = payload[0], payload[1], payload[2]
    if not all(isinstance(part, dict) and part for part in (language, domain, trans)):
        logger.warning("%s contains empty sections; falling back to .txt files", UTILITIES_JSON.name)
        return None

    return (
        {str(k): str(v) for k, v in language.items()},
        {str(k): str(v) for k, v in domain.items()},
        {str(k): str(v) for k, v in trans.items()},
    )


def _load_from_txt() -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]:
    language = _parse_pairs(_read_lines(LANGUAGE_TXT), ":")
    # domain_list.txt is written as ``Country:tld`` -> invert to ``tld: Country``.
    domain = {
        tld: country
        for country, tld in _parse_pairs(_read_lines(DOMAIN_TXT), ":").items()
    }
    trans = _parse_pairs(_read_lines(TRANS_TXT), "=")
    return language, domain, trans


def normalize_domain_dict(domain: Mapping[str, str]) -> Dict[str, str]:
    """Lower-case the TLDs and drop unusable entries.

    ``domain_list.txt`` contains ``Russia:Ru``; ``translate.google.Ru`` is not a
    valid host, so every TLD is folded to lower case here.
    """
    cleaned: Dict[str, str] = {}
    for tld, country in domain.items():
        key = str(tld).strip().lower().lstrip(".")
        if not key or not re.fullmatch(r"[a-z0-9.\-]+", key):
            logger.warning("dropping invalid domain entry: %r", tld)
            continue
        cleaned[key] = str(country).strip()
    return cleaned


_utilities_cache: Optional[Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]] = None


def load_utilities() -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]:
    """Return ``(language_dict, domain_dict, trans_dict)``, cached per process."""
    global _utilities_cache
    if _utilities_cache is not None:
        return _utilities_cache

    loaded = _load_from_json()
    if loaded is None:
        loaded = _load_from_txt()

    language, domain, trans = loaded
    if not language:
        raise RuntimeError(f"no language table available ({LANGUAGE_TXT.name} / {UTILITIES_JSON.name})")
    if not trans:
        logger.warning("translation source table is empty; auto-detected language names will be codes")

    _utilities_cache = (dict(language), normalize_domain_dict(domain), dict(trans))
    return _utilities_cache


def reload_utilities() -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]:
    """Drop the cache and re-read the data files (used by the tests)."""
    global _utilities_cache
    _utilities_cache = None
    return load_utilities()


def build_pattern(keys: Iterable[str]) -> str:
    """Build a regex alternation of *keys*, longest first, fully escaped."""
    unique = sorted({str(key) for key in keys if str(key)}, key=len, reverse=True)
    return "|".join(re.escape(key) for key in unique)


# --------------------------------------------------------------------------- #
# settings / config file
# --------------------------------------------------------------------------- #
def ensure_directory(path: Path | str) -> Path:
    """Create *path* if needed and return it as a :class:`Path`."""
    resolved = Path(path).expanduser()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def default_voice_dir() -> Path:
    return ensure_directory(DEFAULT_VOICE_DIR)


def _coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "y", "on"}:
            return True
        if lowered in {"0", "false", "no", "n", "off", ""}:
            return False
    return default


@dataclass
class Settings:
    """User configuration persisted in ``translate_config.json``."""

    language: str = "en"
    domain: str = "com"
    voice_speed: str = "slow"
    output: str = "translate+voice"
    voice_path: Path = field(default_factory=default_voice_dir)
    voice_play: bool = False
    #: True when the stored voice path was unusable and had to be replaced.
    voice_path_fallback: bool = False

    # -- construction ------------------------------------------------------ #
    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, Any],
        language_dict: Optional[Mapping[str, str]] = None,
        domain_dict: Optional[Mapping[str, str]] = None,
    ) -> "Settings":
        language_dict = language_dict if language_dict is not None else load_utilities()[0]
        domain_dict = domain_dict if domain_dict is not None else load_utilities()[1]

        settings = cls()

        language = str(data.get("Language", settings.language)).strip()
        if language in language_dict:
            settings.language = language
        else:
            logger.warning("unknown Language %r, using %r", language, settings.language)

        domain = str(data.get("Domain", settings.domain)).strip().lower().lstrip(".")
        if domain in domain_dict:
            settings.domain = domain
        else:
            logger.warning("unknown Domain %r, using %r", domain, settings.domain)

        speed = str(data.get("VoiceSpeed", settings.voice_speed)).strip().lower()
        if speed in VOICE_SPEED_CHOICES:
            settings.voice_speed = speed
        else:
            logger.warning("unknown VoiceSpeed %r, using %r", speed, settings.voice_speed)

        output = str(data.get("Output", settings.output)).strip().lower()
        if output in OUTPUT_CHOICES:
            settings.output = output
        else:
            logger.warning("unknown Output %r, using %r", output, settings.output)

        settings.voice_play = _coerce_bool(data.get("VoicePlay", settings.voice_play), settings.voice_play)

        raw_path = str(data.get("VoicePath", "") or "").strip()
        if raw_path and Path(raw_path).expanduser().is_dir():
            settings.voice_path = Path(raw_path).expanduser()
        else:
            if raw_path:
                logger.warning("voice path %r does not exist, using %s", raw_path, DEFAULT_VOICE_DIR)
            settings.voice_path = default_voice_dir()
            settings.voice_path_fallback = bool(raw_path)

        return settings

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = Path(path) if path is not None else CONFIG_JSON
        if not path.exists():
            logger.info("no config file yet, using defaults (%s)", path.name)
            return cls(voice_path=default_voice_dir())
        try:
            with path.open(encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("cannot read %s (%s); using defaults", path.name, exc)
            return cls(voice_path=default_voice_dir())
        if not isinstance(payload, dict):
            logger.warning("%s is not a JSON object; using defaults", path.name)
            return cls(voice_path=default_voice_dir())
        return cls.from_mapping(payload)

    # -- serialisation ----------------------------------------------------- #
    def to_mapping(self) -> Dict[str, Any]:
        return {
            "Language": self.language,
            "Domain": self.domain,
            "VoiceSpeed": self.voice_speed,
            "Output": self.output,
            "VoicePath": self.voice_path.as_posix() + "/",
            "VoicePlay": self.voice_play,
        }

    def save(self, path: Path | None = None) -> Path:
        """Write the settings atomically so a crash cannot corrupt the file."""
        path = Path(path) if path is not None else CONFIG_JSON
        ensure_directory(path.parent)
        payload = json.dumps(self.to_mapping(), indent=2, ensure_ascii=False)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, path)
        return path

    # -- presentation ------------------------------------------------------ #
    def facts(self) -> List[str]:
        language_dict, domain_dict, _ = load_utilities()
        return [
            f"\U0001F30E Language : {self.language} ({language_dict.get(self.language, '?')})",
            f"\U0001F310 Domain : {self.domain} ({domain_dict.get(self.domain, '?')})",
            f"\U0001F5E3 VoiceSpeed : {self.voice_speed}",
            f"\U0001F4E3 Output : {self.output}",
            f"\U0001F4E3 VoicePath : {self.voice_path.as_posix()}/",
            f"\U0001F4E3 VoicePlay : {'Yes' if self.voice_play else 'No'}",
        ]

    def facts_to_str(self) -> str:
        return "\n".join(self.facts()).join(["\n", "\n"])

    @property
    def slow(self) -> bool:
        """``gTTS`` expects a real boolean, never the raw setting string."""
        return self.voice_speed == "slow"


# --------------------------------------------------------------------------- #
# translation
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Translation:
    text: str
    source_language: str
    target_language: str


def language_label(code: str) -> str:
    language_dict = load_utilities()[0]
    return language_dict.get(code, code)


def _candidate_hosts(domain: str) -> List[str]:
    """Preferred per-TLD host first (if it ever worked), then the safe host."""
    hosts: List[str] = []
    domain = (domain or "com").strip().lower().lstrip(".")
    preferred = f"translate.google.{domain}"
    with _host_lock:
        preferred_ok = _host_health.get(preferred, True)
    if preferred_ok:
        hosts.append(preferred)
    hosts.append(FALLBACK_TRANSLATE_HOST)
    return hosts


def _mark_host(host: str, healthy: bool) -> None:
    with _host_lock:
        _host_health[host] = healthy


def _parse_translate_payload(payload: Any) -> Translation:
    if not isinstance(payload, list) or not payload or not isinstance(payload[0], list):
        raise ValueError("unexpected translation payload")

    chunks: List[str] = []
    for segment in payload[0]:
        if isinstance(segment, list) and segment and isinstance(segment[0], str):
            chunks.append(segment[0])
    text = "".join(chunks).strip()

    source = "auto"
    if len(payload) > 2 and isinstance(payload[2], str) and payload[2]:
        source = payload[2]

    return Translation(text=text, source_language=source, target_language="")


def _translate_via_http(text: str, dest: str, host: str) -> Translation:
    import requests  # imported lazily so the GUI can start without it

    response = requests.get(
        f"https://{host}/translate_a/single",
        params={"client": "gtx", "sl": "auto", "tl": dest, "dt": "t", "q": text},
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    result = _parse_translate_payload(response.json())
    return Translation(result.text, result.source_language, dest)


def _translate_via_googletrans(text: str, dest: str, host: str) -> Translation:
    """Translate via ``googletrans``, tolerant of both its sync and async API.

    The PyPI ``googletrans==4.0.0rc1`` release is synchronous (ssut fork) while
    newer ``4.0.x`` builds are async-only; we detect which one is installed so a
    single image works either way.
    """
    import inspect

    from googletrans import Translator  # optional dependency

    async def _run_async() -> Any:
        translator = Translator(service_urls=[host], raise_exception=True)
        try:
            return await translator.translate(text, dest=dest)
        finally:
            closer = getattr(translator, "close", None)
            if callable(closer):
                close_result = closer()
                if asyncio.iscoroutine(close_result):
                    await close_result

    if inspect.iscoroutinefunction(Translator.translate):
        raw = run_coroutine(_run_async())
    else:  # sync ssut variant
        translator = Translator(service_urls=[host], raise_exception=True)
        try:
            raw = translator.translate(text, dest=dest)
        finally:
            closer = getattr(translator, "close", None)
            if callable(closer):
                closer()
    translated = getattr(raw, "text", None) or ""
    source = getattr(raw, "src", "auto") or "auto"
    target = getattr(raw, "dest", dest) or dest
    return Translation(str(translated).strip(), str(source), str(target))


def run_coroutine(coro: Any) -> Any:
    """Run *coro* to completion even when the caller already owns an event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    outcome: Dict[str, Any] = {}

    def _worker() -> None:
        try:
            outcome["value"] = asyncio.run(coro)
        except BaseException as exc:  # noqa: BLE001 - re-raised in the caller
            outcome["error"] = exc

    thread = threading.Thread(target=_worker, name="translate-async", daemon=True)
    thread.start()
    thread.join()
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("value")


def translate_text(
    text: str,
    dest: str,
    domain: str = "com",
    *,
    allow_googletrans: bool = True,
) -> Translation:
    """Translate *text* into *dest*.

    Tries the configured per-TLD host first (cached), then the neutral host, then
    ``googletrans`` as a last resort.  Raises :class:`RuntimeError` when every
    strategy fails so callers can show a meaningful message.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("nothing to translate")
    dest = (dest or "en").strip()
    if not dest:
        raise ValueError("missing target language")

    errors: List[str] = []
    for host in _candidate_hosts(domain):
        try:
            result = _translate_via_http(cleaned, dest, host)
        except Exception as exc:  # noqa: BLE001 - try the next strategy
            _mark_host(host, False)
            errors.append(f"{host}: {type(exc).__name__}: {exc}")
            logger.debug("http translate failed on %s: %s", host, exc)
            continue
        _mark_host(host, True)
        if not result.text:
            errors.append(f"{host}: empty translation")
            continue
        return Translation(result.text, result.source_language, result.target_language or dest)

    if allow_googletrans:
        for host in _candidate_hosts(domain):
            try:
                result = _translate_via_googletrans(cleaned, dest, host)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"googletrans@{host}: {type(exc).__name__}: {exc}")
                continue
            if result.text:
                return Translation(result.text, result.source_language, result.target_language or dest)

    raise RuntimeError("translation failed -> " + " | ".join(errors or ["unknown error"]))


async def translate_text_async(text: str, dest: str, domain: str = "com") -> Translation:
    """Async wrapper for the Telegram bot (keeps its event loop responsive)."""
    return await asyncio.to_thread(translate_text, text, dest, domain)


def resolve_source_language(source: str, fallback: str) -> str:
    """Map Google's auto-detected code onto a TTS-capable language code."""
    _, _, trans_dict = load_utilities()
    candidate = (source or "").strip().lower()
    if candidate in trans_dict:
        return candidate
    return fallback


# --------------------------------------------------------------------------- #
# text to speech
# --------------------------------------------------------------------------- #
def voice_filename(prefix: str = "speech") -> str:
    stamp = str(datetime.now().timestamp()).replace(".", "-")
    return f"{prefix}_{stamp}.mp3"


def synthesize_voice(
    text: str,
    language: str,
    domain: str = "com",
    slow: bool = False,
    output_dir: Path | str | None = None,
) -> Path:
    """Render *text* to an mp3 file and return its path."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("nothing to synthesize")

    from gtts import gTTS  # lazy import: the GUI must open without gTTS

    directory = ensure_directory(Path(output_dir) if output_dir else default_voice_dir())
    target = directory / voice_filename()
    tts = gTTS(cleaned, tld=domain or "com", lang=language or "en", slow=bool(slow))
    tts.save(str(target))
    return target


def play_audio(path: Path | str) -> bool:
    """Play *path* with VLC when available; never raise."""
    try:
        from vlc import MediaPlayer
    except Exception as exc:  # noqa: BLE001 - optional dependency
        logger.warning("audio playback unavailable: %s", exc)
        return False

    try:
        player = MediaPlayer(str(path))
        player.play()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("audio playback failed: %s", exc)
        return False


def copy_to_clipboard(text: str) -> bool:
    """Copy *text* to the clipboard when pyperclip is usable; never raise."""
    try:
        import pyperclip
    except Exception as exc:  # noqa: BLE001 - optional dependency
        logger.warning("clipboard unavailable: %s", exc)
        return False

    try:
        pyperclip.copy(str(text))
        return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("clipboard copy failed: %s", exc)
        return False


# --------------------------------------------------------------------------- #
# misc helpers
# --------------------------------------------------------------------------- #
def clear_console() -> None:
    """Clear the terminal on Windows and POSIX alike."""
    os.system("cls" if os.name == "nt" else "clear")


def chunk_list(items: Sequence[Any], size: int) -> List[List[Any]]:
    """Split *items* into lists of at most *size* elements."""
    if size < 1:
        raise ValueError("size must be >= 1")
    return [list(items[index:index + size]) for index in range(0, len(items), size)]


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        level=level,
    )


__all__ = [
    "BASE_DIR",
    "CONFIG_JSON",
    "DEFAULT_SETTINGS",
    "DEFAULT_VOICE_DIR",
    "OUTPUT_CHOICES",
    "Settings",
    "Translation",
    "UTILITIES_JSON",
    "VOICE_SPEED_CHOICES",
    "build_pattern",
    "chunk_list",
    "clear_console",
    "copy_to_clipboard",
    "default_voice_dir",
    "ensure_directory",
    "language_label",
    "load_utilities",
    "play_audio",
    "reload_utilities",
    "resolve_source_language",
    "run_coroutine",
    "setup_logging",
    "synthesize_voice",
    "translate_text",
    "translate_text_async",
]


if __name__ == "__main__":  # pragma: no cover - manual smoke test
    setup_logging()
    languages, domains, translations = load_utilities()
    print(f"languages={len(languages)} domains={len(domains)} translations={len(translations)}")
    if len(sys.argv) > 2:
        result = translate_text(sys.argv[2], sys.argv[1])
        print(result)

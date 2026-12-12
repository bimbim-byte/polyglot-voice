"""Tkinter GUI for translation and text-to-speech.

Runs all network/TTS work in background threads so the UI never freezes.
All business logic is delegated to :mod:`translator_core`.
"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import translator_core as core


class TranslateGUI:
    """Main application window."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Translator")
        self.root.geometry("720x600")
        self.root.configure(bg="#f0f0f0")

        self.settings = core.Settings.load()
        self.current_translation = ""
        self._worker: threading.Thread | None = None

        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass

        self._build_ui()
        self._load_settings()

    # ------------------------------------------------------------------ #
    # UI construction
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(main_frame, text="Translator", font=("Segoe UI", 16, "bold"))
        title.pack(pady=(0, 15))

        settings_frame = ttk.LabelFrame(main_frame, text="Pengaturan", padding="10")
        settings_frame.pack(fill=tk.X, pady=(0, 15))

        # Language
        ttk.Label(settings_frame, text="Bahasa:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=5)
        self.lang_var = tk.StringVar()
        self.lang_combo = ttk.Combobox(settings_frame, textvariable=self.lang_var, state="readonly", width=35)
        languages, _, _ = core.load_utilities()
        self.lang_combo["values"] = [f"{k} - {v}" for k, v in languages.items()]
        self.lang_combo.grid(row=0, column=1, sticky=tk.W, padx=5, pady=5)

        # Domain
        ttk.Label(settings_frame, text="Domain:").grid(row=1, column=0, sticky=tk.W, padx=5, pady=5)
        self.domain_var = tk.StringVar()
        self.domain_combo = ttk.Combobox(settings_frame, textvariable=self.domain_var, state="readonly", width=35)
        _, domains, _ = core.load_utilities()
        self.domain_combo["values"] = [f"{k} - {v}" for k, v in domains.items()]
        self.domain_combo.grid(row=1, column=1, sticky=tk.W, padx=5, pady=5)

        # Voice speed
        ttk.Label(settings_frame, text="Kecepatan:").grid(row=2, column=0, sticky=tk.W, padx=5, pady=5)
        self.voice_speed_var = tk.StringVar()
        self.voice_speed_combo = ttk.Combobox(
            settings_frame, textvariable=self.voice_speed_var, state="readonly", width=35
        )
        self.voice_speed_combo["values"] = ["fast - Fast", "slow - Slow"]
        self.voice_speed_combo.grid(row=2, column=1, sticky=tk.W, padx=5, pady=5)

        # Output
        ttk.Label(settings_frame, text="Output:").grid(row=3, column=0, sticky=tk.W, padx=5, pady=5)
        self.output_var = tk.StringVar()
        self.output_combo = ttk.Combobox(
            settings_frame, textvariable=self.output_var, state="readonly", width=35
        )
        self.output_combo["values"] = [
            "translate - Terjemah",
            "voice - Suara",
            "translate+voice - Terjemah + Suara",
        ]
        self.output_combo.grid(row=3, column=1, sticky=tk.W, padx=5, pady=5)

        # Voice play checkbox
        self.voice_play_var = tk.BooleanVar()
        ttk.Checkbutton(
            settings_frame, text="Mainkan Suara Otomatis", variable=self.voice_play_var
        ).grid(row=4, column=0, columnspan=2, sticky=tk.W, padx=5, pady=5)

        # Buttons
        btn_frame = ttk.Frame(settings_frame)
        btn_frame.grid(row=5, column=0, columnspan=2, pady=10)
        ttk.Button(btn_frame, text="Simpan Pengaturan", command=self._save_settings).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Pilih Folder Suara", command=self._choose_voice_path).pack(side=tk.LEFT, padx=5)

        # Input
        input_frame = ttk.LabelFrame(main_frame, text="Input Teks", padding="10")
        input_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))
        self.text_input = tk.Text(input_frame, height=6, wrap=tk.WORD, font=("Segoe UI", 10))
        self.text_input.pack(fill=tk.BOTH, expand=True)

        btn_input_frame = ttk.Frame(input_frame)
        btn_input_frame.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(btn_input_frame, text="Terjemahkan", command=self._on_translate).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_input_frame, text="Suara", command=self._on_speak).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_input_frame, text="Salin Hasil", command=self._copy_result).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_input_frame, text="Bersihkan", command=self._clear).pack(side=tk.LEFT, padx=5)

        # Output
        output_frame = ttk.LabelFrame(main_frame, text="Hasil", padding="10")
        output_frame.pack(fill=tk.BOTH, expand=True)
        self.text_output = tk.Text(output_frame, height=6, wrap=tk.WORD, font=("Segoe UI", 10), state=tk.DISABLED)
        self.text_output.pack(fill=tk.BOTH, expand=True)

        # Status bar
        self.status_var = tk.StringVar(value="Siap")
        ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W).pack(
            side=tk.BOTTOM, fill=tk.X
        )

    # ------------------------------------------------------------------ #
    # settings <-> UI
    # ------------------------------------------------------------------ #
    def _load_settings(self) -> None:
        languages, domains, _ = core.load_utilities()

        for key, value in languages.items():
            if key == self.settings.language:
                self.lang_combo.set(f"{key} - {value}")
                break

        for key, value in domains.items():
            if key == self.settings.domain:
                self.domain_combo.set(f"{key} - {value}")
                break

        speed = self.settings.voice_speed
        self.voice_speed_combo.set(f"{speed} - {'Fast' if speed == 'fast' else 'Slow'}")

        output = self.settings.output
        labels = {
            "translate": "Terjemah",
            "voice": "Suara",
            "translate+voice": "Terjemah + Suara",
        }
        self.output_combo.set(f"{output} - {labels.get(output, output)}")

        self.voice_play_var.set(self.settings.voice_play)

    def _read_ui_settings(self) -> None:
        """Sync UI combo boxes back into the Settings object."""
        self.settings.language = self.lang_combo.get().split(" - ")[0] if self.lang_combo.get() else "en"
        self.settings.domain = self.domain_combo.get().split(" - ")[0] if self.domain_combo.get() else "com"
        self.settings.voice_speed = self.voice_speed_combo.get().split(" - ")[0] if self.voice_speed_combo.get() else "slow"
        self.settings.output = self.output_combo.get().split(" - ")[0] if self.output_combo.get() else "translate+voice"
        self.settings.voice_play = bool(self.voice_play_var.get())

    def _save_settings(self) -> None:
        self._read_ui_settings()
        self.settings.save()
        messagebox.showinfo("Berhasil", "Pengaturan disimpan.")

    def _choose_voice_path(self) -> None:
        path = filedialog.askdirectory(title="Pilih Folder Simpan Suara")
        if not path:
            return
        self.settings.voice_path = Path(path.replace("\\", "/").rstrip("/"))
        self.settings.save()
        messagebox.showinfo("Berhasil", f"Folder suara: {path}")

    # ------------------------------------------------------------------ #
    # threaded helpers
    # ------------------------------------------------------------------ #
    def _run_async(self, task, label: str) -> None:
        """Run *task* in a background thread, updating the status bar."""

        if self._worker and self._worker.is_alive():
            messagebox.showwarning("Sibuk", "Tunggu proses sebelumnya selesai.")
            return

        self.status_var.set(f"Memproses: {label}...")

        def _wrapper() -> None:
            try:
                task()
            except Exception as exc:  # noqa: BLE001
                self.root.after(0, lambda: messagebox.showerror("Error", str(exc)))
                self.root.after(0, lambda: self.status_var.set(f"Error: {exc}"))
            else:
                self.root.after(0, lambda: self.status_var.set("Siap"))

        self._worker = threading.Thread(target=_wrapper, daemon=True)
        self._worker.start()

    # ------------------------------------------------------------------ #
    # actions
    # ------------------------------------------------------------------ #
    def _on_translate(self) -> None:
        text = self.text_input.get("1.0", tk.END).strip()
        if not text:
            messagebox.showwarning("Peringatan", "Masukkan teks terlebih dahulu.")
            return

        self._read_ui_settings()

        def _task() -> None:
            result = core.translate_text(text, self.settings.language, self.settings.domain)
            self.current_translation = result.text

            def _update() -> None:
                self.text_output.config(state=tk.NORMAL)
                self.text_output.delete("1.0", tk.END)
                self.text_output.insert(tk.END, result.text)
                self.text_output.config(state=tk.DISABLED)
                self.status_var.set(f"Terjemahan: {result.source_language} -> {result.target_language}")

            self.root.after(0, _update)

            output = self.settings.output
            if output in {"voice", "translate+voice"}:
                lang = result.target_language if output == "translate+voice" else result.source_language
                lang = core.resolve_source_language(lang, self.settings.language)
                self._synthesize(result.text, lang)

        self._run_async(_task, "terjemahan")

    def _on_speak(self) -> None:
        text = self.current_translation or self.text_output.get("1.0", tk.END).strip()
        if not text:
            messagebox.showwarning("Peringatan", "Tidak ada teks untuk diucapkan.")
            return

        self._read_ui_settings()
        lang = self.settings.language

        def _task() -> None:
            self._synthesize(text, lang)

        self._run_async(_task, "suara")

    def _synthesize(self, text: str, lang: str) -> None:
        """Render *text* to an mp3 and optionally play it (called in worker thread)."""
        audio = core.synthesize_voice(
            text, lang, self.settings.domain, self.settings.slow, self.settings.voice_path
        )
        core.copy_to_clipboard(str(audio))

        def _update() -> None:
            self.status_var.set(f"Suara disimpan: {audio}")

        self.root.after(0, _update)

        if self.settings.voice_play:
            core.play_audio(audio)

    def _copy_result(self) -> None:
        result = self.text_output.get("1.0", tk.END).strip()
        if result:
            core.copy_to_clipboard(result)
            self.status_var.set("Hasil disalin ke clipboard.")
        else:
            messagebox.showwarning("Peringatan", "Tidak ada hasil untuk disalin.")

    def _clear(self) -> None:
        self.text_input.delete("1.0", tk.END)
        self.text_output.config(state=tk.NORMAL)
        self.text_output.delete("1.0", tk.END)
        self.text_output.config(state=tk.DISABLED)
        self.current_translation = ""
        self.status_var.set("Dibersihkan.")


def main() -> None:
    root = tk.Tk()
    TranslateGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()

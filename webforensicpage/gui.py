"""Interfaccia grafica minimale (Tkinter) per l'uso senza terminale.

Pensata per l'eseguibile Windows: doppio clic, si incolla l'URL, si sceglie la
cartella di destinazione e si avvia. L'acquisizione gira in un thread separato
perche' la finestra resti reattiva e il log scorra durante il lavoro.
"""
from __future__ import annotations

import queue
import sys
import threading
import traceback
from pathlib import Path

from . import __version__
from . import tsa as tsa_module
from .pipeline import acquire
from .verify import format_report, verify_package

WINDOW_TITLE = f"WebForensicPage {__version__} - acquisizione forense di pagine web"


def run() -> None:  # pragma: no cover - interfaccia interattiva
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        print("Tkinter non disponibile in questo ambiente.", file=sys.stderr)
        raise SystemExit(1)

    root = tk.Tk()
    root.title(WINDOW_TITLE)
    root.geometry("860x640")
    root.minsize(760, 560)

    messages: queue.Queue[str] = queue.Queue()
    running = threading.Event()

    form = ttk.Frame(root, padding=12)
    form.pack(fill="x")
    for column in (1,):
        form.columnconfigure(column, weight=1)

    url_var = tk.StringVar()
    out_var = tk.StringVar(value=str(Path.home() / "Acquisizioni"))
    operator_var = tk.StringVar()
    case_var = tk.StringVar()
    channel_var = tk.StringVar(value="msedge" if sys.platform == "win32" else "")
    tsa_vars = {name: tk.BooleanVar(value=name in tsa_module.DEFAULT_TSA)
                for name in tsa_module.PUBLIC_TSA}
    custom_tsa_var = tk.StringVar()
    render_var = tk.BooleanVar(value=True)
    warc_var = tk.BooleanVar(value=True)
    video_var = tk.BooleanVar(value=False)
    ots_var = tk.BooleanVar(value=False)

    def row(index: int, label: str, widget) -> None:
        ttk.Label(form, text=label).grid(row=index, column=0, sticky="w", pady=3, padx=(0, 8))
        widget.grid(row=index, column=1, sticky="ew", pady=3)

    row(0, "URL da acquisire", ttk.Entry(form, textvariable=url_var))

    destination = ttk.Frame(form)
    destination.columnconfigure(0, weight=1)
    ttk.Entry(destination, textvariable=out_var).grid(row=0, column=0, sticky="ew")
    ttk.Button(destination, text="Sfoglia...",
               command=lambda: _choose_dir(filedialog, out_var)).grid(row=0, column=1, padx=(6, 0))
    row(1, "Cartella di destinazione", destination)

    row(2, "Operatore", ttk.Entry(form, textvariable=operator_var))
    row(3, "Riferimento pratica", ttk.Entry(form, textvariable=case_var))

    channel_box = ttk.Combobox(form, textvariable=channel_var, state="readonly",
                               values=("msedge", "chrome", ""))
    row(4, "Motore browser", channel_box)
    ttk.Label(form, text="msedge/chrome usano il browser installato; "
                         "vuoto usa il Chromium isolato di Playwright",
              foreground="#666").grid(row=5, column=1, sticky="w")

    options = ttk.LabelFrame(root, text="Opzioni di acquisizione", padding=10)
    options.pack(fill="x", padx=12, pady=(6, 0))
    ttk.Checkbutton(options, text="Apri nel browser (DOM, screenshot, PDF, risorse)",
                    variable=render_var).grid(row=0, column=0, sticky="w", padx=4)
    ttk.Checkbutton(options, text="Archivio WARC", variable=warc_var).grid(
        row=0, column=1, sticky="w", padx=4)
    ttk.Checkbutton(options, text="Video della sessione", variable=video_var).grid(
        row=0, column=2, sticky="w", padx=4)
    ttk.Checkbutton(options, text="Ancoraggio Bitcoin (OpenTimestamps)",
                    variable=ots_var).grid(row=0, column=3, sticky="w", padx=4)

    authorities = ttk.LabelFrame(root, text="Autorita' di marcatura temporale", padding=10)
    authorities.pack(fill="x", padx=12, pady=(6, 0))
    for index, (name, variable) in enumerate(tsa_vars.items()):
        ttk.Checkbutton(authorities, text=name, variable=variable).grid(
            row=index // 4, column=index % 4, sticky="w", padx=4)
    custom_row = ttk.Frame(authorities)
    custom_row.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(6, 0))
    custom_row.columnconfigure(1, weight=1)
    ttk.Label(custom_row, text="TSA personalizzata (URL del tuo QTSP)").grid(
        row=0, column=0, sticky="w", padx=(0, 8))
    ttk.Entry(custom_row, textvariable=custom_tsa_var).grid(row=0, column=1, sticky="ew")

    actions = ttk.Frame(root, padding=(12, 10))
    actions.pack(fill="x")
    start_button = ttk.Button(actions, text="Acquisisci")
    start_button.pack(side="left")
    verify_button = ttk.Button(actions, text="Verifica un pacchetto...")
    verify_button.pack(side="left", padx=8)
    status_var = tk.StringVar(value="Pronto.")
    ttk.Label(actions, textvariable=status_var, foreground="#444").pack(side="left", padx=12)

    log = tk.Text(root, height=18, wrap="word", font=("Consolas", 9))
    log.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    log.insert("end", "WebForensicPage pronto. Incolla un URL e premi Acquisisci.\n")
    log.configure(state="disabled")

    def emit(message: str) -> None:
        messages.put(message)

    def drain() -> None:
        while True:
            try:
                message = messages.get_nowait()
            except queue.Empty:
                break
            log.configure(state="normal")
            log.insert("end", message + "\n")
            log.see("end")
            log.configure(state="disabled")
        root.after(150, drain)

    def worker() -> None:
        try:
            names = [name for name, var in tsa_vars.items() if var.get()]
            custom = {}
            custom_url = custom_tsa_var.get().strip()
            if custom_url:
                key = custom_url.split("//")[-1].split("/")[0]
                custom[key] = custom_url
                names.append(key)
            summary = acquire(
                url_var.get().strip(), Path(out_var.get()),
                operator=operator_var.get().strip() or None,
                case_reference=case_var.get().strip() or None,
                tsa_names=names, custom_tsa=custom or None,
                use_opentimestamps=ots_var.get(), render=render_var.get(),
                browser_channel=channel_var.get() or None,
                record_video=video_var.get(), make_warc=warc_var.get(),
                progress=emit,
            )
            valid = [t for t in summary["timestamps"] if t.get("ok")]
            emit("")
            emit(f"Completata in {summary['duration_seconds']} s - "
                 f"{summary['files']} file, {len(valid)} marche valide")
            emit(f"Pacchetto: {summary['case_dir']}")
            if valid:
                emit(f"Data certa: {min(t['gen_time'] for t in valid)}")
            status_var.set("Acquisizione completata.")
        except Exception:  # noqa: BLE001 - l'errore va mostrato all'operatore
            emit("ERRORE DURANTE L'ACQUISIZIONE")
            emit(traceback.format_exc())
            status_var.set("Errore: vedi il log.")
        finally:
            running.clear()
            start_button.configure(state="normal")

    def start() -> None:
        if running.is_set():
            return
        if not url_var.get().strip().startswith(("http://", "https://")):
            messagebox.showerror("URL non valido",
                                 "Inserisci un URL che inizi con http:// o https://")
            return
        running.set()
        start_button.configure(state="disabled")
        status_var.set("Acquisizione in corso...")
        threading.Thread(target=worker, daemon=True).start()

    def do_verify() -> None:
        package = filedialog.askdirectory(title="Seleziona la cartella del pacchetto")
        if not package:
            return
        emit("")
        emit(f"Verifica di {package} ...")
        try:
            emit(format_report(verify_package(Path(package))))
        except Exception:  # noqa: BLE001
            emit(traceback.format_exc())

    start_button.configure(command=start)
    verify_button.configure(command=do_verify)
    root.after(150, drain)
    root.mainloop()


def _choose_dir(filedialog, variable) -> None:  # pragma: no cover
    chosen = filedialog.askdirectory(title="Cartella di destinazione")
    if chosen:
        variable.set(chosen)


if __name__ == "__main__":  # pragma: no cover
    run()

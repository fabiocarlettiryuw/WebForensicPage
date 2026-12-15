"""Interfaccia a riga di comando di WebForensicPage."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from . import monitor as monitor_module
from . import ots as ots_module
from . import profiles as profiles_module
from . import report as report_module
from . import tsa as tsa_module
from .pipeline import acquire
from .verify import format_report, verify_package

EPILOGO = """esempi:
  webforensicpage capture https://esempio.it/pagina.php -o ./acquisizioni
  webforensicpage capture https://esempio.it -o . --tsa digicert --tsa sectigo --ots
  webforensicpage capture https://esempio.it --tsa https://tsa.miodominio.it --tsa-user utente
  webforensicpage verify ./acquisizioni/20261215T173000Z_esempio.it --ca-file radice.pem
  webforensicpage login https://web.whatsapp.com --profilo cliente-rossi
  webforensicpage capture https://web.whatsapp.com --profilo cliente-rossi
  webforensicpage monitor https://esempio.it -o ./sorveglianza --interval 1h
  webforensicpage inspect ./acquisizioni/.../timestamps/digicert.tsr
"""


def _durata(valore: str) -> int:
    """Converte 30m, 2h, 1d in secondi; un numero nudo e' gia' in secondi."""
    valore = valore.strip().lower()
    moltiplicatori = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    if valore and valore[-1] in moltiplicatori:
        return int(float(valore[:-1]) * moltiplicatori[valore[-1]])
    return int(valore)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="webforensicpage",
        description="Acquisizione forense di pagine web con impronta crittografica "
                    "e marca temporale verificabile.",
        epilog=EPILOGO,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version",
                        version=f"WebForensicPage {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # -- capture ----------------------------------------------------------- #
    capture_parser = subparsers.add_parser(
        "capture", help="acquisisce una pagina web e sigilla il pacchetto")
    capture_parser.add_argument("url", help="URL da acquisire (http o https)")
    capture_parser.add_argument("-o", "--output", default=".",
                                help="cartella in cui creare il pacchetto (default: .)")
    capture_parser.add_argument("--operator", help="nome dell'operatore che acquisisce")
    capture_parser.add_argument("--case", dest="case_reference",
                                help="riferimento della pratica o del fascicolo")
    capture_parser.add_argument("--notes", help="annotazioni libere sull'acquisizione")
    capture_parser.add_argument(
        "--tsa", action="append", metavar="NOME|URL",
        help=f"TSA da interpellare, ripetibile. Nomi noti: "
             f"{', '.join(tsa_module.PUBLIC_TSA)}. Default: "
             f"{', '.join(tsa_module.DEFAULT_TSA)}")
    capture_parser.add_argument("--tsa-user", help="utenza per TSA autenticata (QTSP)")
    capture_parser.add_argument("--tsa-password", help="password per TSA autenticata")
    capture_parser.add_argument("--no-tsa", action="store_true",
                                help="non richiedere alcuna marca temporale")
    capture_parser.add_argument("--ots", action="store_true",
                                help="ancora il manifesto su Bitcoin via OpenTimestamps")
    capture_parser.add_argument("--no-render", action="store_true",
                                help="non aprire il browser, solo risposta HTTP grezza")
    capture_parser.add_argument(
        "--browser-channel", default=None, metavar="CANALE",
        help="canale del browser: 'msedge' o 'chrome' per usare quello installato "
             "nel sistema (consigliato su Windows 11), vuoto per il Chromium di Playwright")
    capture_parser.add_argument("--profilo", metavar="NOME",
                                help="profilo di browser autenticato da riusare, "
                                     "creato con il comando login")
    capture_parser.add_argument("--video", action="store_true",
                                help="registra un video della sessione di navigazione")
    capture_parser.add_argument("--traceroute", action="store_true",
                                help="esegue anche un traceroute verso l'host")
    capture_parser.add_argument("--no-warc", action="store_true",
                                help="non generare l'archivio WARC")
    capture_parser.add_argument("--no-report", action="store_true",
                                help="non generare la relazione tecnica")
    capture_parser.add_argument("--viewport", default="1440x900",
                                help="dimensione della finestra, es. 1920x1080")
    capture_parser.add_argument("--wait", type=int, default=2500, metavar="MS",
                                help="attesa aggiuntiva dopo il caricamento (ms)")
    capture_parser.add_argument("--json", action="store_true",
                                help="stampa il riepilogo in formato JSON")

    # -- verify ------------------------------------------------------------ #
    verify_parser = subparsers.add_parser(
        "verify", help="verifica l'integrita' e la data certa di un pacchetto")
    verify_parser.add_argument("package", help="cartella del pacchetto da verificare")
    verify_parser.add_argument("--ca-file", type=Path,
                               help="certificato radice della TSA, per la catena di fiducia")
    verify_parser.add_argument("--ots", action="store_true",
                               help="verifica anche le prove OpenTimestamps")
    verify_parser.add_argument("--json", action="store_true",
                               help="stampa l'esito in formato JSON")

    # -- monitor ----------------------------------------------------------- #
    monitor_parser = subparsers.add_parser(
        "monitor", help="riacquisisce la pagina a intervalli e segnala le variazioni")
    monitor_parser.add_argument("url", help="URL da sorvegliare")
    monitor_parser.add_argument("-o", "--output", default=".",
                                help="cartella del monitoraggio (default: .)")
    monitor_parser.add_argument("--interval", default="1h", metavar="DURATA",
                                help="intervallo fra i controlli: 30m, 1h, 6h, 1d "
                                     "(default: 1h)")
    monitor_parser.add_argument("--runs", type=int, metavar="N",
                                help="numero di controlli da eseguire; senza questa "
                                     "opzione prosegue fino a Ctrl+C")
    monitor_parser.add_argument("--stamp", choices=("sempre", "variazioni"),
                                default="sempre",
                                help="marca temporale a ogni controllo oppure solo "
                                     "quando il contenuto cambia (utile con TSA a consumo)")
    monitor_parser.add_argument("--operator", help="nome dell'operatore")
    monitor_parser.add_argument("--case", dest="case_reference",
                                help="riferimento della pratica")
    monitor_parser.add_argument("--tsa", action="append", metavar="NOME|URL",
                                help="TSA da interpellare, ripetibile")
    monitor_parser.add_argument("--tsa-user", help="utenza per TSA autenticata")
    monitor_parser.add_argument("--tsa-password", help="password per TSA autenticata")
    monitor_parser.add_argument("--no-render", action="store_true",
                                help="solo risposta HTTP, senza browser")
    monitor_parser.add_argument("--profilo", metavar="NOME",
                                help="profilo di browser autenticato da riusare")
    monitor_parser.add_argument("--browser-channel", default=None,
                                help="canale del browser: msedge, chrome o vuoto")
    monitor_parser.add_argument("--status", action="store_true",
                                help="mostra solo il riepilogo del monitoraggio ed esce")

    # -- login ------------------------------------------------------------- #
    login_parser = subparsers.add_parser(
        "login", help="apre il browser per autenticarsi e salva il profilo")
    login_parser.add_argument("url", help="pagina di accesso del servizio")
    login_parser.add_argument("--profilo", required=True, metavar="NOME",
                              help="nome del profilo da creare o aggiornare")
    login_parser.add_argument("--browser-channel", default=None,
                              help="canale del browser: msedge, chrome o vuoto")

    # -- profili ------------------------------------------------------------ #
    profili_parser = subparsers.add_parser(
        "profili", help="elenca o elimina i profili di browser salvati")
    profili_parser.add_argument("--elimina", metavar="NOME",
                                help="elimina il profilo indicato e i suoi cookie")

    # -- inspect ----------------------------------------------------------- #
    inspect_parser = subparsers.add_parser(
        "inspect", help="mostra il contenuto di un token RFC 3161")
    inspect_parser.add_argument("token", type=Path, help="file .tsr da esaminare")
    inspect_parser.add_argument("--digest", help="impronta attesa in esadecimale")
    inspect_parser.add_argument("--ca-file", type=Path, help="certificato radice della TSA")

    # -- report ------------------------------------------------------------ #
    report_parser = subparsers.add_parser(
        "report", help="rigenera la relazione tecnica di un pacchetto")
    report_parser.add_argument("package", help="cartella del pacchetto")
    report_parser.add_argument("--no-pdf", action="store_true", help="solo Markdown")

    # -- tsa-list ----------------------------------------------------------- #
    subparsers.add_parser("tsa-list", help="elenca le TSA pubbliche preconfigurate")

    # -- gui ---------------------------------------------------------------- #
    subparsers.add_parser("gui", help="avvia l'interfaccia grafica")

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "capture":
        return _cmd_capture(args)
    if args.command == "verify":
        return _cmd_verify(args)
    if args.command == "monitor":
        return _cmd_monitor(args)
    if args.command == "login":
        return _cmd_login(args)
    if args.command == "profili":
        return _cmd_profili(args)
    if args.command == "inspect":
        return _cmd_inspect(args)
    if args.command == "report":
        written = report_module.write_report(Path(args.package), pdf=not args.no_pdf)
        print("Relazione aggiornata: " + ", ".join(written.values()))
        return 0
    if args.command == "tsa-list":
        print("TSA pubbliche preconfigurate (nessuna qualificata eIDAS):\n")
        for name, url in tsa_module.PUBLIC_TSA.items():
            default = " [default]" if name in tsa_module.DEFAULT_TSA else ""
            print(f"  {name:12} {url}{default}")
        print("\nPer una marca qualificata usa l'endpoint del tuo QTSP:")
        print("  webforensicpage capture <url> --tsa https://tsa.qtsp.example/rfc3161 "
              "--tsa-user UTENTE --tsa-password SEGRETO")
        print("\nOpenTimestamps (ancoraggio su Bitcoin): "
              + ("disponibile" if ots_module.available() else "client 'ots' non installato"))
        return 0
    if args.command == "gui":
        from .gui import run

        run()
        return 0
    parser.error("comando non riconosciuto")
    return 2


def _cmd_capture(args) -> int:
    try:
        width, height = (int(value) for value in args.viewport.lower().split("x"))
    except ValueError:
        print("Formato di --viewport non valido, atteso LARGHEZZAxALTEZZA", file=sys.stderr)
        return 2

    auth = None
    if args.tsa_user:
        auth = (args.tsa_user, args.tsa_password or "")

    custom = {}
    names = []
    for item in (args.tsa or []):
        if "://" in item:
            key = item.split("//")[-1].split("/")[0]
            custom[key] = item
            names.append(key)
        else:
            names.append(item)
    if args.no_tsa:
        names = []
    elif not names:
        names = None  # usa i default

    try:
        summary = acquire(
            args.url, Path(args.output), operator=args.operator,
            case_reference=args.case_reference, notes=args.notes,
            tsa_names=names, custom_tsa=custom or None, tsa_auth=auth,
            use_opentimestamps=args.ots, render=not args.no_render,
            browser_channel=args.browser_channel, record_video=args.video,
            run_traceroute=args.traceroute, make_warc=not args.no_warc,
            make_report=not args.no_report, viewport=(width, height),
            extra_wait_ms=args.wait, profile=args.profilo,
            progress=lambda msg: print(msg, flush=True),
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nAcquisizione interrotta dall'operatore.", file=sys.stderr)
        return 130

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        valid = [t for t in summary["timestamps"] if t.get("ok")]
        print()
        print(f"Acquisizione completata in {summary['duration_seconds']} s")
        print(f"  pacchetto : {summary['case_dir']}")
        print(f"  file      : {summary['files']} ({summary['bytes']} byte)")
        print(f"  merkle    : {summary['merkle_root']}")
        print(f"  manifesto : {summary['manifest_digest']}")
        print(f"  marche    : {len(valid)} valide su {len(summary['timestamps'])}")
        if valid:
            print(f"  data certa: {min(t['gen_time'] for t in valid)}")
        print(f"\nVerifica con:  webforensicpage verify {summary['case_dir']}")
    return 0 if any(t.get("ok") for t in summary["timestamps"]) or args.no_tsa else 1


def _cmd_login(args) -> int:
    try:
        esito = profiles_module.interactive_login(
            args.profilo, args.url, browser_channel=args.browser_channel)
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print()
    print(f"Profilo {'creato' if esito['creato'] else 'aggiornato'}: {esito['profilo']}")
    print(f"  percorso   : {esito['percorso']}")
    print(f"  ultima URL : {esito['url_finale']}")
    print()
    print("  Il profilo contiene i cookie di sessione dell'utenza usata:")
    print("  conservalo come materiale riservato ed eliminalo a incarico concluso")
    print(f"  con 'webforensicpage profili --elimina {esito['profilo']}'.")
    print()
    print(f"Acquisisci con:  webforensicpage capture <url> --profilo {esito['profilo']}")
    return 0


def _cmd_profili(args) -> int:
    if args.elimina:
        if profiles_module.delete_profile(args.elimina):
            print(f"Profilo eliminato: {args.elimina}")
            return 0
        print(f"Profilo inesistente: {args.elimina}", file=sys.stderr)
        return 1
    profili = profiles_module.list_profiles()
    if not profili:
        print(f"Nessun profilo salvato in {profiles_module.profile_root()}")
        print("Creane uno con: webforensicpage login <url> --profilo <nome>")
        return 0
    print(f"Profili in {profiles_module.profile_root()}:\n")
    for profilo in profili:
        print(f"  {profilo['nome']:24} ultimo uso {profilo['ultimo_uso']}  "
              f"{profilo['byte'] / 1_048_576:.1f} MB")
    return 0


def _cmd_monitor(args) -> int:
    root = Path(args.output)
    if args.status:
        print(monitor_module.summarize(root))
        return 0

    auth = (args.tsa_user, args.tsa_password or "") if args.tsa_user else None
    custom, names = {}, []
    for item in (args.tsa or []):
        if "://" in item:
            key = item.split("//")[-1].split("/")[0]
            custom[key] = item
            names.append(key)
        else:
            names.append(item)

    try:
        interval = _durata(args.interval)
    except ValueError:
        print("Formato di --interval non valido: usa 30m, 1h, 6h, 1d", file=sys.stderr)
        return 2

    state = monitor_module.monitor(
        args.url, root, interval_seconds=interval, runs=args.runs, stamp=args.stamp,
        progress=lambda message: print(message, flush=True),
        tsa_names=names or None, custom_tsa=custom or None, tsa_auth=auth,
        operator=args.operator, case_reference=args.case_reference,
        render=not args.no_render, browser_channel=args.browser_channel,
    )
    print()
    print(monitor_module.summarize(root))
    return 0 if state.get("checks") else 1


def _cmd_verify(args) -> int:
    outcome = verify_package(Path(args.package), ca_file=args.ca_file,
                             check_opentimestamps=args.ots)
    if args.json:
        print(json.dumps(outcome, indent=2, ensure_ascii=False, default=str))
    else:
        print(format_report(outcome))
    return 0 if outcome["verdict"] == "INTEGRO" else 1


def _cmd_inspect(args) -> int:
    expected = bytes.fromhex(args.digest) if args.digest else None
    outcome = tsa_module.verify_token(Path(args.token).read_bytes(),
                                      expected_digest=expected, ca_file=args.ca_file)
    print(json.dumps(outcome, indent=2, ensure_ascii=False, default=str))
    return 0 if outcome["ok"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

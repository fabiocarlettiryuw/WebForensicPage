"""Punto di ingresso dell'eseguibile a riga di comando."""
import multiprocessing
import sys

from webforensicpage.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())

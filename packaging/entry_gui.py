"""Punto di ingresso dell'eseguibile con interfaccia grafica."""
import multiprocessing

from webforensicpage.gui import run

if __name__ == "__main__":
    multiprocessing.freeze_support()
    run()

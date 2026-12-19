"""Safe foreground launcher for Windows portable execution (no orphaned processes)."""

from __future__ import annotations

import socket
import threading
import time
import webbrowser

import uvicorn

from app.config import settings


def _find_free_port(host: str, preferred: int, max_tries: int = 15) -> int:
    for port in range(preferred, preferred + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    return preferred


def _open_browser_when_ready(host: str, port: int) -> None:
    url = f"http://{host}:{port}"
    for _ in range(40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex((host, port)) == 0:
                webbrowser.open(url)
                return
        time.sleep(0.25)


def main() -> None:
    host = settings.host or "127.0.0.1"
    port = _find_free_port(host, settings.port or 8000)

    print("=" * 64)
    print("  GEMA — Asistente Curricular RAG para Instructores SENA")
    print(f"  Servidor local: http://{host}:{port}")
    print("  Mantenga esta ventana abierta mientras usa GEMA.")
    print("  Cierre esta ventana (o presione Ctrl+C) para detenerlo.")
    print("=" * 64)

    threading.Thread(
        target=_open_browser_when_ready, args=(host, port), daemon=True
    ).start()

    uvicorn.run("app.main:app", host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()

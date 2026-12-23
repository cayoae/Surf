"""Abre a tela do Surf Analyzer no navegador. No Windows, basta dar dois cliques em abrir_tela.bat.

    python abrir_tela.py

Tudo roda neste computador: os videos ficam na pasta videos/ e nao vao para a internet.
"""
import argparse
import socket
import threading
import webbrowser
from pathlib import Path

from surf.servidor import criar_app

PORTA = 8765


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--porta", type=int, default=PORTA)
    ap.add_argument("--modelos", type=Path, default=Path("modelos"), help="pasta dos pesos (baixados na primeira vez)")
    ap.add_argument("--videos", type=Path, default=Path("videos"), help="onde guardar videos e resultados")
    ap.add_argument("--sem-navegador", action="store_true")
    a = ap.parse_args()
    endereco = f"http://localhost:{a.porta}"

    with socket.socket() as s:
        ja_aberta = s.connect_ex(("127.0.0.1", a.porta)) == 0
    if ja_aberta:
        print(f"A tela já está aberta em {endereco}")
        if not a.sem_navegador:
            webbrowser.open(endereco)
        return

    app = criar_app(a.videos, a.modelos)
    if not a.sem_navegador:
        threading.Timer(1, webbrowser.open, [endereco]).start()
    print(f"\nTela aberta em {endereco}\nDeixe esta janela aberta enquanto usa. Para fechar o programa, feche a janela.\n")
    app.run(host="127.0.0.1", port=a.porta, threaded=True)


if __name__ == "__main__":
    main()

"""Analisa o take-off de um video filmado de lado.

    python analisar.py meu_video.mp4
    python analisar.py meu_video.mp4 --inicio 12 --fim 20
    python analisar.py meu_video.mp4 --lentidao 4      (video em camera lenta 4x)

Grava <video>_analise.mp4 (com o ghost) e <video>_analise.json.
"""
import argparse
import json
from pathlib import Path

from surf import referencia
from surf.analise import analisar_video, avaliar
from surf.percepcao import DetectorYolo
from surf.video import Desenhista, gravar


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--inicio", type=float, default=0.0, help="segundo em que comeca o trecho")
    ap.add_argument("--fim", type=float, help="segundo em que termina o trecho")
    ap.add_argument("--lentidao", type=float, default=1.0, help="quantas vezes o video esta mais lento que o real")
    ap.add_argument("--modelos", type=Path, default=Path("modelos"), help="pasta dos pesos (baixados na primeira vez)")
    ap.add_argument("--saida", type=Path, help="pasta de saida (padrao: a do video)")
    a = ap.parse_args()

    analise = analisar_video(a.video, DetectorYolo(a.modelos), a.inicio, a.fim, a.lentidao)
    if analise is None:
        raise SystemExit("Não encontrei nenhum surfista neste vídeo. Tente um trecho em que ele apareça maior.")
    ref = referencia.Referencia() if referencia.ARQUIVO.exists() else None
    if ref is None:
        print("Aviso: sem surf/referencia.json não há ghost nem comparação, só as medidas.")
    resultado = avaliar(analise, ref)

    pasta = a.saida or a.video.parent
    pasta.mkdir(parents=True, exist_ok=True)
    base = pasta / f"{a.video.stem}_analise"
    gravar(analise.quadros, Desenhista(analise.trilha, analise.corpo, analise.fases, analise.onda, ref, resultado),
           base.with_suffix(".mp4"))
    base.with_suffix(".json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2))
    print()
    for linha in resultado["respostas"]:
        print("•", linha)
    for linha in resultado["nao_medido"]:
        print("–", linha)
    print(f"\nVídeo com o ghost: {base.with_suffix('.mp4')}")


if __name__ == "__main__":
    main()

"""Analisa o take-off de um video filmado de lado.

    python analisar.py meu_video.mp4
    python analisar.py meu_video.mp4 --inicio 12 --fim 20
    python analisar.py meu_video.mp4 --lentidao 4      (video em camera lenta 4x)
    python analisar.py video_longo.mp4 --achar         (so lista as ondas, com o trecho de cada uma)

Grava <video>_analise.mp4 (com o ghost) e <video>_analise.json.
"""
import argparse
import json
from pathlib import Path

from surf import busca, referencia, relatorio
from surf.analise import processar
from surf.percepcao import DetectorYolo, PessoaPequena


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--inicio", type=float, default=0.0, help="segundo em que comeca o trecho")
    ap.add_argument("--fim", type=float, help="segundo em que termina o trecho")
    ap.add_argument("--achar", action="store_true", help="lista as ondas do video, sem analisar")
    ap.add_argument("--lentidao", type=float, default=1.0, help="quantas vezes o video esta mais lento que o real")
    ap.add_argument("--modelos", type=Path, default=Path("modelos"), help="pasta dos pesos (baixados na primeira vez)")
    ap.add_argument("--saida", type=Path, help="pasta de saida (padrao: a do video)")
    a = ap.parse_args()

    if a.achar:
        ondas = busca.procurar(a.video, busca.Olheiro(a.modelos))
        print(f"Ondas encontradas: {len(ondas)}")
        for o in ondas:
            if o["pequena"]:
                print(f"– em pé aos {o['sobe']:.1f} s, mas pequena demais na imagem para analisar")
                continue
            print(f"• em pé de {o['sobe']:.1f} a {o['fim']:.1f} s: --inicio {o['inicio']:.1f} --fim {o['termina']:.1f}")
        return
    if not referencia.ARQUIVO.exists():
        print("Aviso: sem surf/referencia.json não há ghost nem comparação, só as medidas.")
    pasta = a.saida or a.video.parent
    pasta.mkdir(parents=True, exist_ok=True)
    base = pasta / f"{a.video.stem}_analise"
    try:
        resultado = processar(a.video, DetectorYolo(a.modelos), base.with_suffix(".mp4"), a.inicio, a.fim, a.lentidao)
    except PessoaPequena as e:
        raise SystemExit(relatorio.pessoa_pequena(e.parte))
    if resultado is None:
        raise SystemExit("Não encontrei nenhum surfista neste vídeo. Tente um trecho em que ele apareça maior.")
    base.with_suffix(".json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print()
    for linha in resultado["respostas"]:
        print("•", linha)
    for linha in resultado["nao_medido"]:
        print("–", linha)
    print(f"\nVídeo com o ghost: {base.with_suffix('.mp4')}")


if __name__ == "__main__":
    main()

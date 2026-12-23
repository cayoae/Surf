"""Monta surf/referencia.json (o "ideal") a partir de uma pasta de take-offs de surfistas experientes.

    python construir_referencia.py pasta_com_clipes --fonte "de onde vieram os clipes"

Clipe em camera lenta: termine o nome com quantas vezes ele esta mais lento,
por exemplo surfista_5x.mp4. Sem isso ele fica de fora, porque o tempo sai errado.

Clipe de profissional: comece o nome com pro_, por exemplo pro_fulano_5x.mp4. Ele
vira o ghost preferido quando o angulo da camera e parecido.

Guarda so medidas e esqueletos, nunca imagens. Para trocar o "ideal", basta
rodar com outros clipes, por exemplo escolhidos por um instrutor.
"""
import argparse
import re
from pathlib import Path

from surf import referencia
from surf.analise import analisar_video
from surf.percepcao import DetectorYolo, PessoaPequena


def lentidao_do_nome(nome):
    """surfista_5x -> 5.0; sem sufixo -> 1.0"""
    achou = re.search(r"_(\d+(?:\.\d+)?)x$", nome)
    return float(achou[1]) if achou else 1.0


def juntar(analises):
    """analises: [(nome, Analise)]. Devolve (medidas, exemplos)."""
    medidas = {n: [] for n in referencia.NOMES}
    exemplos = []
    for nome, a in analises:
        if a.fases.em_pe is None or (a.medidas["tempo_subida"] or 0) > referencia.TEMPO_PLAUSIVEL:
            continue
        for n, v in a.medidas.items():
            if v is not None:
                medidas[n].append(round(v, 3))
        exemplo = referencia.exemplo_de(nome, a.trilha, a.corpo, a.fases, a.medidas)
        if exemplo:
            exemplos.append(exemplo)
    return medidas, exemplos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pasta", type=Path)
    ap.add_argument("--fonte", required=True)
    ap.add_argument("--modelos", type=Path, default=Path("modelos"))
    a = ap.parse_args()
    detector = DetectorYolo(a.modelos)
    analises = []
    for video in sorted(a.pasta.glob("*.mp4")):
        try:
            analise = analisar_video(video, detector, lentidao=lentidao_do_nome(video.stem))
        except PessoaPequena as e:
            print(video.name, e)
            continue
        print(video.name, "ok" if analise and analise.fases.em_pe is not None else "sem take-off visivel")
        if analise:
            analises.append((video.stem, analise))
    medidas, exemplos = juntar(analises)
    referencia.salvar(medidas, exemplos, a.fonte)
    print(f"{len(exemplos)} exemplos de ghost, {len(medidas['quadril'])} take-offs medidos -> {referencia.ARQUIVO}")


if __name__ == "__main__":
    main()

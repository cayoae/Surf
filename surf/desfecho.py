"""O que aconteceu depois de ficar em pe: seguiu em pe ou caiu, e por quantos segundos."""
from dataclasses import dataclass

import numpy as np

OMBRO_CAIDO = 0.33  # corpos acima da base; em pe o ombro fica em 0,65 e, bem agachado, perto de 0,45
FIRME = 0.5  # segundos: menos que isso pode ser agachamento, respingo na frente ou falha do modelo
FIRME_NO_FIM = 0.2  # quando o video acaba logo depois, nao ha meio segundo para ver
BORDA = 0.02  # fracao da imagem; quem some encostado na borda saiu da imagem, nao caiu


@dataclass
class Desfecho:
    situacao: str  # "caiu", "em_pe" (ate o fim do trecho), "saiu" (da imagem) ou "sumiu" (nao da para saber)
    segundos: float  # tempo em pe
    desde_o_inicio: bool  # o video ja comeca com a pessoa em pe: ela ficou em pe mais do que isso


def _na_borda(trilha, t):
    x0, y0, x1, y1 = trilha.caixas[t]
    largura, altura = trilha.tamanho
    return bool(x0 < BORDA * largura or x1 > (1 - BORDA) * largura or y0 < BORDA * altura or y1 > (1 - BORDA) * altura)


def medir(trilha, fases):
    """None = nao vi a pessoa em pe."""
    em_pe = np.flatnonzero(fases.rotulo == 2)
    if len(em_pe) == 0:
        return None
    inicio = em_pe[0] if fases.em_pe is None else fases.em_pe
    n, fps = len(fases.rotulo), trilha.fps
    janela, minimo = max(3, round(FIRME * fps)), max(3, round(FIRME_NO_FIM * fps))
    vistos = np.flatnonzero(trilha.visivel)
    vistos = vistos[vistos >= inicio]
    fim = vistos[-1]
    baixo = np.nan_to_num(fases.ombro, nan=1.0) < OMBRO_CAIDO

    def pronto(situacao, t):
        return Desfecho(situacao, float((t - inicio) / fps), fases.em_pe is None)

    for t in vistos[baixo[vistos]]:
        depois = vistos[(vistos >= t) & (vistos < t + janela)]
        # Despencar e sumir em seguida (na espuma) tambem e queda, mesmo com um quadro so.
        basta = 0.6 * janela if depois[-1] != fim else minimo if n - fim <= janela else 1
        if baixo[depois].mean() >= 0.8 and len(depois) >= basta:
            return pronto("caiu", t)
    if n - fim <= janela:
        return pronto("em_pe", fim)
    return pronto("saiu" if _na_borda(trilha, fim) else "sumiu", fim)

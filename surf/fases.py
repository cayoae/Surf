"""Divide o take-off em fases: deitado -> subindo -> em pe (-> fim).

As alturas de ombro, quadril e mao acima da prancha, medidas em corpos, dizem a
fase vistas de qualquer lado. Angulo de joelho em 2D nao serve para isso: visto
de frente, um joelho bem dobrado parece reto.
"""
from dataclasses import dataclass

import numpy as np

from .percepcao import COTOVELOS, JOELHOS, OMBROS, PULSOS, QUADRIS, TORNOZELOS

FASES = ("deitado", "subindo", "em_pe", "fim")
# (media, desvio) de cada altura em cada fase, em corpos acima da base.
MODELO = {
    "ombro": ((0.20, 0.09), (0.47, 0.13), (0.66, 0.12)),
    "quadril": ((0.13, 0.08), (0.33, 0.13), (0.42, 0.10)),
    "mao": ((0.07, 0.08), (0.10, 0.08), (0.36, 0.13)),
}
CUSTO_FIM = 6.0
CUSTO_TROCA = 4.0


@dataclass
class Fases:
    rotulo: np.ndarray  # (T,) indice em FASES; -1 = surfista nao visivel
    inicio_subida: int | None  # primeiro quadro subindo, se o video mostra o deitado antes
    em_pe: int | None  # primeiro quadro em pe, se o video mostra a subida antes
    ombro: np.ndarray
    quadril: np.ndarray
    mao: np.ndarray
    pernas_confiaveis: np.ndarray


def _meio(p, par):
    return p[:, par, :2].mean(1)


def _seg(p, a, b):
    return np.linalg.norm(p[:, a, :2] - p[:, b, :2], axis=1)


def suavizar(valores, raio):
    """Mediana movel que ignora NaN e mantem NaN onde nao ha dado por perto."""
    saida = np.full(valores.shape, np.nan)
    for t in range(len(valores)):
        janela = valores[max(0, t - raio):t + raio + 1]
        if (~np.isnan(janela)).any():
            saida[t] = np.nanmedian(janela)
    return saida


def altura_em_pe(trilha):
    """Altura do surfista em pe, em pixels, em cada quadro.

    Soma tronco + coxa + canela (0,78 da altura de um adulto) e usa um percentil
    alto numa janela curta: de frente os segmentos parecem menores, e uma janela
    longa erraria quando a camera da zoom.
    """
    p = trilha.pontos
    tronco = np.linalg.norm(_meio(p, OMBROS) - _meio(p, QUADRIS), axis=1)
    coxa = np.maximum(_seg(p, QUADRIS[0], JOELHOS[0]), _seg(p, QUADRIS[1], JOELHOS[1]))
    canela = np.maximum(_seg(p, JOELHOS[0], TORNOZELOS[0]), _seg(p, JOELHOS[1], TORNOZELOS[1]))
    altura = (tronco + coxa + canela) / 0.78
    # A caixa de quem esta em pe nunca e maior que o corpo com os bracos para cima.
    altura = np.fmax(altura, (trilha.caixas[:, 3] - trilha.caixas[:, 1]) * 0.8)
    raio = int(round(0.6 * trilha.fps))
    saida = np.full(len(altura), np.nan)
    for t in range(len(altura)):
        janela = altura[max(0, t - raio):t + raio + 1]
        if (~np.isnan(janela)).any():
            saida[t] = np.nanpercentile(janela, 80)
    return saida


def pernas_confiaveis(trilha, corpo):
    """Falso quando o modelo inventou as pernas em cima dos bracos (pop-up visto de frente)."""
    p = trilha.pontos

    def perto(pontos_perna, pontos_braco, limite):
        d = [np.min([_seg(p, a, b) for b in pontos_braco], axis=0) for a in pontos_perna]
        return np.max(d, axis=0) < limite * corpo

    coladas = perto(JOELHOS, COTOVELOS, 0.13) & perto(TORNOZELOS, PULSOS, 0.17)
    conf = np.nan_to_num(p[:, list(JOELHOS + TORNOZELOS), 2]).min(1)
    return ~coladas & (conf > 0.3)


def dividir(trilha, corpo):
    p, base = trilha.pontos, trilha.caixas[:, 3]
    raio = max(1, int(round(0.08 * trilha.fps)))
    ombro = suavizar((base - _meio(p, OMBROS)[:, 1]) / corpo, raio)
    quadril = suavizar((base - _meio(p, QUADRIS)[:, 1]) / corpo, raio)
    mao = suavizar((base - p[:, PULSOS, 1].max(1)) / corpo, raio)
    confiavel = pernas_confiaveis(trilha, corpo)

    visivel = np.flatnonzero(trilha.visivel)
    rotulo = np.full(len(base), -1)
    if len(visivel) == 0:
        return Fases(rotulo, None, None, ombro, quadril, mao, confiavel)

    # Viterbi so para a frente: ninguem volta a deitar e levanta de novo na mesma onda.
    custo = np.zeros((len(visivel), 4))
    custo[:, 3] = CUSTO_FIM
    for nome, serie in (("ombro", ombro), ("quadril", quadril), ("mao", mao)):
        for k, (media, desvio) in enumerate(MODELO[nome]):
            z = (serie[visivel] - media) / desvio
            custo[:, k] += np.minimum(z**2, 9) / 2 + np.log(desvio / 0.1)
    total, volta = custo.copy(), np.zeros(custo.shape, int)
    total[0, 3] = np.inf
    for i in range(1, len(visivel)):
        for k in range(4):
            antes = [total[i - 1, j] + (CUSTO_TROCA if j != k else 0) for j in range(k + 1)]
            volta[i, k] = int(np.argmin(antes))
            total[i, k] = custo[i, k] + antes[volta[i, k]]
    k = int(np.argmin(total[-1]))
    for i in range(len(visivel) - 1, -1, -1):
        rotulo[visivel[i]] = k
        k = volta[i, k]

    def primeiro(fase, anterior):
        quadros = np.flatnonzero(rotulo == fase)
        tem_antes = len(quadros) and (rotulo[:quadros[0]] == anterior).any()
        return int(quadros[0]) if tem_antes else None

    return Fases(rotulo, primeiro(1, 0), primeiro(2, 1), ombro, quadril, mao, confiavel)

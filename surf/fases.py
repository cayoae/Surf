"""Divide o take-off em fases: deitado -> subindo -> em pe (-> fim).

As alturas de ombro, quadril e mao acima da prancha, medidas em corpos, dizem a
fase vistas de qualquer lado. Angulo de joelho em 2D nao serve para isso: visto
de frente, um joelho bem dobrado parece reto.
"""
from dataclasses import dataclass

import cv2
import numpy as np

from .percepcao import COTOVELOS, JOELHOS, NARIZ, OMBROS, ORELHAS, PULSOS, QUADRIS, TORNOZELOS

FASES = ("deitado", "subindo", "em_pe", "fim")
# (media, desvio) de cada altura em cada fase, em corpos acima da base. Medido em
# 13 take-offs anotados a mao (295 quadros); desvios arredondados para cima.
MODELO = {
    "topo": ((0.38, 0.09), (0.62, 0.13), (0.86, 0.15)),
    "ombro": ((0.20, 0.07), (0.44, 0.12), (0.65, 0.12)),
    "quadril": ((0.12, 0.12), (0.30, 0.16), (0.45, 0.10)),
    "mao": ((0.10, 0.08), (0.09, 0.07), (0.35, 0.17)),
}
# Chance de o modelo de pose errar as pernas em cada fase: escondidas ate ficar em pe.
PERNA_RUIM = (0.85, 0.65, 0.10)
CUSTO_FIM = 9.0
CUSTO_TROCA = 4.0
CORPO_MINIMO_ROSTO = 80  # pixels; em gente menor que isso o rosto tem uns 6 pixels e a medida e ruido


@dataclass
class Fases:
    rotulo: np.ndarray  # (T,) indice em FASES; -1 = surfista nao visivel
    inicio_subida: int | None  # primeiro quadro subindo, se o video mostra o deitado antes
    em_pe: int | None  # primeiro quadro em pe, se o video mostra a subida antes
    ombro: np.ndarray
    quadril: np.ndarray
    mao: np.ndarray
    pernas_confiaveis: np.ndarray
    olhar: np.ndarray  # quanto o nariz esta abaixo das orelhas, em corpos: maior = olhando mais para baixo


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


def zoom_da_camera(quadros, trilha):
    """Zoom acumulado (T,), com 1 no primeiro quadro, medido pelo movimento do fundo."""
    zoom = np.ones(len(quadros))
    anterior = None
    for t, quadro in enumerate(quadros):
        reducao = 480 / quadro.shape[1]
        cinza = cv2.cvtColor(cv2.resize(quadro, None, fx=reducao, fy=reducao), cv2.COLOR_BGR2GRAY)
        passo = 1.0
        if anterior is not None:
            mascara = np.full(cinza.shape, 255, np.uint8)
            if trilha.visivel[t - 1]:
                x0, y0, x1, y1 = (trilha.caixas[t - 1] * reducao).astype(int)
                mascara[max(y0 - 5, 0):y1 + 5, max(x0 - 5, 0):x1 + 5] = 0
            pontos = cv2.goodFeaturesToTrack(anterior, 300, 0.01, 8, mask=mascara)
            if pontos is not None and len(pontos) >= 20:
                novos, ok, _ = cv2.calcOpticalFlowPyrLK(anterior, cinza, pontos, None, winSize=(21, 21))
                ok = ok.ravel() == 1
                if ok.sum() >= 20:
                    m, _ = cv2.estimateAffinePartial2D(pontos[ok], novos[ok], ransacReprojThreshold=2)
                    if m is not None:
                        passo = float(np.clip(np.hypot(m[0, 0], m[1, 0]), 0.93, 1.07))
        zoom[t] = zoom[t - 1] * passo if t else 1.0
        anterior = cinza
    return zoom


def altura_em_pe(trilha, zoom):
    """Altura do surfista em pe, em pixels, em cada quadro.

    Soma tronco + coxa + canela (0,78 da altura de um adulto). Deitado de frente
    para a camera esses segmentos parecem curtos, entao a altura sai de um percentil
    alto do clipe inteiro, e so o zoom da camera a faz variar de quadro para quadro.
    """
    p = trilha.pontos
    tronco = np.linalg.norm(_meio(p, OMBROS) - _meio(p, QUADRIS), axis=1)
    coxa = np.maximum(_seg(p, QUADRIS[0], JOELHOS[0]), _seg(p, QUADRIS[1], JOELHOS[1]))
    canela = np.maximum(_seg(p, JOELHOS[0], TORNOZELOS[0]), _seg(p, JOELHOS[1], TORNOZELOS[1]))
    altura = suavizar((tronco + coxa + canela) / 0.78 / zoom, 1)
    if np.isnan(altura).all():
        return np.full(len(altura), np.nan)
    return np.nanpercentile(altura, 85) * zoom


def pernas_confiaveis(trilha, corpo):
    """Falso quando o modelo inventou as pernas em cima dos bracos (pop-up visto de frente)."""
    p = trilha.pontos

    def perto(pontos_perna, pontos_braco, limite):
        d = [np.min([_seg(p, a, b) for b in pontos_braco], axis=0) for a in pontos_perna]
        return np.max(d, axis=0) < limite * corpo

    coladas = perto(JOELHOS, COTOVELOS, 0.13) & perto(TORNOZELOS, PULSOS, 0.17)
    conf = np.nan_to_num(p[:, list(JOELHOS + TORNOZELOS), 2]).min(1)
    return ~coladas & (conf > 0.3)


def _olhar(trilha, corpo):
    """(T,) queda do nariz em relacao as orelhas. NaN de costas, com o rosto escondido ou pequeno demais."""
    p = trilha.pontos
    orelhas = np.where(p[:, ORELHAS, 2] > 0.5, p[:, ORELHAS, 1], np.nan)
    vistas = np.isfinite(orelhas).sum(1)
    altura = np.nansum(orelhas, axis=1) / np.maximum(vistas, 1)
    vale = (p[:, NARIZ, 2] > 0.5) & (vistas > 0) & (corpo >= CORPO_MINIMO_ROSTO)
    return np.where(vale, (p[:, NARIZ, 1] - altura) / corpo, np.nan)


def dividir(trilha, corpo):
    p, base = trilha.pontos, trilha.caixas[:, 3]
    raio = max(1, int(round(0.08 * trilha.fps)))
    ombro = suavizar((base - _meio(p, OMBROS)[:, 1]) / corpo, raio)
    quadril = suavizar((base - _meio(p, QUADRIS)[:, 1]) / corpo, raio)
    mao = suavizar((base - p[:, PULSOS, 1].max(1)) / corpo, raio)
    topo = suavizar((base - trilha.caixas[:, 1]) / corpo, raio)
    confiavel, olhar = pernas_confiaveis(trilha, corpo), _olhar(trilha, corpo)

    visivel = np.flatnonzero(trilha.visivel)
    rotulo = np.full(len(base), -1)
    if len(visivel) == 0:
        return Fases(rotulo, None, None, ombro, quadril, mao, confiavel, olhar)

    # Viterbi so para a frente, uma fase por vez: ninguem fica em pe sem subir antes.
    # So o "fim" (queda, saida da onda) pode vir depois de qualquer fase.
    custo = np.zeros((len(visivel), 4))
    custo[:, 3] = CUSTO_FIM
    for nome, serie in (("topo", topo), ("ombro", ombro), ("quadril", quadril), ("mao", mao)):
        for k, (media, desvio) in enumerate(MODELO[nome]):
            z = (serie[visivel] - media) / desvio
            custo[:, k] += np.minimum(z**2, 9) / 2 + np.log(desvio / 0.1)
    boa = confiavel[visivel]
    for k, ruim in enumerate(PERNA_RUIM):
        custo[:, k] -= np.log(np.where(boa, 1 - ruim, ruim))
    total, volta = custo.copy(), np.zeros(custo.shape, int)
    total[0, 3] = np.inf
    for i in range(1, len(visivel)):
        for k in range(4):
            antes = [total[i - 1, j] + (CUSTO_TROCA if j != k else 0) for j in range(4)]
            antes = [c if j == k or j == k - 1 or (k == 3 and j < 3) else np.inf for j, c in enumerate(antes)]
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

    return Fases(rotulo, primeiro(1, 0), primeiro(2, 1), ombro, quadril, mao, confiavel, olhar)

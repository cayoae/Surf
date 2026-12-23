"""Mede onde a onda esta quebrando em relacao ao surfista.

A medida e feita na altura dos pes, onde a prancha toca a agua. Ali nunca ha
ceu, entao claro x escuro separa bem espuma de agua. As distancias saem em
"corpos" (altura do surfista em pe), o que dispensa saber zoom ou distancia.
"""
from dataclasses import dataclass

import cv2
import numpy as np

ALCANCE = 6.0  # corpos para cada lado
LIMIAR_ALCANCE = 2.5  # corpos usados para calibrar o que e claro e o que e escuro
PASSO = 0.1  # corpos por coluna do perfil
LARGURA_MINIMA = 0.8  # espuma mais estreita que isso e respingo da prancha
SEPARACAO_MINIMA = 38  # diferenca de brilho (0-255) entre espuma e agua
EIXO = np.arange(-ALCANCE, ALCANCE + PASSO / 2, PASSO)


@dataclass
class Onda:
    perfil: np.ndarray  # (T, len(EIXO)) fracao de espuma em cada distancia; NaN = fora da imagem
    dist_esq: np.ndarray  # (T,) corpos ate a espuma a esquerda; inf = nao ha
    dist_dir: np.ndarray
    cobertura: np.ndarray  # (T,) fracao de espuma ao redor (+-1 corpo) do surfista


def _mascara_espuma(faixa, ignorar, perto):
    brilho = cv2.GaussianBlur(cv2.cvtColor(faixa, cv2.COLOR_BGR2LAB)[..., 0], (5, 5), 0)
    amostra = brilho[:, perto][~ignorar[:, perto]]
    if amostra.size < 200:
        return np.zeros(brilho.shape, bool)
    limiar, _ = cv2.threshold(amostra.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    claro, escuro = amostra[amostra > limiar], amostra[amostra <= limiar]
    if claro.size == 0 or escuro.size == 0:
        return np.zeros(brilho.shape, bool)
    if claro.mean() - escuro.mean() < SEPARACAO_MINIMA:
        # Tudo parecido: ou so agua, ou so espuma. O brilho absoluto decide.
        return np.full(brilho.shape, bool(amostra.mean() > 190))
    return brilho > limiar


def _perfil(quadro, x, y_pes, corpo, caixa):
    alt, larg = quadro.shape[:2]
    y0, y1 = int(max(y_pes - 0.45 * corpo, 0)), int(min(y_pes + 0.2 * corpo, alt))
    x0, x1 = int(max(x - ALCANCE * corpo, 0)), int(min(x + ALCANCE * corpo, larg))
    perfil = np.full(len(EIXO), np.nan)
    if y1 - y0 < 4 or x1 - x0 < 8:
        return perfil
    faixa = quadro[y0:y1, x0:x1]
    ignorar = np.zeros(faixa.shape[:2], bool)
    ignorar[:, max(int(caixa[0]) - x0, 0):max(int(caixa[2]) - x0, 0)] = True
    # O limiar claro/escuro sai so da agua mais proxima: longe pode haver sol na agua.
    centro = int(x) - x0
    perto = slice(max(centro - int(LIMIAR_ALCANCE * corpo), 0), centro + int(LIMIAR_ALCANCE * corpo))
    colunas = _mascara_espuma(faixa, ignorar, perto).mean(0)
    for i, d in enumerate(EIXO):
        a, b = x + (d - PASSO / 2) * corpo, x + (d + PASSO / 2) * corpo
        if a >= x0 and b <= x1:
            perfil[i] = colunas[int(a) - x0:max(int(b) - x0, int(a) - x0 + 1)].mean()
    return perfil


def _distancia(perfil, lado):
    """Corpos ate o primeiro trecho largo de espuma. inf = nao achei; NaN = nada visivel."""
    p = perfil[EIXO >= 0] if lado > 0 else perfil[EIXO <= 0][::-1]
    visivel = ~np.isnan(p)
    if visivel.sum() < 1 / PASSO:
        return np.nan
    espuma = np.nan_to_num(p) > 0.5
    n = int(round(LARGURA_MINIMA / PASSO))
    soma = np.convolve(espuma, np.ones(n), "valid")
    achou = np.flatnonzero(soma >= 0.85 * n)
    return achou[0] * PASSO if len(achou) else np.inf


def medir_onda(quadros, trilha, corpo):
    """corpo: (T,) altura em pixels do surfista em pe, estimada em cada quadro."""
    n = len(quadros)
    perfis = np.full((n, len(EIXO)), np.nan)
    for t in np.flatnonzero(trilha.visivel):
        c = trilha.caixas[t]
        perfis[t] = _perfil(quadros[t], (c[0] + c[2]) / 2, c[3], corpo[t], c)
    # Mediana no tempo (+-0.15 s) tira brilho de sol e respingo passageiro.
    r = max(1, int(round(0.15 * trilha.fps)))
    suave = np.full_like(perfis, np.nan)
    for t in range(n):
        janela = perfis[max(0, t - r):t + r + 1]
        ok = ~np.isnan(janela).all(0)
        suave[t, ok] = np.nanmedian(janela[:, ok], axis=0)
    perto = np.abs(EIXO) <= 1
    cobertura = np.array([np.nanmean(p[perto]) if (~np.isnan(p[perto])).any() else np.nan for p in suave])
    return Onda(
        suave,
        np.array([_distancia(p, -1) for p in suave]),
        np.array([_distancia(p, 1) for p in suave]),
        cobertura,
    )

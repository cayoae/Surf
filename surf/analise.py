"""Junta as etapas: video -> surfista -> onda -> fases -> medidas -> resposta."""
from dataclasses import dataclass

import numpy as np

from . import fases as _fases
from . import onda as _onda
from . import desfecho as _desfecho
from . import percepcao, referencia, relatorio, video


@dataclass
class Analise:
    quadros: list
    trilha: percepcao.Trilha
    corpo: np.ndarray
    fases: _fases.Fases
    onda: _onda.Onda
    medidas: dict
    desfecho: _desfecho.Desfecho | None = None


VELOCIDADE = 0.5  # o resultado passa na metade da velocidade, para dar tempo de ver


def medir_trecho(quadros, trilha):
    corpo = _fases.altura_em_pe(trilha, _fases.zoom_da_camera(quadros, trilha))
    fases = _fases.dividir(trilha, corpo)
    onda = _onda.medir_onda(quadros, trilha, corpo)
    medidas = referencia.medir(fases, onda, trilha.fps)
    return Analise(quadros, trilha, corpo, fases, onda, medidas, _desfecho.medir(trilha, fases))


def analisar_quadros(quadros, fps, avisar=lambda etapa, fracao: None, alvo=None, so_ele=False):
    """Gerador (veja percepcao.resolver): analisa a cena em que o take-off aparece melhor. None = sem surfista.
    PessoaPequena = achou, mas longe demais.

    alvo: (segundo, caixa) da pessoa que interessa, vinda da busca.
    so_ele: quem usa escolheu essa pessoa; sem ela, melhor nao responder do que analisar outra.
    """
    cortes = percepcao.cortes_de_cena(quadros)
    if alvo is not None:
        alvo = int(alvo[0] * fps), alvo[1]
    analises, pequena = [], None
    for a, b in zip(cortes, cortes[1:]):
        if b - a < 0.8 * fps:
            continue
        na_cena = alvo is not None and a <= alvo[0] < b
        if so_ele and not na_cena:
            continue
        try:
            trilha = yield from percepcao.acompanhar(
                quadros[a:b], fps, lambda etapa, f, a=a, b=b: avisar(etapa, (a + f * (b - a)) / len(quadros)),
                (alvo[0] - a, alvo[1]) if na_cena else None, so_ele
            )
        except percepcao.PessoaPequena as e:
            pequena = e
            continue
        if trilha is not None:
            analises.append(medir_trecho(quadros[a:b], trilha))
    if not analises:
        if pequena:
            raise pequena
        return None
    return max(analises, key=lambda x: (x.fases.em_pe is not None, x.fases.inicio_subida is not None, x.trilha.visivel.sum()))


def analisar_video(caminho, detector, inicio=0.0, fim=None, lentidao=1.0, avisar=lambda etapa, fracao: None):
    quadros, fps = percepcao.ler_quadros(caminho, inicio, fim, lentidao)
    return percepcao.resolver(analisar_quadros(quadros, fps, avisar), detector)


def avaliar(analise):
    """Devolve (relatorio, quem desenha o ghost)."""
    ref = referencia.Referencia() if referencia.ARQUIVO.exists() else None
    resultado = relatorio.avaliar(analise.medidas, analise.fases, ref, analise.desfecho)
    desenhista = video.Desenhista(analise.trilha, analise.corpo, analise.fases, analise.onda, ref, resultado)
    return {**resultado, "quadros_por_segundo": analise.trilha.fps * VELOCIDADE}, desenhista


def processar(caminho, detector, saida, inicio=0.0, fim=None, lentidao=1.0, avisar=lambda etapa, fracao: None):
    """Analisa o video, grava o resultado com o ghost em `saida` e devolve o relatorio. None = sem surfista."""
    analise = analisar_video(caminho, detector, inicio, fim, lentidao, lambda etapa, f: avisar(etapa, 0.7 * f))
    if analise is None:
        return None
    resultado, desenhista = avaliar(analise)
    video.gravar(analise.quadros, desenhista, saida, VELOCIDADE, avisar=lambda f: avisar("desenhando o ghost", 0.7 + 0.3 * f))
    return resultado

"""Junta as etapas: video -> surfista -> onda -> fases -> medidas -> resposta."""
from dataclasses import dataclass

import numpy as np

from . import fases as _fases
from . import onda as _onda
from . import percepcao, referencia, relatorio


@dataclass
class Analise:
    quadros: list
    trilha: percepcao.Trilha
    corpo: np.ndarray
    fases: _fases.Fases
    onda: _onda.Onda
    medidas: dict


def medir_trecho(quadros, trilha):
    corpo = _fases.altura_em_pe(trilha, _fases.zoom_da_camera(quadros, trilha))
    fases = _fases.dividir(trilha, corpo)
    onda = _onda.medir_onda(quadros, trilha, corpo)
    return Analise(quadros, trilha, corpo, fases, onda, referencia.medir(fases, onda, trilha.fps))


def analisar_video(caminho, detector, inicio=0.0, fim=None, lentidao=1.0):
    """Analisa a cena em que o take-off aparece melhor. None = nenhum surfista encontrado."""
    quadros, fps = percepcao.ler_quadros(caminho, inicio, fim, lentidao)
    cortes = percepcao.cortes_de_cena(quadros)
    analises = []
    for a, b in zip(cortes, cortes[1:]):
        if b - a < 0.8 * fps:
            continue
        trilha = percepcao.acompanhar(quadros[a:b], fps, detector)
        if trilha is not None:
            analises.append(medir_trecho(quadros[a:b], trilha))
    if not analises:
        return None
    return max(analises, key=lambda x: (x.fases.em_pe is not None, x.fases.inicio_subida is not None, x.trilha.visivel.sum()))


def avaliar(analise, ref):
    return relatorio.avaliar(analise.medidas, analise.fases, ref)

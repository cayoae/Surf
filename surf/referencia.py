"""O "ideal": medidas e poses tiradas de take-offs reais de surfistas experientes.

Cada take-off vira um Exemplo com poses em "corpos" (base da prancha = 0, altura
em pe = 1) e um relogio com zero no inicio da subida. O ghost e um desses
exemplos, escalado para o corpo de quem esta sendo analisado.
"""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .percepcao import OMBROS, QUADRIS

ARQUIVO = Path(__file__).parent / "referencia.json"
JANELA_EM_PE = 0.4  # segundos logo depois de ficar em pe
JANELA_OLHAR = 0.6
FAIXA = (10, 90)  # percentis que contam como "dentro do normal"

TEMPO_PLAUSIVEL = 1.5  # subida mais longa que isso: camera lenta ou iniciante, nao serve de ideal
# Erro das proprias medidas: so conta como fora do normal o que passa da faixa por mais que isso.
# O do tempo foi medido contra 27 clipes anotados a mao; os outros sao estimativas.
MARGEM = {"tempo_subida": 0.2, "quadril": 0.05, "ombro": 0.05, "dist_espuma": 0.5, "espuma_dois_lados": 0.2, "olhar": 0.01}

ANGULO_PARECIDO = 0.15  # corpos; acima disso o ghost profissional apareceria visto de outro lado

NOMES = {
    "tempo_subida": "tempo para ficar em pe (s)",
    "quadril": "altura do quadril ao ficar em pe (corpos)",
    "ombro": "altura do ombro ao ficar em pe (corpos)",
    "dist_espuma": "distancia ate a espuma ao ficar em pe (corpos)",
    "espuma_dois_lados": "fracao de espuma no lado que tem menos, ao ficar em pe",
    "olhar": "quanto o nariz fica abaixo das orelhas ao ficar em pe (corpos)",
}


def _mediana(serie, a, b):
    trecho = serie[max(a, 0):max(b, a + 1)]
    trecho = trecho[~np.isnan(trecho)]
    return float(np.median(trecho)) if len(trecho) else None


def medir(fases, onda, fps):
    """Medidas do take-off. None = o video nao permite medir."""
    m = dict.fromkeys(NOMES)
    if fases.em_pe is None:
        return m
    e = fases.em_pe
    fim = e + max(1, int(round(JANELA_EM_PE * fps)))
    em_pe = np.where(fases.rotulo == 2, 1.0, np.nan)
    m["quadril"] = _mediana(np.where(fases.pernas_confiaveis, fases.quadril * em_pe, np.nan), e, fim)
    m["ombro"] = _mediana(fases.ombro * em_pe, e, fim)
    rosto = fases.olhar[e:e + max(3, int(round(JANELA_OLHAR * fps)))]
    if np.isfinite(rosto).sum() >= 3:
        m["olhar"] = float(np.nanmedian(rosto))
    perto = np.fmin(onda.dist_esq, onda.dist_dir)
    dist = _mediana(perto, e, fim)
    # Sem espuma a vista nao quer dizer longe do pico: em 11 de 96 take-offs experientes
    # ela estava la, colada no surfista, e a medida nao viu.
    m["dist_espuma"] = dist if dist is not None and np.isfinite(dist) else None
    m["espuma_dois_lados"] = _mediana(onda.dois_lados, e, fim)
    if fases.inicio_subida is not None:
        m["tempo_subida"] = (e - fases.inicio_subida) / fps
    return m


@dataclass
class Exemplo:
    nome: str
    fps: float
    poses: np.ndarray  # (T, 17, 2) em corpos: x a partir do centro, y para cima a partir da base
    inicio: int
    em_pe: int
    medidas: dict
    pernas: np.ndarray  # (T,) falso onde as pernas estavam escondidas: o ghost nao as desenha
    profissional: bool = False

    @property
    def lado(self):
        return _orientacao(self.poses[self.em_pe])


def _orientacao(pose):
    """(inclinacao do tronco, largura dos ombros) em corpos: diz de que lado a camera ve a pessoa."""
    tronco = pose[list(OMBROS)].mean(0) - pose[list(QUADRIS)].mean(0)
    return np.array([tronco[0], abs(pose[OMBROS[0], 0] - pose[OMBROS[1], 0])])


def normalizar(trilha, corpo):
    """Poses em corpos, com a base da prancha em zero."""
    base = np.stack([(trilha.caixas[:, 0] + trilha.caixas[:, 2]) / 2, trilha.caixas[:, 3]], axis=1)
    poses = (trilha.pontos[:, :, :2] - base[:, None]) / corpo[:, None, None]
    poses[..., 1] *= -1
    return poses


def exemplo_de(nome, trilha, corpo, fases, medidas):
    """Exemplo pronto para virar ghost, ou None se o take-off nao aparece inteiro.

    As pernas quase sempre somem atras dos bracos durante a subida. Tudo bem, desde
    que aparecam quando a pessoa fica em pe.
    """
    if fases.inicio_subida is None or fases.em_pe is None:
        return None
    a, e = fases.inicio_subida, fases.em_pe
    b = min(e + int(round(trilha.fps)), len(corpo))
    trecho = slice(a, b)
    poses = normalizar(trilha, corpo)[trecho]
    pernas = fases.pernas_confiaveis[trecho]
    if np.isnan(poses).any() or not pernas[e - a] or pernas[e - a:].mean() < 0.8:
        return None
    # O ghost congela na ultima pose, entao ela precisa ter pernas.
    n = np.flatnonzero(pernas)[-1] + 1
    return Exemplo(nome, trilha.fps, poses[:n], 0, e - a, medidas, pernas[:n], nome.startswith("pro_"))


def salvar(medidas, exemplos, fonte, caminho=ARQUIVO):
    dados = {
        "fonte": fonte,
        "medidas": {n: [m for m in medidas[n]] for n in NOMES},
        "exemplos": [
            {
                "nome": x.nome, "fps": round(x.fps, 3), "inicio": x.inicio, "em_pe": x.em_pe,
                "profissional": x.profissional, "medidas": x.medidas, "pernas": x.pernas.astype(int).tolist(), "poses": np.round(x.poses, 3).tolist(),
            }
            for x in exemplos
        ],
    }
    Path(caminho).write_text(json.dumps(dados, separators=(",", ":")))


class Referencia:
    def __init__(self, caminho=ARQUIVO):
        d = json.loads(Path(caminho).read_text())
        self.fonte = d["fonte"]
        self.medidas = {k: np.array(v, float) for k, v in d["medidas"].items()}
        self.exemplos = [
            Exemplo(x["nome"], x["fps"], np.array(x["poses"]), x["inicio"], x["em_pe"], x["medidas"],
                    np.array(x["pernas"], bool), x["profissional"])
            for x in d["exemplos"]
        ]

    def faixa(self, nome):
        v = self.medidas[nome]
        v = v[np.isfinite(v)]
        return tuple(float(x) for x in np.percentile(v, FAIXA)) if len(v) >= 10 else None

    def comparar(self, nome, valor):
        """'abaixo', 'dentro', 'acima' ou None quando nao da para dizer."""
        faixa = self.faixa(nome)
        if valor is None or faixa is None:
            return None
        margem = MARGEM[nome]
        return "abaixo" if valor < faixa[0] - margem else "acima" if valor > faixa[1] + margem else "dentro"

    def escolher_ghost(self, pose_em_pe):
        """(exemplo, espelhar): um profissional filmado de um angulo parecido; sem ele, o angulo mais parecido."""
        tipicos = [
            x for x in self.exemplos
            if all(self.comparar(n, x.medidas[n]) in ("dentro", None) for n in ("tempo_subida", "quadril", "ombro"))
        ]
        alvo = _orientacao(pose_em_pe)
        opcoes = []
        for x in tipicos or self.exemplos:
            for espelhar in (False, True):
                lado = x.lado * (np.array([-1, 1]) if espelhar else 1)
                opcoes.append((float(np.linalg.norm(lado - alvo)), len(opcoes), x, espelhar))
        if not opcoes:
            return None
        profissionais = [o for o in opcoes if o[2].profissional and o[0] <= ANGULO_PARECIDO]
        _, _, exemplo, espelhar = min(profissionais or opcoes)
        return exemplo, espelhar

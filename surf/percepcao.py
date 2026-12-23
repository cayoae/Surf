"""Encontra o surfista em cada quadro e devolve a pose dele (17 pontos COCO).

Todo o resto do projeto depende so da classe Trilha, nao do YOLO. Trocar o
modelo de pose (por licenca ou por qualidade) mexe apenas neste arquivo.
"""
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

NARIZ, ORELHAS = 0, (3, 4)
OMBROS, COTOVELOS, PULSOS = (5, 6), (7, 8), (9, 10)
QUADRIS, JOELHOS, TORNOZELOS = (11, 12), (13, 14), (15, 16)
ESQUELETO = [
    (5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12), (11, 12),
    (11, 13), (13, 15), (12, 14), (14, 16),
]
LADO_BUSCA = 640  # imagem inteira, so para achar o surfista
LADO_RECORTE = 448  # recorte ampliado em volta dele, para a pose
MAX_LACUNA = 6  # quadros seguidos sem ver o surfista antes de desistir dele
LOTE = 12  # quantas deteccoes pedir por vez; o navegador divide o lote entre os nucleos
MENOR_PESSOA = 0.10  # altura da pessoa em pe, em partes do menor lado da imagem; abaixo disso as medidas viram chute
FPS_ANALISE = 15.0  # um pop-up dura cerca de 1 s; mais que isso so gasta tempo


class PessoaPequena(Exception):
    """O surfista foi achado, mas aparece pequeno demais para medir. `parte`: quanto ele ocupa do menor lado da imagem."""

    def __init__(self, parte):
        super().__init__(f"A pessoa ocupa {parte:.0%} da imagem; o minimo e {MENOR_PESSOA:.0%}.")
        self.parte = parte


@dataclass
class Trilha:
    """Um surfista ao longo do video. Quadros sem deteccao ficam com NaN."""

    caixas: np.ndarray  # (T, 4) x0 y0 x1 y1
    pontos: np.ndarray  # (T, 17, 3) x y confianca
    fps: float
    tamanho: tuple  # (largura, altura)

    @property
    def visivel(self):
        return ~np.isnan(self.caixas[:, 0])


def ler_quadros(caminho, inicio=0.0, fim=None, lentidao=1.0):
    """Le o trecho a cerca de FPS_ANALISE quadros por segundo *real*. Devolve (quadros, fps real).

    lentidao: 4 quer dizer que o video passa 4x mais devagar que a realidade.
    """
    cap = cv2.VideoCapture(str(caminho))
    if not cap.isOpened():
        raise ValueError(f"Nao consegui abrir o video: {caminho}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    passo = max(1, int(round(fps * lentidao / FPS_ANALISE)))
    quadros, i = [], 0
    while cap.grab() and (fim is None or i / fps <= fim):
        if i / fps >= inicio and i % passo == 0:
            ok, quadro = cap.retrieve()
            if ok:
                quadros.append(quadro)
        i += 1
    cap.release()
    if not quadros:
        raise ValueError(f"Nenhum quadro lido de {caminho}")
    return quadros, fps * lentidao / passo


def assinatura(quadro):
    """Resumo das cores do quadro, para comparar um com o outro."""
    mini = cv2.cvtColor(cv2.resize(quadro, (160, 90)), cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([mini], [0, 1, 2], None, [12, 6, 6], [0, 180, 0, 256, 0, 256])
    return cv2.normalize(hist, hist, 1, 0, cv2.NORM_L1)


def mudou_de_cena(antes, depois, limiar=0.55):
    return cv2.compareHist(antes, depois, cv2.HISTCMP_BHATTACHARYYA) > limiar


def cortes_de_cena(quadros):
    """Indices onde a imagem muda de cena (inclui 0 e o total)."""
    resumos = [assinatura(q) for q in quadros]
    return [0] + [i for i in range(1, len(quadros)) if mudou_de_cena(resumos[i - 1], resumos[i])] + [len(quadros)]


def _iou(a, b):
    largura = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    altura = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = largura * altura
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def ligar_deteccoes(deteccoes):
    """Junta deteccoes de quadros vizinhos em trilhas: lista de {quadro: (caixa, pontos)}."""
    trilhas = []
    for t, pessoas in enumerate(deteccoes):
        livres = list(range(len(pessoas)))
        pares = []
        for ti, trilha in enumerate(trilhas):
            ultimo = max(trilha)
            if t - ultimo > MAX_LACUNA:
                continue
            caixa = trilha[ultimo][0]
            centro = np.array([caixa[0] + caixa[2], caixa[1] + caixa[3]]) / 2
            escala = max(caixa[2] - caixa[0], caixa[3] - caixa[1])
            for pi in livres:
                c = pessoas[pi][0]
                dist = np.linalg.norm(np.array([c[0] + c[2], c[1] + c[3]]) / 2 - centro) / escala
                if dist < 0.8:
                    pares.append((dist - _iou(caixa, c), ti, pi))
        usadas = set()
        for _, ti, pi in sorted(pares):
            if ti not in usadas and pi in livres:
                trilhas[ti][t] = pessoas[pi]
                usadas.add(ti)
                livres.remove(pi)
        trilhas += [{t: pessoas[pi]} for pi in livres]
    return trilhas


def _carregar_yolo(pesos, lado):
    """Sem placa de video, converte uma vez para OpenVINO: ~6x mais rapido no processador."""
    os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"  # a OpenVINO tambem manda estatisticas de uso
    from ultralytics import YOLO
    from ultralytics.utils.events import events

    events.enabled = False  # nao manda estatisticas de uso para fora
    try:
        import openvino  # noqa: F401
        import torch
    except ImportError:
        return YOLO(pesos)
    if torch.cuda.is_available():
        return YOLO(pesos)
    pesos = Path(pesos)
    convertido = pesos.with_name(f"{pesos.stem}_{lado}_openvino_model")
    if not convertido.exists():
        exportado = Path(YOLO(pesos).export(format="openvino", imgsz=lado, verbose=False))
        try:
            exportado.rename(convertido)
        except OSError:  # o Windows nao renomeia pasta com arquivo aberto; converte de novo na proxima vez
            convertido = exportado
    return YOLO(convertido, task="pose")


class DetectorYolo:
    """Modelo pequeno acha as pessoas; modelo grande tira a pose do recorte ampliado."""

    def __init__(self, pasta="modelos", busca="yolo26s-pose.pt", pose="yolo26x-pose.pt"):
        self._busca = _carregar_yolo(Path(pasta) / busca, LADO_BUSCA)
        self._pose = _carregar_yolo(Path(pasta) / pose, LADO_RECORTE)

    @staticmethod
    def _rodar(modelo, imagem, lado):
        r = modelo(imagem, conf=0.2, imgsz=lado, verbose=False)[0]
        if r.keypoints is None or len(r.boxes) == 0:
            return []
        return list(zip(r.boxes.xyxy.cpu().numpy(), r.keypoints.data.cpu().numpy()))

    def buscar(self, imagem):
        return self._rodar(self._busca, imagem, LADO_BUSCA)

    def pose(self, recorte):
        return self._rodar(self._pose, recorte, LADO_RECORTE)


# As funcoes abaixo nao chamam o detector: elas *pedem* deteccoes com `yield`, em listas de (tipo, imagem), e
# recebem as respostas na mesma ordem. Assim o mesmo codigo roda aqui e no navegador, onde o detector e assincrono.


def resolver(gerador, detector):
    """Roda um dos geradores abaixo com um detector comum e devolve o que ele devolver."""
    respostas = None
    while True:
        try:
            pedidos = gerador.send(respostas)
        except StopIteration as fim:
            return fim.value
        respostas = [getattr(detector, tipo)(imagem) for tipo, imagem in pedidos]


def _recortar(quadro, caixa, folga, tamanho=None):
    """Recorte ampliado em volta de `caixa`, e como voltar dele para o quadro. Ajuda quando o surfista esta longe."""
    alt, larg = quadro.shape[:2]
    cx, cy = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
    tamanho = tamanho or max(caixa[2] - caixa[0], caixa[3] - caixa[1])
    meio = tamanho * folga / 2
    x0, y0 = int(max(cx - meio, 0)), int(max(cy - meio, 0))
    x1, y1 = int(min(cx + meio, larg)), int(min(cy + meio, alt))
    if min(x1 - x0, y1 - y0) < 8:
        return None
    escala = LADO_RECORTE / max(x1 - x0, y1 - y0)
    recorte = cv2.resize(quadro[y0:y1, x0:x1], None, fx=escala, fy=escala, interpolation=cv2.INTER_CUBIC)
    return recorte, (escala, x0, y0, cx, cy, tamanho)


def _escolher(poses, volta):
    """A pose mais perto do centro do recorte, ja em pontos do quadro. None = nenhuma serve."""
    escala, x0, y0, cx, cy, tamanho = volta
    melhor, menor = None, 0.5
    for c, p in poses:
        c = c / escala + np.array([x0, y0, x0, y0])
        dist = np.hypot((c[0] + c[2]) / 2 - cx, (c[1] + c[3]) / 2 - cy) / tamanho
        maior = max(c[2] - c[0], c[3] - c[1]) / tamanho
        if dist < menor and 0.3 < maior < 1.6:
            p = p.copy()
            p[:, :2] = p[:, :2] / escala + np.array([x0, y0])
            melhor, menor = (c, p), dist
    return melhor


def _completar(trilha, quadros, avisar):
    """Refina a pose nos quadros achados e procura o surfista nos que faltam.

    Deitado ele e pequeno e baixo, e a busca na imagem inteira costuma perde-lo.
    Partindo de um quadro em que ele aparece, olhamos em volta no quadro vizinho.
    """
    achados = np.flatnonzero(trilha.visivel)
    maior = np.max(trilha.caixas[:, 2:] - trilha.caixas[:, :2], axis=1)
    tamanho = np.interp(np.arange(len(maior)), achados, maior[achados])
    for k in range(0, len(achados), LOTE):
        avisar(k / len(quadros))
        lote = [(t, *r) for t in achados[k:k + LOTE] if (r := _recortar(quadros[t], trilha.caixas[t], 2.0))]
        for (t, _, volta), poses in zip(lote, (yield [("pose", recorte) for _, recorte, _ in lote])):
            novo = _escolher(poses, volta)
            if novo is not None:
                trilha.caixas[t], trilha.pontos[t] = novo
    for ordem, passo in ((range(achados[-1], -1, -1), 1), (range(achados[0], len(quadros)), -1)):
        falhas = 0
        for t in ordem:
            if trilha.visivel[t]:
                falhas = 0
                continue
            vizinho = t + passo * (falhas + 1)
            if falhas >= MAX_LACUNA or not 0 <= vizinho < len(quadros) or not trilha.visivel[vizinho]:
                falhas += 1
                continue
            recorte = _recortar(quadros[t], trilha.caixas[vizinho], 2.6, tamanho[t])
            novo = _escolher((yield [("pose", recorte[0])])[0], recorte[1]) if recorte else None
            if novo is None:
                falhas += 1
            else:
                trilha.caixas[t], trilha.pontos[t] = novo
                falhas = 0


def acompanhar(quadros, fps, avisar=lambda etapa, fracao: None, alvo=None, so_ele=False):
    """Gerador: devolve a Trilha do surfista que pega a onda neste trecho, ou None.

    alvo: (quadro, caixa) de quem interessa, quando ja se sabe; senao escolhe quem parece pegar a onda.
    so_ele: se o alvo nao for achado, devolve None em vez de seguir outra pessoa.

    avisar(etapa, fracao) e chamado durante o trabalho, com fracao de 0 a 1.
    """
    deteccoes = []
    for t in range(0, len(quadros), LOTE):
        avisar("procurando o surfista", 0.25 * t / len(quadros))
        deteccoes += yield [("buscar", q) for q in quadros[t:t + LOTE]]
    altura, largura = quadros[0].shape[:2]
    candidatas = []
    for ligada in ligar_deteccoes(deteccoes):
        if len(ligada) < max(5, 0.3 * fps):
            continue
        trilha = Trilha(
            np.full((len(quadros), 4), np.nan), np.full((len(quadros), 17, 3), np.nan), fps, (largura, altura)
        )
        for t, (caixa, p) in ligada.items():
            trilha.caixas[t], trilha.pontos[t] = caixa, p
        candidatas.append(trilha)
    if not candidatas:
        return None
    if alvo is not None:
        certas = [c for c in candidatas if _e_o_alvo(c, *alvo)]
        if so_ele and not certas:
            return None
        candidatas = certas or candidatas
    principal = max(candidatas, key=_interesse)
    parte = float(np.nanpercentile(principal.caixas[:, 3] - principal.caixas[:, 1], 90)) / min(altura, largura)
    if parte < MENOR_PESSOA:  # avisa antes da etapa demorada
        raise PessoaPequena(parte)
    yield from _completar(principal, quadros, lambda f: avisar("medindo o corpo", 0.25 + 0.75 * f))
    return principal


def _e_o_alvo(trilha, quadro, caixa):
    perto = np.flatnonzero(trilha.visivel)
    t = perto[np.argmin(np.abs(perto - quadro))]
    return abs(t - quadro) <= MAX_LACUNA and _iou(trilha.caixas[t], caixa) > 0.2


def _interesse(trilha):
    """Quem esta pegando a onda: aparece bastante, e grande e muda de altura (deitado -> em pe)."""
    v = trilha.visivel
    alturas = trilha.caixas[v, 3] - trilha.caixas[v, 1]
    larguras = trilha.caixas[v, 2] - trilha.caixas[v, 0]
    forma = alturas / np.maximum(larguras, 1)
    variacao = np.percentile(forma, 95) / max(np.percentile(forma, 5), 0.1)
    return v.sum() * np.sqrt(np.median(alturas)) * min(variacao, 6)

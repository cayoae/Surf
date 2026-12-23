"""Acha as ondas num video longo: onde alguem esta surfando em pe, e quando subiu na prancha.

Olha 2 quadros por segundo. Em cada um, um modelo acha as pessoas e outro, bem pequeno (surfando.onnx), diz a chance de
cada uma estar em pe numa onda, vendo so o recorte em volta dela. Aqui juntamos essas notas ao longo do tempo.
No navegador quem olha os quadros e o web/modelo.js; o resto e este mesmo codigo.
"""
from pathlib import Path

import cv2
import numpy as np

from .percepcao import MENOR_PESSOA, assinatura, mudou_de_cena

MODELO = Path(__file__).with_name("surfando.onnx")
POR_SEGUNDO = 2.0
LADO = 800  # maior lado da imagem na busca. 960 acha pouco mais (149 de 166 contra 146) e custa 44% mais; 640 perde (137)
CONFIANCA = 0.08  # aceita ate deteccao fraca, que e como aparece quem esta longe; quem filtra e a nota de surfando
RECORTE, FOLGA, MENOR = 128, 1.8, 0.03  # recorte em volta da pessoa: pixels, vezes o tamanho dela, minimo (fracao da imagem)
TALVEZ, CERTEZA = 0.3, 0.8  # notas para seguir alguem e para contar como surfando
BURACO = 1.6  # segundos sem ver a pessoa (espuma, tubo) antes de dar a onda por encerrada
ANTES, TRECHO = 2.5, 8.0  # o trecho a analisar comeca um pouco antes da subida


class Busca:
    """Recebe os quadros em ordem com `juntar` e devolve as ondas com `ondas`. Guarda so numeros, nunca imagens."""

    def __init__(self):
        self.cenas, self._anterior = [0.0], None
        self._seguindo, self._prontas, self._agora = [], [], 0.0

    def juntar(self, t, pessoas, quadro, menor_lado=None):
        """pessoas: [(caixa, nota)]; quadro: a imagem, so para perceber cortes de cena. Se for uma miniatura, diga em
        `menor_lado` o menor lado da imagem em que as caixas foram medidas."""
        self._menor_lado = menor_lado or min(quadro.shape[:2])
        agora = assinatura(quadro)
        if self._anterior is not None and mudou_de_cena(self._anterior, agora):
            self.cenas.append(t)
            self._encerrar(self._seguindo)
            self._seguindo = []
        self._anterior, self._agora = agora, t
        self._encerrar([s for s in self._seguindo if t - s[-1][0] > BURACO])
        self._seguindo = [s for s in self._seguindo if t - s[-1][0] <= BURACO]
        livres = [(np.asarray(c, float), float(p)) for c, p in pessoas if p > TALVEZ]
        pares = []
        for i, s in enumerate(self._seguindo):
            quando, antes, _ = s[-1]
            tamanho = max(antes[2] - antes[0], antes[3] - antes[1])
            for j, (c, _) in enumerate(livres):
                dist = np.hypot(*(c[:2] + c[2:] - antes[:2] - antes[2:]) / 2) / tamanho
                proporcao = max(c[2] - c[0], c[3] - c[1]) / tamanho
                if dist < 1.5 * (1 + (t - quando) * POR_SEGUNDO) and 0.4 < proporcao < 2.5:
                    pares.append((dist, i, j))
        usados, ligados = set(), set()
        for _, i, j in sorted(pares):
            if i not in usados and j not in ligados:
                self._seguindo[i].append((t, *livres[j]))
                usados.add(i)
                ligados.add(j)
        self._seguindo += [[(t, *livre)] for j, livre in enumerate(livres) if j not in ligados]

    def _encerrar(self, seguidas):
        cena = self.cenas[-1] if not seguidas else max(c for c in self.cenas if c <= seguidas[0][0][0])
        for s in seguidas:
            notas = np.array([p for _, _, p in s])
            certos = np.flatnonzero(notas > CERTEZA)
            if len(certos) < 2:
                continue
            a, b = certos[0], certos[-1]
            if notas[a:b + 1].mean() < 0.6:
                continue
            melhor = a + int(np.argmax(notas[a:b + 1]))
            parte = float(np.percentile([c[3] - c[1] for _, c, _ in s[a:b + 1]], 90)) / self._menor_lado
            self._prontas.append({"cena": cena, "sobe": s[a][0], "fim": s[b][0], "nota": float(np.sort(notas)[-4:].mean()),
                                  "capa": s[melhor][0], "caixa": s[melhor][1].tolist(), "parte": parte, "pessoas": 1,
                                  "quando": {t: c for t, c, _ in s[a:b + 1]}})

    def ondas(self, acabou=True):
        """As ondas ate agora, em ordem. Antes do fim, so as que ja nao podem mudar."""
        if acabou:
            self._encerrar(self._seguindo)
            self._seguindo = []
        juntas = []
        for o in sorted(self._prontas, key=lambda o: (o["sobe"], -o["nota"])):
            for j in reversed(juntas):
                ao_mesmo_tempo = o["sobe"] - j["sobe"] < ANTES and o["sobe"] <= j["fim"]
                continuacao = 0 <= o["sobe"] - j["fim"] <= 2 and 0.5 < _tamanho(o) / _tamanho(j) < 2
                pedaco = o["fim"] <= j["fim"] + 0.5 and o["fim"] - o["sobe"] <= 1  # a mesma pessoa, vista em dois pedacos
                if o["cena"] == j["cena"] and (ao_mesmo_tempo or continuacao or pedaco):
                    if o["nota"] > j["nota"]:
                        j.update({k: o[k] for k in ("nota", "capa", "caixa")})
                    j["parte"] = max(j["parte"], o["parte"])
                    j["pessoas"] += _outra_pessoa(o, j)
                    j["quando"] = j["quando"] | o["quando"]
                    j["fim"] = max(j["fim"], o["fim"])
                    break
            else:
                juntas.append(dict(o))
        if not acabou:
            limite = min([self._agora] + [s[0][0] for s in self._seguindo]) - BURACO - 0.5
            juntas = [o for o in juntas if o["fim"] < limite]
        return [self._trecho(o) for o in juntas]

    def gente(self):
        """As pessoas em pe juntas, da esquerda para a direita. So depois de `ondas()`."""
        juntos = []
        for o in sorted(self._prontas, key=lambda o: -len(o["quando"])):
            if o["parte"] >= MENOR_PESSOA and all(_outra_pessoa(o, j) for j in juntos):
                juntos.append(o)
        if not juntos:
            return []
        # um instante em que apareca o maximo de gente, para as imagens da escolha combinarem
        t = max(juntos[0]["quando"], key=lambda t: sum(t in o["quando"] for o in juntos))
        lista = [{"capa": t, "caixa": o["quando"][t].tolist()} if t in o["quando"] else {"capa": o["capa"], "caixa": o["caixa"]}
                 for o in juntos]
        return sorted(lista, key=lambda g: g["caixa"][0] + g["caixa"][2])

    def _trecho(self, o):
        """Onde cortar para analisar: do pouco antes da subida ate o fim da onda, sem sair da cena."""
        depois = [c for c in self.cenas if c > o["cena"]]
        inicio = max(o["sobe"] - ANTES, o["cena"])
        fim = min([inicio + TRECHO, max(o["fim"] + 1.5, inicio + 3)] + depois[:1])
        return {**{k: v for k, v in o.items() if k != "quando"}, "inicio": inicio, "termina": fim, "ja_em_pe": o["sobe"] - o["cena"] < 0.5,
                "pequena": o["parte"] < MENOR_PESSOA}


def _outra_pessoa(a, b):
    """Em pe nos mesmos instantes e em lugares separados. Senao pode ser a mesma, achada duas vezes (corpo todo e so o
    tronco) ou que sumiu na espuma e voltou."""
    juntas = a["quando"].keys() & b["quando"].keys()
    separadas = sum(_em_cima(a["quando"][t], b["quando"][t]) < 0.2 for t in juntas)
    return bool(separadas >= 3 and separadas >= 0.8 * len(juntas))


def _em_cima(a, b):
    """Quanto da caixa menor esta dentro da outra."""
    comum = np.prod(np.clip(np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2]), 0, None))
    return comum / max(min(np.prod(a[2:] - a[:2]), np.prod(b[2:] - b[:2])), 1)


def _tamanho(onda):
    x0, y0, x1, y1 = onda["caixa"]
    return max(x1 - x0, y1 - y0, 1)


def recortar(imagem, caixa):
    """Quadrado de RECORTE pixels em volta da pessoa, com um pouco da agua em volta."""
    alt, larg = imagem.shape[:2]
    lado = max(caixa[2] - caixa[0], caixa[3] - caixa[1], MENOR * max(alt, larg)) * FOLGA
    menos = int(lado / RECORTE)  # reduz antes, para nao serrilhar
    if menos > 1:
        imagem = cv2.resize(imagem, (larg // menos, alt // menos), interpolation=cv2.INTER_AREA)
        caixa, lado = np.asarray(caixa) / menos, lado / menos
    e = RECORTE / lado
    mover = np.float32([[e, 0, RECORTE / 2 - (caixa[0] + caixa[2]) / 2 * e], [0, e, RECORTE / 2 - (caixa[1] + caixa[3]) / 2 * e]])
    return cv2.warpAffine(imagem, mover, (RECORTE, RECORTE), flags=cv2.INTER_LINEAR, borderValue=(114, 114, 114))


class Olheiro:
    """No computador, faz o que o web/modelo.js faz no navegador: acha as pessoas e da a nota de cada uma."""

    def __init__(self, pasta="modelos", modelo=MODELO):
        from ultralytics import YOLO

        self._pessoas = YOLO(Path(pasta) / "yolo26n-pose.pt")
        self._surfando = cv2.dnn.readNetFromONNX(str(modelo))

    def __call__(self, imagem):
        caixas = self._pessoas(imagem, conf=CONFIANCA, imgsz=LADO, verbose=False)[0].boxes.xyxy.cpu().numpy()
        if not len(caixas):
            return []
        lote = np.stack([recortar(imagem, c)[:, :, ::-1].transpose(2, 0, 1) for c in caixas]).astype(np.float32) / 255
        self._surfando.setInput(lote)
        return list(zip(caixas, self._surfando.forward().ravel()))


def procurar(caminho, olhar, avisar=lambda fracao: None):
    """Acha as ondas do video. olhar(imagem) devolve [(caixa, nota)]."""
    cap = cv2.VideoCapture(str(caminho))
    if not cap.isOpened():
        raise ValueError(f"Nao consegui abrir o video: {caminho}")
    fps, total = cap.get(cv2.CAP_PROP_FPS) or 30.0, cap.get(cv2.CAP_PROP_FRAME_COUNT)
    busca, i, proximo = Busca(), 0, 0
    while cap.grab():
        if i / fps >= proximo / POR_SEGUNDO:
            ok, quadro = cap.retrieve()
            if ok:
                busca.juntar(proximo / POR_SEGUNDO, olhar(quadro), quadro)
            proximo += 1
            avisar(i / max(total, 1))
        i += 1
    return busca.ondas()

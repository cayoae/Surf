"""Desenha o resultado: esqueleto da pessoa, ghost, zona ideal na onda e linha do tempo."""
import shutil
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .fases import suavizar
from .percepcao import ESQUELETO

LARGURA, ALTURA, RODAPE = 1280, 720, 130
PESSOA, GHOST, ZONA, FUNDO = (255, 255, 255), (90, 230, 120), (255, 200, 60), (16, 24, 32)
CORES_FASE = {0: (90, 150, 220), 1: (255, 190, 60), 2: (90, 230, 120)}
NOMES_FASE = {0: "deitado", 1: "subindo", 2: "em pé"}


def _fonte(tamanho):
    return ImageFont.load_default(tamanho)


def _ghost_no_tempo(exemplo, espelhar, segundos):
    """Pose do exemplo (em corpos) no instante dado desde o inicio da subida."""
    i = np.clip(segundos * exemplo.fps, 0, len(exemplo.poses) - 1)
    a, b = int(np.floor(i)), int(np.ceil(i))
    pose = exemplo.poses[a] * (1 - (i - a)) + exemplo.poses[b] * (i - a)
    return pose * np.array([-1, 1]) if espelhar else pose


def _membros(d, pontos, cor, largura, validos=None):
    for a, b in ESQUELETO:
        if validos is None or (validos[a] and validos[b]):
            d.line([tuple(pontos[a]), tuple(pontos[b])], fill=cor, width=largura)
    for j in range(5, 17):
        if validos is None or validos[j]:
            x, y = pontos[j]
            r = largura * 0.7
            d.ellipse([x - r, y - r, x + r, y + r], fill=cor)


class Desenhista:
    def __init__(self, trilha, corpo, fases, onda, referencia):
        self.t, self.f, self.o, self.ref = trilha, fases, onda, referencia
        n = len(corpo)
        vis = np.flatnonzero(trilha.visivel)
        c = trilha.caixas
        # Camera que segue o surfista, suave e com zoom constante em corpos.
        serie = np.stack([(c[:, 0] + c[:, 2]) / 2, c[:, 3], corpo], axis=1)
        raio = max(1, int(trilha.fps * 0.4))
        self.camera = np.stack(
            [np.interp(np.arange(n), vis, suavizar(serie[:, k], raio)[vis]) for k in range(3)], axis=1
        )
        self.corpo = corpo
        self.exemplo = None
        if referencia and fases.em_pe is not None:
            from .referencia import normalizar

            escolha = referencia.escolher_ghost(normalizar(trilha, corpo)[fases.em_pe])
            if escolha:
                self.exemplo, self.espelhar = escolha

    def segundos(self, i):
        """Tempo real desde o inicio da subida (ou alinhado pelo momento em que ficou em pe)."""
        if self.f.inicio_subida is not None:
            return (i - self.f.inicio_subida) / self.t.fps
        if self.f.em_pe is not None and self.exemplo is not None:
            return self.exemplo.em_pe / self.exemplo.fps + (i - self.f.em_pe) / self.t.fps
        return None

    def quadro(self, imagem, i):
        cx, base, corpo = self.camera[i]
        alt_vista = max(corpo * 3.0, 60)
        escala = ALTURA / alt_vista
        x0, y0 = cx - LARGURA / escala / 2, base - corpo * 1.9
        m = np.array([[escala, 0, -x0 * escala], [0, escala, -y0 * escala]])
        vista = cv2.warpAffine(imagem, m, (LARGURA, ALTURA), flags=cv2.INTER_CUBIC, borderValue=FUNDO[::-1])
        tela = Image.new("RGB", (LARGURA, ALTURA + RODAPE), FUNDO)
        tela.paste(Image.fromarray(cv2.cvtColor(vista, cv2.COLOR_BGR2RGB)), (0, 0))
        camada = Image.new("RGBA", tela.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)

        def para_tela(p):
            return (np.asarray(p, float) - [x0, y0]) * escala

        if self.t.visivel[i]:
            self._zona(d, i, para_tela)
            centro = np.array([(self.t.caixas[i, 0] + self.t.caixas[i, 2]) / 2, self.t.caixas[i, 3]])
            s = self.segundos(i)
            if self.exemplo is not None and s is not None and 0 <= s <= len(self.exemplo.poses) / self.exemplo.fps + 0.3:
                pose = _ghost_no_tempo(self.exemplo, self.espelhar, s)
                _membros(d, para_tela(centro + pose * [1, -1] * self.corpo[i]), GHOST + (170,), 13)
            p = self.t.pontos[i]
            validos = p[:, 2] > 0.3
            if not self.f.pernas_confiaveis[i]:
                validos[11:] = False  # nao desenha perna que o modelo inventou
            _membros(d, para_tela(p[:, :2]), PESSOA + (255,), 5, validos)
        tela = Image.alpha_composite(tela.convert("RGBA"), camada)
        d = ImageDraw.Draw(tela)
        self._rodape(d, i)
        return cv2.cvtColor(np.array(tela.convert("RGB")), cv2.COLOR_RGB2BGR)

    def _zona(self, d, i, para_tela):
        """Faixa amarela: onde os experientes estao, em relacao a espuma, quando ficam em pe."""
        faixa = self.ref.faixa("dist_espuma") if self.ref else None
        e, dir_ = self.o.dist_esq[i], self.o.dist_dir[i]
        perto = np.fmin(e, dir_)
        if faixa is None or not np.isfinite(perto) or self.f.rotulo[i] not in (1, 2):
            return
        lado = 1 if dir_ == perto else -1
        x = (self.t.caixas[i, 0] + self.t.caixas[i, 2]) / 2
        y, corpo = self.t.caixas[i, 3], self.corpo[i]
        borda = x + lado * perto * corpo
        a = para_tela([borda - lado * faixa[1] * corpo, y + 0.05 * corpo])
        b = para_tela([borda - lado * faixa[0] * corpo, y + 0.17 * corpo])
        d.rectangle([min(a[0], b[0]) - 4, a[1], max(a[0], b[0]) + 4, b[1]], fill=ZONA + (190,))

    def _rodape(self, d, i):
        x0, x1 = 120, LARGURA - 30
        n = len(self.f.rotulo)
        X = lambda q: x0 + (x1 - x0) * q / n
        d.text((20, ALTURA + 18), "Você", font=_fonte(24), fill=PESSOA)
        d.text((20, ALTURA + 58), "Ideal", font=_fonte(24), fill=GHOST)
        for q, r in enumerate(self.f.rotulo):
            if r in CORES_FASE:
                d.rectangle([X(q), ALTURA + 16, X(q + 1), ALTURA + 46], fill=CORES_FASE[r])
        if self.exemplo is not None:
            passo = self.exemplo.em_pe / self.exemplo.fps
            for q in range(n):
                s = self.segundos(q)
                fase = 0 if s < 0 else 1 if s < passo else 2
                if s <= len(self.exemplo.poses) / self.exemplo.fps + 0.3:
                    d.rectangle([X(q), ALTURA + 56, X(q + 1), ALTURA + 86], fill=CORES_FASE[fase])
        d.line([X(i), ALTURA + 10, X(i), ALTURA + 92], fill=(255, 255, 255), width=3)
        x = x0
        for fase, nome in NOMES_FASE.items():
            d.rectangle([x, ALTURA + 102, x + 16, ALTURA + 118], fill=CORES_FASE[fase])
            d.text((x + 24, ALTURA + 98), nome, font=_fonte(19), fill=(200, 210, 220))
            x += 130
        d.rectangle([x, ALTURA + 102, x + 16, ALTURA + 118], fill=ZONA)
        d.text((x + 24, ALTURA + 98), "onde os experientes ficam em relação à espuma", font=_fonte(19), fill=(200, 210, 220))


def gravar(quadros, desenhista, caminho, velocidade=0.5):
    """Grava em camera lenta (metade da velocidade) para dar tempo de ver."""
    fps = max(desenhista.t.fps * velocidade, 1)
    tamanho = (LARGURA, ALTURA + RODAPE)
    if shutil.which("ffmpeg"):
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{tamanho[0]}x{tamanho[1]}",
               "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(caminho)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
            for i, q in enumerate(quadros):
                p.stdin.write(desenhista.quadro(q, i).tobytes())
        if p.returncode:
            raise RuntimeError("ffmpeg nao conseguiu gravar o video")
        return
    saida = cv2.VideoWriter(str(caminho), cv2.VideoWriter_fourcc(*"mp4v"), fps, tamanho)
    for i, q in enumerate(quadros):
        saida.write(desenhista.quadro(q, i))
    saida.release()

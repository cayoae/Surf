"""Desenha o resultado: esqueleto da pessoa, ghost, distancia ate a espuma e linha do tempo."""
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .fases import suavizar
from .percepcao import ESQUELETO

LARGURA, ALTURA, RODAPE = 1280, 720, 130
PESSOA, GHOST, FORA, FUNDO = (255, 255, 255), (90, 230, 120), (255, 95, 80), (16, 24, 32)
ESPUMA = (207, 227, 221)
CORES_FASE = {0: (90, 150, 220), 1: (255, 190, 60), 2: (207, 227, 221)}  # verde e so o surfista experiente
NOMES_FASE = {0: "deitado", 1: "subindo", 2: "em pé"}


DESFECHOS = {"caiu": "Em pé por {} s, e caiu", "em_pe": "Em pé até onde o vídeo mostra: {} s", "saiu": "Em pé por {} s, até sair da imagem",
             "sumiu": "Em pé por {} s, até sumir do vídeo"}
TITULOS = {"tarde": "TARDE", "cedo": "CEDO OU LONGE DO PICO", "na_hora": "NA HORA"}


@lru_cache
def _fonte(tamanho):
    # A fonte padrao do Pillow nao tem acentos. A DejaVu e livre para distribuir.
    return ImageFont.truetype(str(Path(__file__).with_name("DejaVuSans.ttf")), tamanho)


def _ghost_no_tempo(exemplo, espelhar, segundos):
    """(pose em corpos, pontos a desenhar) no instante dado desde o inicio da subida."""
    i = np.clip(segundos * exemplo.fps, 0, len(exemplo.poses) - 1)
    a, b = int(np.floor(i)), int(np.ceil(i))
    pose = exemplo.poses[a] * (1 - (i - a)) + exemplo.poses[b] * (i - a)
    validos = np.ones(17, bool)
    validos[11 + 2:] = exemplo.pernas[a] and exemplo.pernas[b]  # joelhos e tornozelos
    return (pose * np.array([-1, 1]) if espelhar else pose), validos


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
    def __init__(self, trilha, corpo, fases, onda, referencia, resultado=None):
        self.t, self.f, self.o, self.ref = trilha, fases, onda, referencia
        self.titulo = self._titulo(resultado or {})
        self.canto = None  # do letreiro; decidido no primeiro quadro, para nao cobrir a pessoa
        self.tarde = (resultado or {}).get("momento") == "tarde"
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

    def _titulo(self, resultado):
        """[(texto, cor)] do quadro no canto do video."""
        linhas = []
        momento = resultado.get("momento")
        if momento:
            linhas.append((TITULOS[momento], GHOST if momento == "na_hora" else FORA))
        tempo = resultado.get("medidas", {}).get("tempo_subida")
        faixa = self.ref.faixa("tempo_subida") if self.ref else None
        if tempo is not None and faixa:
            fora = resultado["comparacao"]["tempo_subida"] == "acima"
            texto = f"Subiu em {tempo:.1f} s (experientes: {faixa[0]:.1f} a {faixa[1]:.1f} s)".replace(".", ",")
            linhas.append((texto, FORA if fora else PESSOA))
        fim = resultado.get("desfecho")
        if fim and fim["situacao"] in DESFECHOS:
            texto = DESFECHOS[fim["situacao"]].format(f"{fim['segundos']:.1f}".replace(".", ","))
            linhas.append((texto, FORA if fim["situacao"] == "caiu" else PESSOA))
        if resultado.get("comparacao", {}).get("olhar") == "acima":
            linhas.append(("Olhando para baixo", FORA))
        return linhas

    def _ghost_visivel(self, i):
        """O ghost fica parado em pe ate meio segundo depois de a pessoa ficar em pe."""
        s = self.segundos(i)
        if self.exemplo is None or s is None or s < 0:
            return False
        limite = len(self.exemplo.poses) / self.exemplo.fps
        if self.f.em_pe is not None:
            limite = max(limite, self.segundos(self.f.em_pe) + 0.5)
        return s <= limite

    def segundos(self, i):
        """Tempo real desde o inicio da subida (ou alinhado pelo momento em que ficou em pe)."""
        if self.f.inicio_subida is not None:
            return (i - self.f.inicio_subida) / self.t.fps
        if self.f.em_pe is not None and self.exemplo is not None:
            return self.exemplo.em_pe / self.exemplo.fps + (i - self.f.em_pe) / self.t.fps
        return None

    def linha_do_tempo(self):
        """Fases em [fase, primeiro quadro, quadro seguinte ao ultimo], para a pagina desenhar a linha do tempo dela."""
        voce = [int(r) if r in NOMES_FASE else None for r in self.f.rotulo]
        curto = round(0.2 * self.t.fps)  # sumico rapido no meio de uma fase nao vira buraco
        trechos = []
        for q, fase in enumerate(voce):
            if fase is None:
                continue
            if trechos and trechos[-1][0] == fase and q - trechos[-1][2] <= curto:
                trechos[-1][2] = q + 1
            else:
                trechos.append([fase, q, q + 1])
        experiente = []
        for q in range(len(voce)):
            fase = self._fase_do_ghost(q)
            if fase is None:
                continue
            if experiente and experiente[-1][0] == fase:
                experiente[-1][2] = q + 1
            else:
                experiente.append([fase, q, q + 1])
        subida = self.exemplo.em_pe / self.exemplo.fps if experiente else None
        return dict(quadros=len(voce), voce=trechos, experiente=experiente, subida_experiente=subida)

    def _fase_do_ghost(self, q):
        s = self.segundos(q) if self.exemplo is not None else None
        if s is None or (s >= 0 and not self._ghost_visivel(q)):
            return None
        return 0 if s < 0 else 1 if s < self.exemplo.em_pe / self.exemplo.fps else 2

    def quadro(self, imagem, i, limpo=False):
        """limpo: so o video e os esqueletos, sem letreiro nem linha do tempo (a pagina mostra os dois do jeito dela)."""
        alto, largo = imagem.shape[:2]
        x0, y0, escala = self._vista(i, largo, alto)
        if self.canto is None and not limpo:
            self.canto = self._canto_livre(largo, alto)
        m = np.array([[escala, 0, -x0 * escala], [0, escala, -y0 * escala]])
        vista = cv2.warpAffine(imagem, m, (LARGURA, ALTURA), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        tela = Image.new("RGB", (LARGURA, ALTURA + RODAPE), FUNDO)
        tela.paste(Image.fromarray(cv2.cvtColor(vista, cv2.COLOR_BGR2RGB)), (0, 0))
        camada = Image.new("RGBA", tela.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)

        def para_tela(p):
            return (np.asarray(p, float) - [x0, y0]) * escala

        if self.t.visivel[i]:
            self._espuma(d, i, para_tela)
            centro = np.array([(self.t.caixas[i, 0] + self.t.caixas[i, 2]) / 2, self.t.caixas[i, 3]])
            if self._ghost_visivel(i):
                pose, vale = _ghost_no_tempo(self.exemplo, self.espelhar, self.segundos(i))
                _membros(d, para_tela(centro + pose * [1, -1] * self.corpo[i]), GHOST + (170,), 13, vale)
            p = self.t.pontos[i]
            validos = p[:, 2] > 0.3
            if not self.f.pernas_confiaveis[i]:
                validos[11:] = False  # nao desenha perna que o modelo inventou
            _membros(d, para_tela(p[:, :2]), PESSOA + (255,), 5, validos)
        camada.paste((0, 0, 0, 0), (0, ALTURA, LARGURA, ALTURA + RODAPE))  # nada invade a linha do tempo
        if not limpo:
            self._cabecalho(d)
        tela = Image.alpha_composite(tela.convert("RGBA"), camada)
        if limpo:
            return cv2.cvtColor(np.array(tela.convert("RGB").crop((0, 0, LARGURA, ALTURA))), cv2.COLOR_RGB2BGR)
        d = ImageDraw.Draw(tela)
        self._rodape(d, i)
        return cv2.cvtColor(np.array(tela.convert("RGB")), cv2.COLOR_RGB2BGR)

    def _espuma(self, d, i, para_tela):
        """Seta do surfista ate a espuma mais proxima: clara = distancia de experiente; vermelha = fora dela."""
        esq, dir_ = self.o.dist_esq[i], self.o.dist_dir[i]
        perto = np.fmin(esq, dir_)
        if self.ref is None or not np.isfinite(perto) or self.f.rotulo[i] not in (1, 2):
            return
        # Espuma perto e bom, menos quando a onda ja quebrou em volta (tarde).
        boa = self.ref.comparar("dist_espuma", perto) == "dentro" and not self.tarde
        cor = ESPUMA if boa else FORA
        lado = 1 if dir_ == perto else -1
        y = self.t.caixas[i, 3] + 0.12 * self.corpo[i]
        x = (self.t.caixas[i, 0] + self.t.caixas[i, 2]) / 2  # a distancia conta do meio do corpo
        a, b = para_tela([x, y]), para_tela([x + lado * perto * self.corpo[i], y])
        d.line([tuple(a), tuple(b)], fill=cor + (255,), width=5)
        d.line([b[0], b[1] - 16, b[0], b[1] + 16], fill=cor + (255,), width=5)
        texto = "espuma colada" if perto < 0.35 else f"espuma a {perto:.1f} corpo".replace(".", ",")
        d.text((b[0] + 12 * lado, b[1] + 20), texto, font=_fonte(22), fill=cor + (255,), anchor="la" if lado > 0 else "ra",
               stroke_width=3, stroke_fill=FUNDO + (255,))

    def _vista(self, i, largo, alto):
        """(x0, y0, escala): o pedaco da imagem que aparece na tela no quadro i."""
        cx, base, corpo = self.camera[i]
        alt_vista = min(max(corpo * 3.0, 60), alto, largo * ALTURA / LARGURA)
        escala = ALTURA / alt_vista
        # Perto da borda a camera para, em vez de mostrar faixa preta.
        return np.clip(cx - LARGURA / escala / 2, 0, largo - LARGURA / escala), np.clip(base - corpo * 1.9, 0, alto - alt_vista), escala

    def _canto_livre(self, largo, alto):
        """Canto (x, y) do letreiro que menos cobre a pessoa ao longo do video. Empate: em cima, a esquerda."""
        largura, altura = self._tamanho_do_letreiro()
        pessoa = []
        for i in np.flatnonzero(self.t.visivel):
            x0, y0, escala = self._vista(i, largo, alto)
            pessoa.append((self.t.caixas[i] - [x0, y0, x0, y0]) * escala)
        pessoa = np.array(pessoa)

        def coberto(canto):
            x, y = canto
            dx = np.minimum(pessoa[:, 2], x + largura) - np.maximum(pessoa[:, 0], x)
            dy = np.minimum(pessoa[:, 3], y + altura) - np.maximum(pessoa[:, 1], y)
            return (np.maximum(dx, 0) * np.maximum(dy, 0)).sum()

        cantos = [(x, y) for y in (20, ALTURA - 20 - altura) for x in (20, LARGURA - 20 - largura)]
        return min(cantos, key=coberto) if len(pessoa) else cantos[0]

    def _fontes_do_letreiro(self):
        return [_fonte(38 if k == 0 and len(self.titulo) > 1 else 24) for k in range(len(self.titulo))]

    def _tamanho_do_letreiro(self):
        fontes = self._fontes_do_letreiro()
        return 40 + max((f.getlength(t) for (t, _), f in zip(self.titulo, fontes)), default=0), 16 + sum(f.size + 14 for f in fontes)

    def _cabecalho(self, d):
        if not self.titulo:
            return
        (x, y), (largura, altura) = self.canto, self._tamanho_do_letreiro()
        d.rounded_rectangle([x, y, x + largura, y + altura], 12, fill=FUNDO + (215,))
        y += 12
        for (texto, cor), f in zip(self.titulo, self._fontes_do_letreiro()):
            d.text((x + 20, y), texto, font=f, fill=cor + (255,))
            y += f.size + 14

    def _rodape(self, d, i):
        x0, x1 = 120, LARGURA - 30
        n = len(self.f.rotulo)
        X = lambda q: x0 + (x1 - x0) * q / n
        d.text((20, ALTURA + 18), "Você", font=_fonte(24), fill=PESSOA)
        d.text((20, ALTURA + 58), "Ideal", font=_fonte(24), fill=GHOST)
        for q, r in enumerate(self.f.rotulo):
            if r in CORES_FASE:
                d.rectangle([X(q), ALTURA + 16, X(q + 1), ALTURA + 46], fill=CORES_FASE[r])
        for q in range(n):
            fase = self._fase_do_ghost(q)
            if fase is not None:
                d.rectangle([X(q), ALTURA + 56, X(q + 1), ALTURA + 86], fill=CORES_FASE[fase])
        d.line([X(i), ALTURA + 10, X(i), ALTURA + 92], fill=(255, 255, 255), width=3)
        x = x0
        for fase, nome in NOMES_FASE.items():
            d.rectangle([x, ALTURA + 102, x + 16, ALTURA + 118], fill=CORES_FASE[fase])
            d.text((x + 24, ALTURA + 98), nome, font=_fonte(19), fill=(200, 210, 220))
            x += 130
        d.text((x1, ALTURA + 98), "branco = você    verde = surfista experiente", font=_fonte(19), fill=(200, 210, 220),
               anchor="ra")


def ffmpeg():
    """Caminho do ffmpeg: o do sistema ou o que vem com o pacote imageio-ffmpeg (Windows). None = nao ha."""
    achado = shutil.which("ffmpeg")
    if achado is None:
        try:
            import imageio_ffmpeg

            achado = imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            pass
    return achado


def gravar(quadros, desenhista, caminho, velocidade, avisar=lambda fracao: None):
    """velocidade: 0.5 grava na metade da velocidade real."""
    fps = max(desenhista.t.fps * velocidade, 1)
    tamanho = (LARGURA, ALTURA + RODAPE)
    programa = ffmpeg()
    if programa:
        cmd = [programa, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{tamanho[0]}x{tamanho[1]}",
               "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(caminho)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
            for i, q in enumerate(quadros):
                avisar(i / len(quadros))
                p.stdin.write(desenhista.quadro(q, i).tobytes())
        if p.returncode:
            raise RuntimeError("ffmpeg nao conseguiu gravar o video")
        return
    saida = cv2.VideoWriter(str(caminho), cv2.VideoWriter_fourcc(*"mp4v"), fps, tamanho)
    for i, q in enumerate(quadros):
        saida.write(desenhista.quadro(q, i))
    saida.release()

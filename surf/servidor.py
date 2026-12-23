"""Servidor local da tela: recebe o video, poe na fila de analise e entrega o resultado.

Cada envio vira uma pasta em videos/<id>/ com trecho.mp4, resultado.mp4 e info.json.
"""
import json
import logging
import queue
import re
import secrets
import subprocess
import threading
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, cli, jsonify, request, send_file

from .analise import processar
from .percepcao import DetectorYolo, PessoaPequena
from .relatorio import pessoa_pequena
from .video import ffmpeg

TELA = Path(__file__).parent.parent / "tela" / "index.html"
TRECHO_MINIMO, TRECHO_MAXIMO = 1.5, 15.0  # segundos reais; o take-off inteiro cabe em 5
TAMANHO_MAXIMO = 4 * 1024**3
OPINIOES = ("cedo", "na_hora", "tarde", "nao_sei")
SEM_SURFISTA = "Não encontrei nenhum surfista neste trecho. Tente outro trecho, ou um vídeo em que a pessoa apareça maior."


def cortar(origem, destino, inicio, fim):
    """Guarda so o trecho, num formato que o navegador toca. Resolve video de celular: 4K, girado, HEVC."""
    programa = ffmpeg()
    if programa is None:
        raise RuntimeError("Falta o ffmpeg. Rode: pip install imageio-ffmpeg")
    lado = "scale='if(gt(iw,ih),min(1920,iw),-2)':'if(gt(iw,ih),-2,min(1920,ih))'"
    cmd = [programa, "-v", "error", "-y", "-ss", str(inicio), "-i", str(origem), "-t", str(fim - inicio), "-an",
           "-vf", f"{lado},scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(destino)]
    feito = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
    if feito.returncode or not destino.exists() or destino.stat().st_size < 1000:
        logging.warning("ffmpeg: %s", feito.stderr[-500:])
        raise ValueError("Não consegui abrir este vídeo. O arquivo pode estar incompleto, ou o trecho fica depois do fim.")


class Fila:
    """Analisa um video por vez, em segundo plano."""

    def __init__(self, pasta, modelos):
        self.pasta, self.modelos = Path(pasta), modelos
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.detector = None
        self.trava = threading.RLock()  # no Windows nao se troca um arquivo que outro esta lendo
        self.andamento = {}  # id -> (etapa, fracao); so enquanto trabalha
        self.pedidos = queue.Queue()
        for info in self.todos():
            if info["estado"] == "trabalhando":  # o programa foi fechado no meio
                self.mudar(info["id"], estado="erro", erro="A análise foi interrompida. Envie o vídeo de novo.")
        threading.Thread(target=self._trabalhar, daemon=True).start()

    def arquivo(self, id_, nome):
        return self.pasta / id_ / nome

    def ler(self, id_):
        with self.trava:
            try:
                return json.loads(self.arquivo(id_, "info.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None

    def mudar(self, id_, **novo):
        with self.trava:
            info = {**(self.ler(id_) or {"id": id_}), **novo}
            provisorio = self.arquivo(id_, "info.tmp")
            provisorio.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
            provisorio.replace(self.arquivo(id_, "info.json"))
        return info

    def todos(self):
        infos = [self.ler(p.parent.name) for p in self.pasta.glob("*/info.json")]
        return sorted((i for i in infos if i), key=lambda i: i["enviado"], reverse=True)

    def por_na_fila(self, id_):
        self.andamento[id_] = ("na fila", 0.0)
        self.pedidos.put(id_)

    def _trabalhar(self):
        while True:
            id_ = self.pedidos.get()
            try:
                self._analisar(id_)
            except Exception:
                logging.exception("analise %s", id_)
                self.mudar(id_, estado="erro", erro="Algo deu errado na análise. Os detalhes estão na janela do programa.")
            self.andamento.pop(id_, None)

    def _analisar(self, id_):
        def avisar(etapa, fracao):
            self.andamento[id_] = (etapa, fracao)

        if self.detector is None:
            avisar("preparando o programa", 0.0)
            self.detector = DetectorYolo(self.modelos)
        info = self.ler(id_)
        try:
            resultado = processar(self.arquivo(id_, "trecho.mp4"), self.detector, self.arquivo(id_, "resultado.mp4"),
                                  lentidao=info["lentidao"], avisar=avisar)
        except PessoaPequena as e:
            return self.mudar(id_, estado="erro", erro=pessoa_pequena(e.parte))
        if resultado is None:
            self.mudar(id_, estado="erro", erro=SEM_SURFISTA)
        else:
            self.mudar(id_, estado="pronto", resultado=resultado)


def _numero(nome, minimo, maximo):
    try:
        valor = float(request.form[nome])
    except (KeyError, ValueError):
        abort(400, f"Faltou informar: {nome}.")
    if not minimo <= valor <= maximo:  # tambem barra NaN
        abort(400, f"Valor inválido em {nome}.")
    return valor


def criar_app(pasta="videos", modelos="modelos"):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = TAMANHO_MAXIMO
    fila = app.fila = Fila(pasta, modelos)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # a janela fica so com o que interessa a quem usa
    cli.show_server_banner = lambda *a: None

    @app.before_request
    def so_deste_computador():
        # Impede que um site aberto em outra aba use o programa por tras.
        origem = request.headers.get("Origin")
        if request.host.rsplit(":", 1)[0] not in ("localhost", "127.0.0.1"):
            abort(403, "Abra a tela por http://localhost.")
        if origem and origem.split("://")[-1] != request.host:
            abort(403, "Pedido vindo de outro site.")

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def erro(e):
        texto = {404: "Não achei esta análise.", 413: "Vídeo grande demais (o limite é 4 GB)."}.get(e.code, e.description)
        return jsonify(erro=texto), e.code

    def achar(id_):
        info = fila.ler(id_) if re.fullmatch(r"[0-9a-f]{12}", id_) else None
        return info or abort(404)

    def completo(info):
        etapa, fracao = fila.andamento.get(info["id"], (None, None))
        return {**info, "etapa": etapa, "fracao": fracao}

    @app.get("/")
    def pagina():
        return send_file(TELA, max_age=0)

    @app.get("/api/videos")
    def listar():
        return jsonify([
            {"id": i["id"], "nome": i["nome"], "enviado": i["enviado"], "estado": i["estado"],
             "momento": (i.get("resultado") or {}).get("momento")}
            for i in fila.todos()
        ])

    @app.post("/api/videos")
    def enviar():
        arquivo = request.files.get("video")
        if arquivo is None or not arquivo.filename:
            abort(400, "Escolha um vídeo.")
        lentidao = _numero("lentidao", 1, 40)
        inicio, fim = _numero("inicio", 0, 86400), _numero("fim", 0, 86400)
        if not TRECHO_MINIMO <= (fim - inicio) / lentidao <= TRECHO_MAXIMO + 0.05:
            abort(400, f"O trecho precisa ter entre {TRECHO_MINIMO:.1f} e {TRECHO_MAXIMO:.0f} segundos.".replace(".", ",", 1))
        id_ = secrets.token_hex(6)
        fila.arquivo(id_, "").mkdir()
        original = fila.arquivo(id_, "original")
        try:
            arquivo.save(original)
            cortar(original, fila.arquivo(id_, "trecho.mp4"), inicio, fim)
        except ValueError as e:
            fila.arquivo(id_, "trecho.mp4").unlink(missing_ok=True)
            original.unlink(missing_ok=True)
            fila.arquivo(id_, "").rmdir()
            abort(400, str(e))
        original.unlink()
        info = fila.mudar(id_, nome=Path(arquivo.filename).name[:120], enviado=datetime.now().isoformat(timespec="seconds"),
                          inicio=inicio, fim=fim, lentidao=lentidao, estado="trabalhando")
        fila.por_na_fila(id_)
        return jsonify(completo(info)), 201

    @app.get("/api/videos/<id_>")
    def ver(id_):
        return jsonify(completo(achar(id_)))

    @app.get("/api/videos/<id_>/<nome>.mp4")
    def tocar(id_, nome):
        achar(id_)
        caminho = fila.arquivo(id_, f"{nome}.mp4")
        if nome not in ("trecho", "resultado") or not caminho.exists():
            abort(404)
        return send_file(caminho.resolve(), mimetype="video/mp4", conditional=True)

    @app.post("/api/videos/<id_>/opiniao")
    def opinar(id_):
        achar(id_)
        dados = request.get_json(silent=True) or {}
        if dados.get("momento") not in OPINIOES:
            abort(400, "Escolha uma das opções.")
        info = fila.mudar(id_, opiniao={"momento": dados["momento"], "comentario": str(dados.get("comentario", ""))[:1000]})
        return jsonify(completo(info))

    return app

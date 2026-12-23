"""Testes do servidor da tela, com a analise trocada por uma de mentira (a de verdade leva minutos)."""
import io
import subprocess
import time

import pytest

from surf import servidor
from surf.video import ffmpeg


@pytest.fixture(scope="module")
def mp4(tmp_path_factory):
    caminho = tmp_path_factory.mktemp("v") / "v.mp4"
    subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "testsrc=s=2560x1440:r=30:d=4", "-pix_fmt", "yuv420p",
                    "-preset", "ultrafast", str(caminho)], check=True)
    return caminho.read_bytes()


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    def processar(caminho, detector, saida, lentidao=1.0, avisar=None):
        avisar("medindo o corpo", 0.5)
        saida.write_bytes(b"x" * 5000)
        return {"momento": "tarde", "respostas": ["TARDE: x"], "nao_medido": [], "medidas": {}, "comparacao": {}, "faixas": {}}

    monkeypatch.setattr(servidor, "processar", processar)
    monkeypatch.setattr(servidor, "DetectorYolo", lambda pasta: object())
    return servidor.criar_app(tmp_path / "videos").test_client()


def enviar(cliente, conteudo, **campos):
    dados = {"inicio": "0", "fim": "3", "lentidao": "1", **campos, "video": (io.BytesIO(conteudo), "onda do João.mov")}
    return cliente.post("/api/videos", data=dados)


def esperar(cliente, id_):
    for _ in range(100):
        v = cliente.get(f"/api/videos/{id_}").json
        if v["estado"] != "trabalhando":
            return v
        time.sleep(0.05)
    raise AssertionError("a analise nao terminou")


def test_envia_analisa_e_guarda_opiniao(cliente, mp4):
    r = enviar(cliente, mp4)
    assert r.status_code == 201
    v = esperar(cliente, r.json["id"])
    assert v["estado"] == "pronto" and v["nome"] == "onda do João.mov"
    url = f"/api/videos/{v['id']}"
    assert cliente.get(f"{url}/resultado.mp4", headers={"Range": "bytes=0-99"}).status_code == 206  # sem isso o video nao avanca
    assert cliente.post(f"{url}/opiniao", json={"momento": "cedo", "comentario": "longe"}).status_code == 200
    assert cliente.get(url).json["opiniao"] == {"momento": "cedo", "comentario": "longe"}
    assert cliente.get("/api/videos").json[0]["momento"] == "tarde"


def test_guarda_so_o_trecho_e_reduz_4k(cliente, mp4):
    import cv2

    id_ = enviar(cliente, mp4, inicio="1", fim="3").json["id"]
    esperar(cliente, id_)
    pasta = cliente.application.fila.arquivo(id_, "")
    assert not (pasta / "original").exists()
    v = cv2.VideoCapture(str(pasta / "trecho.mp4"))
    assert v.get(cv2.CAP_PROP_FRAME_WIDTH) == 1920 and v.get(cv2.CAP_PROP_FRAME_COUNT) == 60


@pytest.mark.parametrize("campos", [dict(fim="0.5"), dict(fim="30"), dict(fim="nan"), dict(lentidao="0"), dict(inicio="50", fim="53")])
def test_recusa_trecho_invalido_sem_deixar_lixo(cliente, mp4, campos):
    r = enviar(cliente, mp4, **campos)
    assert r.status_code == 400 and r.json["erro"]
    assert list(cliente.application.fila.pasta.iterdir()) == []


def test_recusa_arquivo_que_nao_e_video(cliente):
    r = enviar(cliente, b"isto nao e um video" * 100)
    assert r.status_code == 400 and "abrir este vídeo" in r.json["erro"]


def test_sem_surfista_explica(cliente, mp4, monkeypatch):
    monkeypatch.setattr(servidor, "processar", lambda *a, **k: None)
    v = esperar(cliente, enviar(cliente, mp4).json["id"])
    assert v["estado"] == "erro" and "nenhum surfista" in v["erro"]


def test_so_atende_este_computador(cliente):
    assert cliente.get("/").status_code == 200
    assert cliente.get("/", headers={"Host": "site-ruim.com"}).status_code == 403
    assert cliente.post("/api/videos", headers={"Origin": "https://site-ruim.com"}).status_code == 403
    assert cliente.get("/api/videos/..%2f..%2fetc/trecho.mp4").status_code == 404


def test_analise_interrompida_vira_erro(tmp_path):
    fila = servidor.Fila(tmp_path, "modelos")
    (tmp_path / "abc").mkdir()
    fila.mudar("abc", nome="x", enviado="2026-01-01", estado="trabalhando")
    assert servidor.Fila(tmp_path, "modelos").ler("abc")["estado"] == "erro"

"""Testes da busca de ondas: as notas de cada pessoa sao inventadas, entao sabemos quais ondas existem."""
import json

import numpy as np
import pytest

from surf import busca as B
from surf.percepcao import Trilha, _e_o_alvo

MAR, AREIA = np.full((90, 160, 3), (160, 110, 40), np.uint8), np.full((90, 160, 3), (120, 190, 220), np.uint8)


def pessoa(x, nota, altura=80):
    return np.array([x, 300, x + altura / 2, 300 + altura], float), nota


def procurar(duracao, quem, cena=lambda t: MAR):
    """quem(t) -> pessoas que aparecem no segundo t."""
    b = B.Busca()
    for i in range(int(duracao * B.POR_SEGUNDO)):
        t = i / B.POR_SEGUNDO
        b.juntar(t, quem(t), cena(t))
    return b


def surfa(t, inicio, fim, x=100, passo=20, **k):
    """Remando ate `inicio`, em pe ate `fim`."""
    return [pessoa(x + passo * (t - inicio), 0.95 if t >= inicio else 0.05, **k)] if inicio - 4 <= t <= fim else []


def test_acha_cada_onda_e_o_trecho_inclui_a_subida():
    ondas = procurar(60, lambda t: surfa(t, 10, 18) + surfa(t, 40, 45)).ondas()
    assert [o["sobe"] for o in ondas] == [10, 40] and [o["fim"] for o in ondas] == [18, 45]
    for o in ondas:
        assert o["inicio"] == o["sobe"] - B.ANTES and 3 <= o["termina"] - o["inicio"] <= B.TRECHO and not o["ja_em_pe"]


def test_ignora_quem_nao_surfa_e_engano_de_um_quadro_so():
    def quem(t):
        return [pessoa(900, 0.1), pessoa(100, 0.9 if t == 20 else 0.1)]
    assert procurar(40, quem).ondas() == []


def test_sumir_um_instante_na_espuma_nao_divide_a_onda():
    ondas = procurar(40, lambda t: [] if 12 <= t < 13.5 else surfa(t, 8, 20)).ondas()
    assert len(ondas) == 1 and ondas[0]["fim"] == 20


def test_duas_pessoas_na_mesma_onda_viram_uma_entrada():
    ondas = procurar(40, lambda t: surfa(t, 10, 18) + surfa(t, 11, 16, x=900)).ondas()
    assert len(ondas) == 1 and ondas[0]["pessoas"] == 2


def test_quem_sobe_no_meio_da_onda_de_outro_tem_entrada_propria():
    assert len(procurar(40, lambda t: surfa(t, 5, 25) + surfa(t, 15, 22, x=900)).ondas()) == 2


def test_corte_de_cena_separa_e_limita_o_trecho():
    ondas = procurar(40, lambda t: surfa(t, 5, 30, passo=0), lambda t: MAR if t < 12 else AREIA).ondas()
    assert len(ondas) == 2
    assert ondas[0]["termina"] <= 12 and ondas[1]["inicio"] == 12 and ondas[1]["ja_em_pe"]


def test_entrega_aos_poucos_sem_mudar_de_ideia():
    b, vistas = B.Busca(), []
    quem = lambda t: surfa(t, 10, 18) + surfa(t, 19.5, 24, x=280) + surfa(t, 50, 55)  # noqa: E731
    for i in range(140):
        b.juntar(i / 2, quem(i / 2), MAR)
        agora = b.ondas(acabou=False)
        assert agora[:len(vistas)] == vistas
        vistas = agora
    assert len(vistas) == len(b.ondas()) >= 2


def test_recorte_centraliza_a_pessoa_mesmo_na_borda():
    imagem = np.zeros((720, 1280, 3), np.uint8)
    imagem[300:400, 0:50] = 255
    r = B.recortar(imagem, (0, 300, 50, 400))
    assert r.shape == (B.RECORTE, B.RECORTE, 3)
    assert r[64, 64].min() > 200 and tuple(r[64, 2]) == (114, 114, 114)


def test_modelo_aceita_varias_pessoas_de_uma_vez():
    import cv2

    rede = cv2.dnn.readNetFromONNX(str(B.MODELO))
    rede.setInput(np.random.default_rng(0).random((3, 3, B.RECORTE, B.RECORTE), np.float32))
    notas = rede.forward().ravel()
    assert notas.shape == (3,) and ((0 <= notas) & (notas <= 1)).all()


def test_video_que_nao_abre():
    with pytest.raises(ValueError):
        B.procurar("nao_existe.mp4", lambda q: [])


def test_alvo_escolhe_a_pessoa_da_onda_clicada():
    caixas = np.full((20, 4), np.nan)
    caixas[5:15] = (100, 100, 150, 200)
    t = Trilha(caixas, np.zeros((20, 17, 3)), 15.0, (1280, 720))
    assert _e_o_alvo(t, 10, (105, 105, 150, 200)) and not _e_o_alvo(t, 10, (600, 100, 650, 200))


def test_pessoa_pequena_e_separada_das_outras():
    b = B.Busca()
    for i in range(60):
        t = i / B.POR_SEGUNDO
        b.juntar(t, surfa(t, 5, 10, altura=150) + surfa(t, 18, 23, altura=50), MAR, menor_lado=720)
    assert [(round(o["parte"], 2), o["pequena"]) for o in b.ondas()] == [(0.21, False), (0.07, True)]


def test_analise_recusa_pessoa_pequena_antes_da_parte_demorada():
    from surf.analise import analisar_quadros
    from surf.percepcao import PessoaPequena, resolver

    class Detector:
        def buscar(self, imagem):
            return [(np.array([300, 300, 320, 340], np.float32), np.zeros((17, 3), np.float32))]

        def pose(self, recorte):
            raise AssertionError("nao devia chegar aqui")

    with pytest.raises(PessoaPequena) as e:
        resolver(analisar_quadros([np.full((720, 1280, 3), 90, np.uint8)] * 30, 15.0), Detector())
    assert round(e.value.parte, 3) == round(40 / 720, 3)


def test_duas_pessoas_ao_mesmo_tempo_podem_ser_escolhidas():
    b = procurar(12, lambda t: surfa(t, 5, 10, x=900) + surfa(t, 5.5, 9, x=100))
    assert b.ondas()[0]["pessoas"] == 2
    json.dumps([b.ondas(), b.gente()])  # a pagina recebe assim
    esquerda, direita = b.gente()
    assert esquerda["caixa"][0] < direita["caixa"][0]


def test_a_mesma_pessoa_vista_em_dois_pedacos_nao_vira_duas():
    b = procurar(16, lambda t: surfa(t, 5, 6) + (surfa(t, 7, 11, x=700) if t >= 7 else []))
    assert [o["pessoas"] for o in b.ondas()] == [1] and len(b.gente()) == 1


def test_pessoa_escolhida_que_nao_aparece_nao_vira_outra():
    from surf.percepcao import acompanhar, resolver

    class Detector:
        def buscar(self, imagem):
            return [(np.array([300, 300, 400, 500], np.float32), np.ones((17, 3), np.float32))]

        def pose(self, recorte):
            return []

    quadros, longe = [np.full((720, 1280, 3), 90, np.uint8)] * 30, (10, [900, 300, 1000, 500])
    assert resolver(acompanhar(quadros, 15.0, alvo=longe, so_ele=True), Detector()) is None
    assert resolver(acompanhar(quadros, 15.0, alvo=longe), Detector()) is not None

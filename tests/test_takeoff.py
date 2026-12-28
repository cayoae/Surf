"""Testes com um surfista desenhado: sabemos a resposta certa de cada medida."""
import numpy as np
import pytest

from surf import desfecho as D
from surf import fases as F
from surf import onda as O
from surf import referencia as R
from surf import relatorio
from surf.percepcao import Trilha, ligar_deteccoes

FPS, CORPO = 15.0, 200.0
# (x, altura) de cada ponto em corpos, para as tres posturas.
DEITADO = dict(cabeca=(-.45, .2), ombro=(-.3, .16), cotovelo=(-.35, .05), pulso=(-.4, .02), quadril=(0, .1), joelho=(.25, .06), tornozelo=(.48, .03))
SUBINDO = dict(cabeca=(-.3, .55), ombro=(-.2, .45), cotovelo=(-.22, .25), pulso=(-.24, .03), quadril=(.05, .36), joelho=(-.05, .2), tornozelo=(.12, .02))
EM_PE = dict(cabeca=(-.12, .85), ombro=(-.08, .68), cotovelo=(-.25, .58), pulso=(-.38, .5), quadril=(.04, .42), joelho=(-.08, .22), tornozelo=(.05, .02))


def pose(p, x=640, base=500):
    k = np.zeros((17, 3))
    k[:, 2] = 0.9
    for idx, nome in [((0, 1, 2, 3, 4), "cabeca"), ((5, 6), "ombro"), ((7, 8), "cotovelo"), ((9, 10), "pulso"),
                      ((11, 12), "quadril"), ((13, 14), "joelho"), ((15, 16), "tornozelo")]:
        for i in idx:
            k[i, :2] = x + p[nome][0] * CORPO, base - p[nome][1] * CORPO
    return k


def trilha(posturas, base=500):
    pontos = np.stack([pose(p, base=base) for p in posturas])
    caixas = np.stack([[k[:, 0].min(), k[:, 1].min(), k[:, 0].max(), base] for k in pontos])
    return Trilha(caixas, pontos, FPS, (1280, 720))


def takeoff(deitado=15, subindo=12, em_pe=20):
    return trilha([DEITADO] * deitado + [SUBINDO] * subindo + [EM_PE] * em_pe)


def dividir(t):
    return F.dividir(t, np.full(len(t.caixas), CORPO))


def test_acha_inicio_da_subida_e_momento_em_pe():
    f = dividir(takeoff())
    assert abs(f.inicio_subida - 15) <= 1
    assert abs(f.em_pe - 27) <= 1


def test_nao_inventa_takeoff_se_ja_comeca_em_pe():
    f = dividir(trilha([EM_PE] * 30))
    assert f.em_pe is None and f.inicio_subida is None
    r = relatorio.avaliar(R.medir(f, None, FPS), f, None)
    assert r["momento"] is None and "já começa" in r["nao_medido"][0]


def test_sem_deitado_nao_mede_tempo_mas_acha_em_pe():
    f = dividir(takeoff(deitado=0))
    assert f.inicio_subida is None
    assert abs(f.em_pe - 12) <= 1


def test_pernas_em_cima_dos_bracos_nao_sao_confiaveis():
    t = trilha([EM_PE] * 4)
    t.pontos[1, 13:15, :2] = t.pontos[1, 7:9, :2]
    t.pontos[1, 15:17, :2] = t.pontos[1, 9:11, :2]
    assert F.pernas_confiaveis(t, np.full(4, CORPO)).tolist() == [True, False, True, True]


def cena(espuma=None, n=5):
    """Mar escuro com um bloco branco entre espuma[0] e espuma[1] (pixels)."""
    q = np.full((720, 1280, 3), (90, 70, 20), np.uint8)
    if espuma:
        q[380:560, espuma[0]:espuma[1]] = 235
    return [q] * n


@pytest.mark.parametrize("espuma,esq,dir_", [
    ((840, 1280), np.inf, 1.0),  # comeca 200 px = 1 corpo a direita
    ((0, 540), 0.5, np.inf),
    (None, np.inf, np.inf),
])
def test_distancia_ate_a_espuma(espuma, esq, dir_):
    t = trilha([EM_PE] * 5)
    t.caixas[:, 0], t.caixas[:, 2] = 600, 680
    o = O.medir_onda(cena(espuma), t, np.full(5, CORPO))
    assert o.dist_esq[2] == pytest.approx(esq, abs=0.15)
    assert o.dist_dir[2] == pytest.approx(dir_, abs=0.15)


def test_respingo_da_prancha_nao_conta_como_onda():
    t = trilha([EM_PE] * 5)
    t.caixas[:, 0], t.caixas[:, 2] = 600, 680
    o = O.medir_onda(cena((690, 780)), t, np.full(5, CORPO))  # menos de meio corpo de largura
    assert np.isinf(o.dist_dir[2])


@pytest.fixture
def ref(tmp_path):
    rng = np.random.default_rng(0)
    medidas = {
        "tempo_subida": rng.uniform(.6, 1.2, 40), "quadril": rng.uniform(.3, .5, 40), "ombro": rng.uniform(.55, .75, 40),
        "dist_espuma": rng.uniform(0, 1, 40), "espuma_dois_lados": rng.uniform(0, .5, 40),
        "olhar": rng.uniform(.02, .05, 40),
    }
    t = takeoff(deitado=5)
    f, corpo = dividir(t), np.full(len(t.caixas), CORPO)
    m = dict(tempo_subida=.8, quadril=.42, ombro=.68, dist_espuma=.5, espuma_dois_lados=.2, olhar=.03)
    ex = R.exemplo_de("teste", t, corpo, f, m)
    R.salvar({k: v.tolist() for k, v in medidas.items()}, [ex], "teste", tmp_path / "r.json")
    return R.Referencia(tmp_path / "r.json")


@pytest.mark.parametrize("espuma,dist,esperado", [(.9, .1, "tarde"), (.1, 3.0, "cedo"), (.1, .5, "na_hora"), (None, None, None)])
def test_momento_na_onda(ref, espuma, dist, esperado):
    m = dict(tempo_subida=.8, quadril=.4, ombro=.65, dist_espuma=dist, espuma_dois_lados=espuma, olhar=None)
    assert relatorio.avaliar(m, dividir(takeoff()), ref)["momento"] == esperado


def test_dica_de_perna_so_quando_foi_medida(ref):
    m = dict(tempo_subida=2.0, quadril=None, ombro=.65, dist_espuma=.5, espuma_dois_lados=.1, olhar=None)
    r = relatorio.avaliar(m, dividir(takeoff()), ref)
    texto = " ".join(r["respostas"])
    assert "2,0 s para ficar em pé" in texto and "joelhos" not in texto
    assert any("Pernas" in x for x in r["nao_medido"])


def test_ghost_espelha_para_o_lado_da_pessoa(ref):
    alvo = R.normalizar(takeoff(), np.full(47, CORPO))[-1]
    assert ref.escolher_ghost(alvo)[1] is False
    assert ref.escolher_ghost(alvo * [-1, 1])[1] is True


def test_segue_a_mesma_pessoa_com_outra_na_cena():
    caixa = lambda x: np.array([x, 100, x + 50, 200], float)
    p = np.zeros((17, 3))
    trilhas = ligar_deteccoes([[(caixa(100 + 5 * i), p), (caixa(600), p)] for i in range(10)])
    assert sorted(len(t) for t in trilhas) == [10, 10]


def test_espuma_nao_vista_nao_vira_cedo(ref):
    t = takeoff()
    f, n = dividir(t), len(t.caixas)
    sem_espuma = O.Onda(None, np.full(n, np.inf), np.full(n, np.inf), np.zeros(n))
    m = R.medir(f, sem_espuma, FPS)
    r = relatorio.avaliar(m, f, ref)
    assert m["dist_espuma"] is None and r["momento"] is None
    assert any("não vi espuma" in x for x in r["nao_medido"])


def test_diferenca_menor_que_o_erro_da_medida_nao_vira_critica(ref):
    _, maximo = ref.faixa("tempo_subida")
    assert ref.comparar("tempo_subida", maximo + 0.1) == "dentro"
    assert ref.comparar("tempo_subida", maximo + 0.3) == "acima"


def test_camera_lenta_nao_entra_no_ideal():
    from construir_referencia import juntar
    from surf.analise import Analise

    def analise(subindo):
        t = takeoff(subindo=subindo)
        corpo, f = np.full(len(t.caixas), CORPO), dividir(t)
        o = O.Onda(None, *[np.full(len(corpo), 0.1)] * 3)
        return Analise([], t, corpo, f, o, R.medir(f, o, FPS))

    medidas, exemplos = juntar([("normal", analise(10)), ("lento", analise(40))])
    assert len(medidas["tempo_subida"]) == 1 and [x.nome for x in exemplos] == ["normal"]


def test_desenha_o_video(ref):
    from surf.video import ALTURA, LARGURA, RODAPE, Desenhista

    t = takeoff()
    f, corpo = dividir(t), np.full(len(t.caixas), CORPO)
    o = O.Onda(None, *[np.full(len(corpo), 0.1)] * 3)
    d = Desenhista(t, corpo, f, o, ref, relatorio.avaliar(R.medir(f, o, FPS), f, ref))
    assert d.titulo[0][0] == "NA HORA"
    assert d.quadro(cena()[0], f.em_pe).shape == (ALTURA + RODAPE, LARGURA, 3)
    assert d.quadro(cena()[0], f.em_pe, limpo=True).shape == (ALTURA, LARGURA, 3)


def test_linha_do_tempo_da_pagina(ref):
    from surf.video import Desenhista

    t = takeoff()
    f, corpo = dividir(t), np.full(len(t.caixas), CORPO)
    o = O.Onda(None, *[np.full(len(corpo), 0.1)] * 3)
    f.rotulo[2] = -1  # sumico de um quadro no meio do deitado
    linha = Desenhista(t, corpo, f, o, ref).linha_do_tempo()
    assert linha["quadros"] == len(corpo)
    assert linha["voce"] == [[0, 0, f.inicio_subida], [1, f.inicio_subida, f.em_pe], [2, f.em_pe, len(corpo)]]
    assert [x[0] for x in linha["experiente"]] == [0, 1, 2] and linha["experiente"][1][1] == f.inicio_subida
    assert linha["subida_experiente"] > 0
    assert Desenhista(t, corpo, f, o, None).linha_do_tempo()["experiente"] == []


def test_ghost_esconde_pernas_que_o_exemplo_nao_mostrava():
    from surf.video import _ghost_no_tempo

    t = takeoff()
    corpo, f = np.full(len(t.caixas), CORPO), dividir(t)
    f.pernas_confiaveis[f.inicio_subida:f.em_pe] = False
    ex = R.exemplo_de("x", t, corpo, f, R.medir(f, O.Onda(None, *[np.full(len(corpo), 0.1)] * 3), FPS))
    assert not _ghost_no_tempo(ex, False, 0.1)[1][13:].any()
    assert _ghost_no_tempo(ex, False, ex.em_pe / ex.fps + 0.2)[1].all()


def test_camera_lenta_pelo_nome():
    from construir_referencia import lentidao_do_nome

    assert [lentidao_do_nome(n) for n in ("medina_5x", "onda_2.5x", "praia1", "4x4")] == [5, 2.5, 1, 1]


def test_prefere_ghost_profissional_so_quando_o_angulo_combina(ref):
    from dataclasses import replace

    base = ref.exemplos[0]
    alvo = base.poses[base.em_pe]
    parecido = base.poses + 0
    parecido[:, [5, 6], 0] += 0.05  # tronco um pouco mais inclinado
    outro_lado = base.poses + 0
    outro_lado[:, 5, 0] += 0.6  # ombros abertos: visto de frente
    ref.exemplos = [base, replace(base, nome="pro_a", poses=parecido, profissional=True)]
    assert ref.escolher_ghost(alvo)[0].nome == "pro_a"
    ref.exemplos = [base, replace(base, nome="pro_b", poses=outro_lado, profissional=True)]
    assert ref.escolher_ghost(alvo)[0].nome == "teste"


def test_pose_no_navegador_volta_para_a_imagem():
    from surf.pose_onnx import interpretar, preparar

    entrada, volta = preparar(np.zeros((360, 640, 3), np.uint8), 448)
    assert entrada.shape == (1, 3, 448, 448) and entrada[0, 0, 0, 0] == np.float32(114 / 255) and entrada[0, 0, 224, 224] == 0
    assert preparar(np.zeros((360, 640, 3), np.uint8), 640, inteira=True)[0].shape == (1, 3, 384, 640)
    escala, x, y, *_ = volta
    pessoa = np.zeros(56, np.float32)
    pessoa[:5] = 100 * escala + x, 200 * escala + y, 40 * escala, 80 * escala, 0.9
    pessoa[5:8] = 100 * escala + x, 170 * escala + y, 0.8
    repetida, fraca = pessoa.copy(), pessoa.copy()
    repetida[4], fraca[4] = 0.5, 0.1
    achados = interpretar(np.stack([fraca, repetida, pessoa], 1)[None], volta)
    assert len(achados) == 1
    np.testing.assert_allclose(achados[0][0], [80, 160, 120, 240], atol=1e-3)
    np.testing.assert_allclose(achados[0][1][0], [100, 170, 0.8], atol=1e-3)


def queda(em_pe=30, caido=15, some=0):
    """Fica em pe, cai deitado e, se `some`, desaparece da imagem no fim."""
    t = trilha([DEITADO] * 15 + [SUBINDO] * 12 + [EM_PE] * em_pe + [DEITADO] * (caido + some))
    if some:
        t.caixas[-some:], t.pontos[-some:] = np.nan, np.nan
    return t


def desfecho(t):
    return D.medir(t, dividir(t))


def test_conta_quanto_tempo_ficou_em_pe_antes_de_cair(ref):
    d = desfecho(queda())
    assert d.situacao == "caiu" and d.segundos == pytest.approx(30 / FPS, abs=0.15)
    f = dividir(queda())
    m = dict.fromkeys(R.NOMES)
    assert "caiu" in " ".join(relatorio.avaliar(m, f, ref, d)["respostas"])


def test_cair_e_sumir_na_espuma_conta_como_queda():
    assert desfecho(queda(caido=2, some=20)).situacao == "caiu"


def test_em_pe_ate_o_fim_do_video():
    d = desfecho(takeoff(em_pe=30))
    assert d.situacao == "em_pe" and not d.desde_o_inicio
    assert desfecho(trilha([EM_PE] * 30)).desde_o_inicio


def test_agachar_um_instante_nao_e_queda():
    assert desfecho(trilha([DEITADO] * 15 + [SUBINDO] * 12 + [EM_PE] * 20 + [DEITADO] * 4 + [EM_PE] * 20)).situacao == "em_pe"


@pytest.mark.parametrize("x,esperado", [(640, "sumiu"), (1265, "saiu")])
def test_quem_some_em_pe_nao_vira_queda(x, esperado):
    t = takeoff(em_pe=40)
    t.caixas[:, [0, 2]] += x - 640
    t.pontos[..., 0] += x - 640
    t.caixas[-20:], t.pontos[-20:] = np.nan, np.nan
    assert desfecho(t).situacao == esperado


def test_quem_nao_levanta_nao_tem_tempo_em_pe():
    t = trilha([DEITADO] * 15 + [SUBINDO] * 12 + [DEITADO] * 15)
    assert desfecho(t) is None


@pytest.mark.parametrize("queda_do_nariz,dica", [(.03, False), (.09, True)])
def test_avisa_quem_olha_para_baixo(ref, queda_do_nariz, dica):
    t = takeoff()
    t.pontos[:, 0, 1] += queda_do_nariz * CORPO
    f = dividir(t)
    m = R.medir(f, O.Onda(None, *[np.full(len(t.caixas), 0.1)] * 3), FPS)
    assert m["olhar"] == pytest.approx(queda_do_nariz, abs=0.005)
    assert ("olhando para baixo" in " ".join(relatorio.avaliar(m, f, ref)["respostas"])) == dica


def test_nao_mede_o_olhar_sem_ver_o_rosto():
    t = takeoff()
    t.pontos[:, 0, 2] = 0.1  # de costas: o nariz nao aparece
    assert np.isnan(dividir(t).olhar).all()
    pequeno = takeoff()
    assert np.isnan(F.dividir(pequeno, np.full(len(pequeno.caixas), 60.0)).olhar).all()


@pytest.mark.parametrize("x", [150, 640, 1130])
def test_letreiro_nao_cobre_a_pessoa(ref, x):
    from surf.video import Desenhista

    t = takeoff()
    t.caixas[:, [0, 2]] += x - 640
    t.pontos[..., 0] += x - 640
    f, corpo = dividir(t), np.full(len(t.caixas), CORPO)
    o = O.Onda(None, *[np.full(len(corpo), 0.1)] * 3)
    d = Desenhista(t, corpo, f, o, ref, relatorio.avaliar(R.medir(f, o, FPS), f, ref, D.medir(t, f)))
    d.quadro(cena()[0], f.em_pe)
    x0, y0, escala = d._vista(f.em_pe, 1280, 720)
    pessoa = (t.caixas[f.em_pe] - [x0, y0, x0, y0]) * escala
    (lx, ly), (largura, altura) = d.canto, d._tamanho_do_letreiro()
    assert lx + largura <= pessoa[0] or lx >= pessoa[2] or ly + altura <= pessoa[1] or ly >= pessoa[3]


def test_tarde_quando_a_onda_quebrou_dos_dois_lados(ref):
    """Espuma so de um lado e o lugar certo; dos dois, a onda ja passou."""
    t = trilha([EM_PE] * 5)
    t.caixas[:, 0], t.caixas[:, 2] = 600, 680
    corpo = np.full(5, CORPO)
    um = O.medir_onda(cena((840, 1280)), t, corpo).dois_lados[2]
    dois = [q.copy() for q in cena((760, 1280))]
    for q in dois:
        q[380:560, :540] = 235
    assert um < 0.05 and O.medir_onda(dois, t, corpo).dois_lados[2] > 0.7
    assert ref.comparar("espuma_dois_lados", 0.05) == "dentro"


def test_video_estourado_nao_vira_tarde():
    t = trilha([EM_PE] * 5)
    branco = [np.full((720, 1280, 3), 240, np.uint8)] * 5
    assert np.isnan(O.medir_onda(branco, t, np.full(5, CORPO)).dois_lados).all()


def test_onda_que_passa_na_frente_nao_e_queda():
    """So a cabeca aparece por meio segundo e a pessoa volta em pe."""
    assert desfecho(trilha([DEITADO] * 15 + [SUBINDO] * 12 + [EM_PE] * 20 + [DEITADO] * 10 + [EM_PE] * 20)).situacao == "em_pe"


def test_video_que_acaba_logo_pede_mais_tempo(ref):
    t = takeoff(em_pe=8)
    r = relatorio.avaliar(dict.fromkeys(R.NOMES), dividir(t), ref, desfecho(t))
    assert not any("em pé até onde" in x for x in r["respostas"]) and any("Grave mais" in x for x in r["nao_medido"])

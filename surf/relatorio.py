"""Transforma medidas em respostas curtas, e diz quando o video nao permite responder."""
from .referencia import TEMPO_PLAUSIVEL

DICAS = {
    ("tempo_subida", "acima"): "Você levou {v} s para ficar em pé; os experientes levam de {a} a {b} s. "
    "Treine o movimento no chão até sair em um tempo só.",
    ("quadril", "acima"): "Você ficou em pé com as pernas esticadas demais. Dobre mais os joelhos e baixe o quadril.",
    ("quadril", "abaixo"): "Você ficou agachado demais ao subir. Suba um pouco o quadril para conseguir manobrar.",
    ("ombro", "abaixo"): "Seu tronco ficou muito caído para a frente. Levante o peito e olhe para onde a onda abre.",
    ("ombro", "acima"): "Seu tronco ficou alto demais ao ficar em pé. Mantenha o peito mais baixo até firmar a prancha.",
}
MOMENTOS = {
    "tarde": "TARDE: a onda já estava quebrando em volta quando você começou a subir. Comece um pouco antes.",
    "cedo": "CEDO ou LONGE DO PICO: você ficou em pé a {v} corpos da espuma; os experientes ficam entre {a} e {b}. "
    "Reme mais perto de onde a onda começa a quebrar.",
    "na_hora": "NA HORA: você ficou em pé à mesma distância da espuma que os surfistas experientes.",
}


def _n(x):
    return f"{x:.1f}".replace(".", ",")


def avaliar(medidas, fases, referencia):
    """Devolve {'momento', 'respostas': [...], 'nao_medido': [...], 'medidas', 'comparacao', 'faixas'}."""
    faixas = {n: referencia.faixa(n) for n in medidas} if referencia else {}
    comparacao = {n: referencia.comparar(n, v) for n, v in medidas.items()} if referencia else {}
    respostas, faltou = [], []

    if fases.em_pe is None:
        motivo = (
            "o vídeo já começa com a pessoa em pé" if (fases.rotulo == 2).any()
            else "não vi a pessoa ficar em pé"
        )
        return dict(momento=None, respostas=[], nao_medido=[f"Take-off não avaliado: {motivo}."],
                    medidas=medidas, comparacao=comparacao, faixas=faixas)

    if comparacao.get("espuma_em_volta") == "acima":
        momento = "tarde"
    elif comparacao.get("dist_espuma") == "acima":
        momento = "cedo"
    elif comparacao.get("dist_espuma") == "dentro":
        momento = "na_hora"
    elif referencia is None:
        momento = None
        faltou.append("Comparação: falta o arquivo surf/referencia.json.")
    else:
        momento = None
        faltou.append("Momento na onda: não vi espuma perto de você. Ou você está longe do pico, ou o vídeo não deixa ver.")
    if momento:
        faixa = referencia.faixa("dist_espuma") or (0, 0)
        respostas.append(MOMENTOS[momento].format(v=_n(medidas["dist_espuma"] or 0), a=_n(faixa[0]), b=_n(faixa[1])))

    for nome in ("tempo_subida", "quadril", "ombro"):
        dica = DICAS.get((nome, comparacao.get(nome)))
        if dica:
            a, b = referencia.faixa(nome)
            respostas.append(dica.format(v=_n(medidas[nome]), a=_n(a), b=_n(b)))
            if nome == "tempo_subida" and medidas[nome] > TEMPO_PLAUSIVEL:
                respostas[-1] += " (Se o vídeo está em câmera lenta, refaça a análise marcando isso.)"
    if medidas["tempo_subida"] is None:
        faltou.append("Tempo da subida: o vídeo não mostra a pessoa deitada antes de subir.")
    if medidas["quadril"] is None:
        faltou.append("Pernas: ficaram escondidas, então não dou dica sobre joelho e quadril.")
    return dict(momento=momento, respostas=respostas, nao_medido=faltou, medidas=medidas,
                comparacao=comparacao, faixas=faixas)

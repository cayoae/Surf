"""Transforma medidas em respostas curtas, e diz quando o video nao permite responder."""
from .percepcao import MENOR_PESSOA
from .referencia import TEMPO_PLAUSIVEL

DICAS = {
    ("tempo_subida", "acima"): "Você levou {v} s para ficar em pé; os experientes levam de {a} a {b} s. "
    "Treine o movimento no chão até sair em um tempo só.",
    ("quadril", "acima"): "Você ficou em pé com as pernas esticadas demais. Dobre mais os joelhos e baixe o quadril.",
    ("quadril", "abaixo"): "Você ficou agachado demais ao subir. Suba um pouco o quadril para conseguir manobrar.",
    ("ombro", "abaixo"): "Seu tronco ficou muito caído para a frente. Levante o peito e olhe para onde a onda abre.",
    ("ombro", "acima"): "Seu tronco ficou alto demais ao ficar em pé. Mantenha o peito mais baixo até firmar a prancha.",
    ("olhar", "acima"): "Você ficou em pé olhando para baixo. Levante o rosto e olhe para onde quer ir.",
}
DESFECHOS = {
    "caiu": "Você ficou em pé por {v} s e caiu.",
    "em_pe": "Você seguiu em pé até onde o vídeo mostra: {v} s.",
    "saiu": "Você ainda estava em pé quando saiu da imagem, depois de {v} s.",
    "sumiu": "Você ficou em pé por {v} s e depois sumiu do vídeo. Não dá para dizer se caiu.",
}
MOMENTOS = {
    "tarde": "TARDE: quando você ficou em pé, a onda já tinha quebrado dos dois lados. Comece a subir um pouco antes.",
    "cedo": "CEDO ou LONGE DO PICO: você ficou em pé a {v} corpos da espuma; os experientes ficam entre {a} e {b}. "
    "Reme mais perto de onde a onda começa a quebrar.",
    "na_hora": "NA HORA: você ficou em pé à mesma distância da espuma que os surfistas experientes.",
}


def _n(x):
    return f"{x:.1f}".replace(".", ",")


def pessoa_pequena(parte):
    return (f"A pessoa está longe demais: ela ocupa {100 * parte:.0f}% da altura da imagem, e o mínimo é {100 * MENOR_PESSOA:.0f}%. "
            "Menor que isso, o programa não enxerga o corpo direito e a resposta seria um chute. Filme mais perto ou use o zoom.")


def frase_do_desfecho(desfecho):
    tempo = ("pelo menos " if desfecho.desde_o_inicio else "") + _n(desfecho.segundos)
    return DESFECHOS[desfecho.situacao].format(v=tempo)


def avaliar(medidas, fases, referencia, desfecho=None):
    """Devolve {'momento', 'desfecho', 'respostas': [...], 'nao_medido': [...], 'medidas', 'comparacao', 'faixas'}."""
    faixas = {n: referencia.faixa(n) for n in medidas} if referencia else {}
    comparacao = {n: referencia.comparar(n, v) for n, v in medidas.items()} if referencia else {}
    respostas, faltou = [], []
    final = desfecho and {"situacao": desfecho.situacao, "segundos": desfecho.segundos}
    fim = [frase_do_desfecho(desfecho)] if final and final["situacao"] != "curto" else []
    if final and not fim:
        faltou.append("Se você caiu: o vídeo acaba logo depois de você ficar em pé. Grave mais alguns segundos.")

    if fases.em_pe is None:
        motivo = (
            "o vídeo já começa com a pessoa em pé" if (fases.rotulo == 2).any()
            else "não vi a pessoa ficar em pé"
        )
        return dict(momento=None, desfecho=final, respostas=fim, nao_medido=[f"Take-off não avaliado: {motivo}."] + faltou,
                    medidas=medidas, comparacao=comparacao, faixas=faixas)

    if comparacao.get("espuma_dois_lados") == "acima":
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
    respostas += fim

    for nome in ("tempo_subida", "olhar", "quadril", "ombro"):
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
    if medidas["olhar"] is None:
        faltou.append("Para onde você olha: seu rosto não apareceu bem depois de ficar em pé.")
    return dict(momento=momento, desfecho=final, respostas=respostas, nao_medido=faltou, medidas=medidas,
                comparacao=comparacao, faixas=faixas)

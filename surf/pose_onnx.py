"""O que vai antes e depois do modelo de pose, sem a ultralytics: e o que a versao do navegador usa."""
import cv2
import numpy as np

CONFIANCA, SOBREPOSICAO = 0.2, 0.7  # os mesmos valores do DetectorYolo


def preparar(imagem, lado, inteira=False):
    """Encaixa a imagem num quadrado cinza; `inteira` corta a sobra do quadrado, que so gasta tempo. Devolve (entrada do modelo, como voltar para a imagem)."""
    alt, larg = imagem.shape[:2]
    escala = min(lado / alt, lado / larg)
    nova_larg, nova_alt = round(larg * escala), round(alt * escala)
    if (nova_larg, nova_alt) != (larg, alt):
        imagem = cv2.resize(imagem, (nova_larg, nova_alt), interpolation=cv2.INTER_LINEAR)
    fundo_alt, fundo_larg = (-(-v // 32) * 32 if inteira else lado for v in (nova_alt, nova_larg))  # multiplos de 32
    x, y = round((fundo_larg - nova_larg) / 2 - 0.1), round((fundo_alt - nova_alt) / 2 - 0.1)
    quadrado = np.full((fundo_alt, fundo_larg, 3), 114, np.uint8)
    quadrado[y:y + nova_alt, x:x + nova_larg] = imagem
    entrada = quadrado[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
    return np.ascontiguousarray(entrada), (escala, x, y, larg, alt)


def interpretar(saida, volta):
    """Transforma a saida (1, 56, N) do modelo em [(caixa, pontos)], do mais para o menos confiante."""
    escala, x, y, larg, alt = volta
    p = saida[0].T
    p = p[p[:, 4] > CONFIANCA]
    p = p[np.argsort(-p[:, 4])]
    caixas = np.concatenate([p[:, :2] - p[:, 2:4] / 2, p[:, :2] + p[:, 2:4] / 2], 1)
    achados, sobra = [], np.arange(len(p))
    while len(sobra):  # fica so com a melhor de cada grupo de caixas quase iguais
        i, sobra = sobra[0], sobra[1:]
        achados.append(i)
        lados = np.minimum(caixas[i, 2:], caixas[sobra, 2:]) - np.maximum(caixas[i, :2], caixas[sobra, :2])
        comum = np.prod(np.clip(lados, 0, None), 1)
        areas = np.prod(caixas[:, 2:] - caixas[:, :2], 1)
        sobra = sobra[comum / (areas[i] + areas[sobra] - comum + 1e-9) <= SOBREPOSICAO]
    resposta = []
    for i in achados:
        pontos = p[i, 5:56].reshape(17, 3).copy()
        pontos[:, :2] = (pontos[:, :2] - (x, y)) / escala
        pontos[:, :2] = np.clip(pontos[:, :2], 0, (larg, alt))
        caixa = np.clip((caixas[i] - (x, y, x, y)) / escala, 0, (larg, alt, larg, alt))
        resposta.append((caixa.astype(np.float32), pontos))
    return resposta

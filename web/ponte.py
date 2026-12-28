"""Liga o navegador ao pacote surf: recebe os quadros, pede as poses ao JavaScript e devolve o resultado."""
import asyncio
import io
import json

import cv2
import numpy as np
from js import avisar, rodarModelo
from PIL import Image
from pyodide.ffi import to_js

from surf import busca as _busca
from surf.analise import analisar_quadros, avaliar
from surf.percepcao import PessoaPequena
from surf.pose_onnx import SOBREPOSICAO, interpretar, preparar
from surf.relatorio import pessoa_pequena

quadros = []
buscas = {}  # "video": as ondas do video inteiro; "trecho": quem aparece no trecho a analisar


def guardar(rgba, largura, altura, primeiro):
    if primeiro:
        quadros.clear()
    quadros.append(cv2.cvtColor(np.asarray(rgba.to_py(), np.uint8).reshape(altura, largura, 4), cv2.COLOR_RGBA2BGR))


def comecar_busca(qual):
    """Prepara a busca das ondas e diz ao JavaScript como olhar cada quadro (o que surf/busca.py faz no computador)."""
    buscas[qual] = _busca.Busca()
    olhar = dict(lado=_busca.LADO, recorte=_busca.RECORTE, folga=_busca.FOLGA, menor=_busca.MENOR,
                 confianca=_busca.CONFIANCA, sobreposicao=SOBREPOSICAO)
    return json.dumps(dict(por_segundo=_busca.POR_SEGUNDO, olhar=olhar))


def juntar(qual, t, dados, mini, menor_lado):
    pessoas = np.asarray(dados.to_py(), np.float32).reshape(-1, 6)  # caixa, confianca, nota
    quadro = cv2.cvtColor(np.asarray(mini.to_py(), np.uint8).reshape(90, 160, 4), cv2.COLOR_RGBA2BGR)
    buscas[qual].juntar(t, [(p[:4], p[5]) for p in pessoas], quadro, menor_lado)


def ondas(acabou):
    return json.dumps(buscas["video"].ondas(acabou))


def gente():
    buscas["trecho"].ondas()
    return json.dumps(buscas["trecho"].gente())


async def _detectar(tipo, imagem, lado):
    entrada, volta = preparar(imagem, lado, tipo == "buscar")
    r = await rodarModelo(tipo, to_js(entrada.ravel()), to_js(entrada.shape))
    return interpretar(np.asarray(r.dados.to_py(), np.float32).reshape(tuple(r.forma.to_py())), volta)


async def analisar(fps, lados, alvo=None, so_ele=False):
    """Devolve (relatorio em JSON, [quadros prontos em JPEG]) ou None se nao achar surfista."""
    gerador = analisar_quadros(list(quadros), fps, lambda etapa, f: avisar(etapa, 0.75 * f),
                               (alvo[0], alvo[1:]) if alvo else None, so_ele)
    quadros.clear()
    respostas = None
    while True:
        try:
            pedidos = gerador.send(respostas)
        except StopIteration as fim:
            analise = fim.value
            break
        except PessoaPequena as e:
            return to_js([json.dumps({"recusa": pessoa_pequena(e.parte)}), []])
        respostas = await asyncio.gather(*(_detectar(tipo, imagem, lados[tipo]) for tipo, imagem in pedidos))
    if analise is None:
        return None
    resultado, desenhista = avaliar(analise)
    prontos = []
    for i, q in enumerate(analise.quadros):
        if i % 4 == 0:
            avisar("desenhando o ghost", 0.75 + 0.25 * i / len(analise.quadros))
            await asyncio.sleep(0)
        jpeg = io.BytesIO()
        Image.fromarray(desenhista.quadro(q, i, limpo=True)[:, :, ::-1]).save(jpeg, "JPEG", quality=86)
        prontos.append(to_js(jpeg.getvalue()))
    return to_js([json.dumps({**resultado, "linha": desenhista.linha_do_tempo()}, ensure_ascii=False), prontos])

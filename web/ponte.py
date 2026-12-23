"""Liga o navegador ao pacote surf: recebe os quadros, pede as poses ao JavaScript e devolve o resultado."""
import asyncio
import io
import json

import cv2
import numpy as np
from js import avisar, rodarModelo
from PIL import Image
from pyodide.ffi import to_js

from surf.analise import analisar_quadros, avaliar
from surf.pose_onnx import interpretar, preparar

quadros = []


def guardar(rgba, largura, altura, primeiro):
    if primeiro:
        quadros.clear()
    quadros.append(cv2.cvtColor(np.asarray(rgba.to_py(), np.uint8).reshape(altura, largura, 4), cv2.COLOR_RGBA2BGR))


async def _detectar(tipo, imagem, lado):
    entrada, volta = preparar(imagem, lado)
    r = await rodarModelo(tipo, to_js(entrada.ravel()), lado)
    return interpretar(np.asarray(r.dados.to_py(), np.float32).reshape(tuple(r.forma.to_py())), volta)


async def analisar(fps, lados):
    """Devolve (relatorio em JSON, [quadros prontos em JPEG]) ou None se nao achar surfista."""
    gerador = analisar_quadros(list(quadros), fps, lambda etapa, f: avisar(etapa, 0.75 * f))
    quadros.clear()
    respostas = None
    while True:
        try:
            pedidos = gerador.send(respostas)
        except StopIteration as fim:
            analise = fim.value
            break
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
        Image.fromarray(desenhista.quadro(q, i)[:, :, ::-1]).save(jpeg, "JPEG", quality=86)
        prontos.append(to_js(jpeg.getvalue()))
    return to_js([json.dumps(resultado, ensure_ascii=False), prontos])

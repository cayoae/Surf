# Surf Analyzer

Você filma alguém pegando uma onda, **de lado**, e o programa responde cinco coisas sobre o take-off:

1. **Momento:** começou a subir cedo, na hora ou tarde?
2. **Lugar:** ficou em pé perto ou longe de onde a onda quebra?
3. **Corpo:** quanto tempo levou para ficar em pé, e como estavam quadril e tronco?
4. **Olhar:** ficou em pé olhando para a frente ou para baixo?
5. **Desfecho:** caiu ou seguiu em pé, e por quantos segundos?

O resultado é um vídeo em câmera lenta com o esqueleto da pessoa (branco), o **ghost** de um surfista
experiente no mesmo instante (verde) e uma seta até a espuma: verde se a distância é de experiente, vermelha se não.

## Usar no navegador, sem instalar nada

`web/` é uma página que roda este mesmo Python dentro do navegador: o vídeo não sai do aparelho. `python montar_web.py`
junta tudo em `web_pronta/`, uma pasta de arquivos comuns que qualquer hospedagem simples serve. Use Chrome ou Edge no
computador. Na primeira vez a página baixa uns 160 MB, e uma onda de 5 segundos leva cerca de 1 minuto.

### Vídeo longo: ele acha as ondas

Num vídeo de mais de 20 segundos a página procura sozinha os momentos em que alguém está em pé na prancha. As ondas vão
aparecendo com a hora e uma imagem; um clique analisa a escolhida, mesmo antes de a procura acabar. **Ajustar o trecho**
abre a marcação já preenchida, e **Marcar à mão** continua como antes.

Em 25 vídeos que não entraram no ajuste (80 minutos), ele achou 289 das 346 ondas em que a pessoa tinha o tamanho mínimo e
deu 14 alarmes falsos em 321 indicações. Um vídeo de 5 minutos leva cerca de 1 minuto e 40 segundos num computador de 4
núcleos sem placa de vídeo. Os números completos estão no `Roadmap.md`.

Para caber no navegador ela usa um modelo de pose menor. Em 14 take-offs, deu o mesmo veredito que o programa completo
em 12. O tempo de subida é a medida mais frágil: num vídeo muito comprimido ele pode sair bem errado.

## Usar a tela no Windows

1. Instale o [Python](https://www.python.org/downloads/) (3.13 ou mais novo). Na instalação, marque **Add python.exe to PATH**.
2. Baixe o projeto (botão **Code → Download ZIP**), clique com o botão direito no zip e escolha **Extrair tudo**.
3. Dê dois cliques em **`abrir_tela.bat`**.

A primeira vez demora: baixa uns 360 MB de programas e, na primeira análise, os modelos. Depois abre direto no
navegador. Escolha o vídeo, marque o trecho da onda e clique em **Analisar**.

Tudo roda no seu computador. Os vídeos e resultados ficam na pasta `videos/` e não vão para a internet. No fim da
análise a tela pergunta o que **você** achou da subida; a resposta fica em `videos/<id>/info.json` e serve para medir
quando o programa acerta e quando erra.

No Mac e no Linux: `pip install -r requirements.txt` e `python abrir_tela.py`.

## Usar por comando

```bash
python analisar.py meu_video.mp4
```

| Opção | Para quê |
|---|---|
| `--inicio 12 --fim 20` | analisar só um trecho (em segundos) |
| `--achar` | só listar as ondas de um vídeo longo, com o trecho de cada uma |
| `--lentidao 4` | vídeo gravado em câmera lenta 4x; sem isso o tempo da subida sai errado |

Na primeira vez ele baixa os modelos para a pasta `modelos/`.

### Que vídeo funciona

- Câmera de lado, na areia ou na água, com a onda inteira aparecendo.
- Começar **antes** de a pessoa subir na prancha e ir até ela cair ou sair da onda.
- **No máximo 5 minutos** na página, para a resposta não demorar nem travar o computador. Vídeo maior: corte antes no celular.
- **A pessoa em pé precisa ocupar pelo menos um décimo da altura da imagem.** Menor que isso o corpo tem poucos pontos na
  imagem e as medidas viram chute, então o programa recusa e explica. Chegue mais perto ou use o zoom.
- **720p ou mais** na página (menor lado com pelo menos 720 pixels). Prefira o arquivo original da câmera: aplicativos de
  mensagem costumam diminuir o vídeo.
- A página só abre no computador, com Chrome ou Edge.
- Com mais de uma pessoa em pé na mesma onda, a página pergunta quem analisar.

Quando o vídeo não permite medir algo, o programa diz que não sabe em vez de chutar.

## De onde vem o "ideal"

De `surf/referencia.json`: medidas e esqueletos (sem imagens) de 97 take-offs, 8 deles de profissionais em piscina de ondas. "Fora do normal"
quer dizer fora da faixa em que ficam 80% deles. **Ainda não foi validado por um instrutor.** Para trocar o ideal por
outros clipes (se um estiver em câmera lenta 5x, por exemplo, termine o nome dele com `_5x`; se
for de profissional, comece com `pro_`, e ele vira o ghost preferido):

```bash
python construir_referencia.py pasta_com_clipes --fonte "de onde vieram"
```

## Como o código está dividido

| Arquivo | O que faz |
|---|---|
| `surf/percepcao.py` | acha o surfista e a pose dele (único lugar que conhece o YOLO) |
| `surf/busca.py` e `surf/surfando.onnx` | acha as ondas num vídeo longo e o modelo que diz se a pessoa está surfando em pé |
| `surf/onda.py` | mede a distância até a espuma e se a onda já quebrou dos dois lados |
| `surf/fases.py` | deitado → subindo → em pé, e para onde o rosto aponta |
| `surf/desfecho.py` | caiu ou seguiu em pé, e por quantos segundos |
| `surf/referencia.py` | medidas, comparação com os experientes e escolha do ghost |
| `surf/relatorio.py` | transforma medidas em frases |
| `surf/video.py` | desenha o vídeo final |
| `surf/analise.py` | junta os passos acima, do vídeo ao resultado |
| `surf/servidor.py` e `tela/index.html` | a tela instalada no computador |
| `web/`, `surf/pose_onnx.py` e `montar_web.py` | a página que roda sem instalar |

Na página, `motor.js` lê o vídeo e coordena, `modelo.js` roda os modelos e `ponte.py` liga os dois ao Python de `surf/`.
A tela instalada no computador ainda não acha as ondas; o comando `--achar` acha.

Testes: `python -m pytest tests`

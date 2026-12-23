# Surf Analyzer

Você filma alguém pegando uma onda, **de lado**, e o programa responde três coisas sobre o take-off:

1. **Momento:** começou a subir cedo, na hora ou tarde?
2. **Lugar:** ficou em pé perto ou longe de onde a onda quebra?
3. **Corpo:** quanto tempo levou para ficar em pé, e como estavam quadril e tronco?

O resultado é um vídeo em câmera lenta com o esqueleto da pessoa (branco), o **ghost** de um surfista
experiente no mesmo instante (verde) e uma seta até a espuma: verde se a distância é de experiente, vermelha se não.

## Usar

```bash
pip install -r requirements.txt
python analisar.py meu_video.mp4
```

| Opção | Para quê |
|---|---|
| `--inicio 12 --fim 20` | analisar só um trecho (em segundos) |
| `--lentidao 4` | vídeo gravado em câmera lenta 4x; sem isso o tempo da subida sai errado |

Na primeira vez ele baixa os modelos para a pasta `modelos/`.

### Que vídeo funciona

- Câmera de lado, na areia ou na água, com a onda inteira aparecendo.
- Começar **antes** de a pessoa subir na prancha.
- Celular com zoom ajuda: o surfista precisa ter pelo menos uns 40 pixels de altura.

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
| `surf/onda.py` | mede a distância até a espuma |
| `surf/fases.py` | deitado → subindo → em pé |
| `surf/referencia.py` | medidas, comparação com os experientes e escolha do ghost |
| `surf/relatorio.py` | transforma medidas em frases |
| `surf/video.py` | desenha o vídeo final |

Testes: `python -m pytest tests`

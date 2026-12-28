# Surf Analyzer - Roadmap

## Plano atual (dezembro de 2026)

Comecar pequeno: **so o take-off, filmado de lado**. Tres perguntas: comecou a subir cedo, na hora ou tarde? Ficou em pe
perto do pico? Como estava o corpo? O README explica como usar.

### Pronto
- [x] Achar o surfista e a pose, inclusive deitado (YOLO26, no lugar do YOLOv8)
- [x] Dividir em deitado, subindo e em pe
- [x] Medir a distancia ate a espuma
- [x] Referencia montada com take-offs reais de surfistas experientes
- [x] Video com ghost, linha do tempo "Voce x Ideal" e dicas
- [x] Dizer "nao sei" quando o video nao permite medir
- [x] Dizer se a pessoa caiu ou seguiu em pe, e por quantos segundos
- [x] Dizer se ela ficou em pe olhando para baixo
- [x] Achar as ondas sozinho num video longo, na pagina e por comando (`--achar`)
- [x] Tela para enviar o video, ver o resultado e dizer se o programa acertou (roda no proprio computador)

### O quanto acerta hoje
Comparado com 14 take-offs anotados a mao, que nao foram usados no ajuste:

| Medida | Erro de ate 0,2 s |
|---|---|
| Momento em que fica em pe | 71% |
| Momento em que comeca a subir | 50% |

Testes com ondas novas, anotadas a olho por quem programa (nao por instrutor), com o modelo leve da pagina:

- **Tarde:** 4 de 5 ondas tardias reconhecidas; das 18 "na hora", nenhuma virou "tarde", 12 sairam certas e 6 sem
  veredito. A regra (espuma dos dois lados ao ficar em pe) foi escolhida olhando essas mesmas ondas. Em 36 instantes de
  outras 14 ondas: nenhum alarme falso em 25 com espuma de um lado so, mas so 3 de 11 com a onda toda quebrada. Ou seja,
  "tarde" merece confianca quando aparece, e deixa passar bastante coisa, sobretudo com sol baixo e video muito claro.
- **Cedo:** continua sem teste. So 1 onda clara em mais de 300 candidatas, e ela saiu "sem veredito" (video estourado).
- **Caiu ou nao:** nas 40 ondas usadas no ajuste, 13 de 20 quedas reconhecidas, 4 viraram "nao da para dizer" e 3
  passaram. Em 14 ondas novas, 11 certas, mas depois de 1 correcao feita vendo uma delas. O erro comum e a pessoa sumir
  atras da onda. O tempo em pe depende do momento em que ela levanta, que erra ate 0,6 s em 81% dos casos.
- **Olhar:** nas 33 ondas em que o rosto aparecia, as 3 apontadas como "para baixo" estavam mesmo, conferidas na imagem.
  Nao procurei quem olhava para baixo e escapou.
- A pose das pernas falha quando a pessoa sobe de frente para a camera. Nesse caso o programa nao da dica de joelho.

### Achar as ondas num video longo
Medido em 25 videos (80 minutos) que nao entraram no ajuste. As ondas foram anotadas antes, sem ver a resposta do programa,
por agentes de IA olhando os quadros, nao por gente. So conta como achada a onda em que o trecho oferecido inclui a subida
(ou, se a pessoa ja aparece em pe, a pessoa em pe).

| | Resultado |
|---|---|
| Subida visivel | 109 de 155 |
| Ja aparece em pe | 194 de 238 |
| Alarmes falsos | 14 de 321 indicacoes |
| Mesma onda oferecida duas vezes | 48 |

| Altura da pessoa na imagem | Ondas achadas |
|---|---|
| ate 10% (recusadas, veja os limites) | 14 de 45 |
| 10 a 15% | 31 de 53 |
| 15 a 25% | 150 de 171 |
| mais de 25% | 108 de 122 |
| **De 10% para cima** | **289 de 346** |

**Limites do produto (pedidos pelo dono do projeto).** Video de ate 5 minutos na pagina. Pessoa em pe com pelo menos 10% da
altura da imagem (do menor lado, em video em pe): e onde o acerto da procura desaba. O minimo para a *medida do corpo* ser boa
nao foi medido. Quem fica entre 10 e 15% ainda escapa muito. A recusa custou 1 onda boa em 346.

Outros tres, aprovados depois, valem so na pagina:
- Menor lado do video com pelo menos 720 pixels, porque o tempo de subida ja saiu errado em video comprimido. O numero 720 e
  uma escolha, nao uma medida. Os exemplos da pagina ficam livres da regra: um deles tem 360.
- So computador com Chrome ou Edge. Celular, tablet e outros navegadores veem um aviso e nao baixam o programa.
- Com mais de uma pessoa em pe na onda, a pagina pergunta quem analisar. So conta quem aparece ao mesmo tempo e em lugar
  separado. Nos 25 videos de prova a pergunta apareceu em 17 das 321 indicacoes; em 16 conferidas a olho, eram mesmo pessoas
  diferentes. Nao foi medido quantas vezes ha duas pessoas e ele deixa de perguntar (vimos um caso com tres em que marcou
  duas). Custa perto de 2,5 s, so em video curto, trecho marcado a mao ou onda com mais de uma pessoa.

- O instante em que a pessoa sobe erra 0,5 s no meio e ate 1,2 s em 90% dos casos; por isso o trecho comeca 2,5 s antes.
- Os alarmes falsos, vistos um a um na versao anterior (15): gente andando na areia com a prancha, gente parada na agua perto da camera (com
  uma foca), windsurf e um caiaque.
- Os mesmos videos ja foram medidos com duas versoes anteriores (a ultima achou 309 de 393 com 15 falsos; esta, 303 com 14).
  Todas as escolhas foram feitas so nos videos de ajuste.
- Ondas filmadas da propria prancha, sem a pessoa aparecer, ele nao acha (2 de 2 perdidas).
- Quase tudo e video editado, com cortes. **Falta medir numa gravacao continua, com o celular parado na areia**, que e o
  uso esperado: nao consegui nenhuma com licenca e acesso livres.

Tempo na pagina, num computador de 4 nucleos sem placa de video (depois de o programa abrir, que leva 5 s com os arquivos ja
baixados):

| | Antes de achar ondas sozinho | Primeira versao que acha | Agora |
|---|---|---|---|
| Analisar um trecho de 8 s (media de 2) | 67 s | 50 s | 45 s |
| Procurar em 45 s de video (media de 2) | - | 17 s | 14 s |
| Procurar em 5 min de video | - | 2 min 4 s | 1 min 38 s |
| Primeira onda na tela, video de 5 min | - | 17 s | 11 s |

A procura e um passo a mais antes da primeira analise. O ganho veio de olhar imagens de 800 pixels em vez de 960 (cabe porque
quem esta longe saiu do escopo) e de nao gastar conta com as bordas cinza. Memoria: ate 1,9 GB, medido num video de 16 min.
Funcionou com video em pe, girado e sem o leitor rapido do navegador. Nao testado: video HEVC (o padrao do iPhone), Safari e
Firefox.

Como funciona: 2 quadros por segundo, o YOLO26n acha as pessoas e `surf/surfando.onnx` (6 MB, treinado com 44
videos, metade deles sem surfe em pe) da a chance de cada uma estar surfando em pe; `surf/busca.py` junta as notas no tempo. Aumentar a imagem nao salvou quem aparece
com menos de 6% da altura.

### Telas da pagina
"Rema, dropa, assiste, repete": escolhida pelo dono do projeto entre dez mockups. Os exemplos mostram o tempo medido pela propria
pagina (2,7 s, 0,3 s e 1,6 s); se o modelo ou os exemplos mudarem, os numeros estao escritos em `web/index.html` e precisam
ser conferidos. As imagens dela saem dos videos de exemplo e por isso ficam so no link, em `exemplos/tela/`, nao aqui. Elas
tem o dobro dos pixels do tamanho na tela, com pouco zoom e nitidez recuperada por uma rede (Real-ESRGAN): o limite e o video de
origem, comprimido e em 720p ou menos.

As telas de dentro (ondas, trecho, espera, quem analisar, falha, resultado e aviso de aparelho) seguem o mesmo visual claro. No
resultado o video fica a esquerda e o veredito a direita. As pecas comuns do CSS comecam com `k-`; as de cada tela, com `o-`,
`e-` ou `a-`. Na
pagina o video vem limpo, so com os esqueletos e a espuma; a linha do tempo e desenhada por ela, com as fases que o programa
entrega (`linha_do_tempo` em `surf/video.py`). O programa do computador continua gravando tudo dentro do video.

### Proximos passos
Sem instrutor por enquanto, o "ideal" vem de profissionais.

1. [x] Profissionais no "ideal": o `pro_surfers_drops.mp4` antigo era "How the World's Best Surfers Pop Up", de Brent
   Rose (youtube.com/watch?v=XYZ46bGfZ08). Oito take-offs dele ja estao na referencia
2. [ ] Videos de gente que sobe cedo ou longe do pico, o que ainda falta testar. A tela
   guarda a opiniao de quem envia, que serve de gabarito
3. [ ] Acertar melhor o inicio da subida, com mais clipes anotados a mao
4. [ ] Confirmar que a pagina sem instalacao (`web/`) funciona bem no computador do dono do projeto. Se sim, apagar a
   versao instalada (`abrir_tela.*`, `surf/servidor.py`, `tela/`): as duas fazem o mesmo
5. [ ] Pagina mais precisa e rapida: usar a placa de video (WebGPU) permite o modelo de pose grande. Hoje o pequeno erra
   mais: num clipe de iniciante comprimido mediu 0,6 s de subida onde o grande mede 2,7 s
6. [ ] Decidir a licenca do modelo de pose: a do YOLO (AGPL) exige versao paga em produto comercial fechado
7. [ ] Medir a procura das ondas numa gravacao continua de verdade, de preferencia do dono do projeto
8. [ ] Ideias ainda nao aprovadas: comparar varias ondas da mesma pessoa; direcao da descida
9. [ ] So depois: outras manobras e nivel do surfista

---

# Plano antigo (dezembro de 2024)

Guardado como referencia. As listas de erros e de niveis ainda servem de ideia; a arquitetura foi substituida.

**Versao:** 2.0
**Status:** Em Desenvolvimento
**Inicio:** Dezembro 2024

---

## Visao Geral

Sistema de analise de surf usando IA que:
1. Classifica o nivel do surfista (Beginner/Intermediate)
2. Detecta erros de tecnica
3. Sobrepoe "Ghost" do movimento ideal para comparacao visual
4. Gera feedback personalizado

---

## Arquitetura do Sistema

```
Usuario faz Upload
        |
        v
+------------------+
|  VIDEO ANALYSIS  |
+------------------+
        |
        v
+------------------+     +------------------+
| YOLO Detection   |---->| Wave Detection   |
| - Surfista       |     | - Bounding box   |
| - Pose (17 kpts) |     | - Pocket zone    |
| - Prancha        |     | - Whitewash      |
+------------------+     +------------------+
        |
        v
+------------------+
| PHASE DETECTION  |
| Remada -> Drop   |
| -> Bottom Turn   |
| -> Trim          |
+------------------+
        |
        v
+------------------+
| LEVEL CLASSIFIER |
| Beginner or      |
| Intermediate     |
+------------------+
        |
        v
+------------------+
| SYNC & OVERLAY   |
| T=0 no drop      |
| Ghost do modelo  |
| ideal sobreposto |
+------------------+
        |
        v
+------------------+
|  OUTPUT VIDEO    |
| + Feedback texto |
+------------------+
```

---

## Sistema de Classificacao de Niveis

### Beginner (L1-L2)
| Criterio | Valor |
|----------|-------|
| Experiencia | < 20 horas |
| Ondas | Whitewash, < 1ft |
| Pop-up | Inconsistente, > 2 segundos |
| Manobras | Nenhuma |
| Foco do Sistema | Remada, Pop-up, Equilibrio |

### Intermediate (L3)
| Criterio | Valor |
|----------|-------|
| Experiencia | 40+ sessoes |
| Ondas | 2-3ft, ondas verdes |
| Pop-up | Consistente, < 1.5 segundos |
| Manobras | Bottom turn, Cutback |
| Foco do Sistema | Bottom turn, Trim, Leitura de onda |

### Metricas para Classificacao Automatica

```python
# BEGINNER detectado quando:
- pop_up_time > 2.0 segundos
- head_angle > 30 graus (olhando para baixo)
- knee_angle > 150 graus (pernas retas)
- keypoint_variance > threshold (instavel)
- no_bottom_turn_detected == True

# INTERMEDIATE detectado quando:
- pop_up_time < 1.5 segundos
- head_angle < 20 graus (olhando para frente)
- knee_angle entre 90-120 graus
- keypoint_variance < threshold (estavel)
- bottom_turn_detected == True
```

---

## Fases do Surf para Analise

### Para Beginner
1. **Remada** - Posicao deitado, bracadas
2. **Pop-up/Drop** - Levantar na prancha
3. **Equilibrio** - Stance, centro de gravidade

### Para Intermediate
1. **Drop** (refinamento)
2. **Bottom Turn** - Curva na base da onda
3. **Trim** - Manter linha na face

---

## Erros Comuns para Detectar

### Beginner
| Erro | Deteccao (Keypoints) | Feedback |
|------|---------------------|----------|
| Olhar para baixo | angulo cabeca > 30 graus | "Olhe para onde quer ir" |
| Corpo muito alto | pouca compressao quadril-tornozelo | "Abaixe mais, flexione joelhos" |
| Pop-up lento | tempo > 2s | "Pratique explosao no pop-up" |
| Stance errado | pes muito juntos/separados | "Ajuste posicao dos pes" |
| Bracos soltos | bracos longe do corpo | "Use bracos para equilibrio" |

### Intermediate
| Erro | Deteccao (Keypoints) | Feedback |
|------|---------------------|----------|
| Overturning | mudanca brusca + queda | "Curvas mais suaves" |
| Digging rail | inclinacao excessiva | "Menos inclinacao lateral" |
| Peso atras | centro massa deslocado | "Distribua peso no centro" |
| Sem compressao | joelho > 140 graus na curva | "Comprima antes da curva" |
| Timing errado | bottom turn muito tarde | "Inicie curva mais cedo" |

---

## CHECKLIST DE IMPLEMENTACAO

### FASE 1: Infraestrutura Base
- [x] Setup do repositorio Git
- [x] Conectar GitHub com Netlify
- [x] Criar landing page basica
- [ ] Configurar Supabase (banco + storage)
- [ ] Criar estrutura de pastas do projeto

### FASE 2: Coleta de Dados (Golden Standard)
- [ ] Criar lista de manobras para coletar
  - [ ] Remada
  - [ ] Pop-up/Drop
  - [ ] Bottom turn frontside
  - [ ] Bottom turn backside
  - [ ] Trim
- [ ] Coletar videos de profissionais (WSL, tutoriais)
  - [ ] Minimo 10 videos por manobra
  - [ ] Resolucao minima 720p
  - [ ] Angulos variados (lateral, frontal)
- [ ] Coletar videos de instrutores demonstrando tecnica
- [ ] Organizar videos por nivel e manobra

### FASE 3: Modelo de Deteccao de Onda
- [ ] Pesquisar datasets de ondas existentes
- [ ] Anotar dataset proprio (se necessario)
  - [ ] Bounding box da onda
  - [ ] Zona do "pocket"
  - [ ] Whitewash
- [ ] Treinar YOLOv8 customizado para ondas
- [ ] Testar e validar deteccao

### FASE 4: Pose Extraction & Normalizacao
- [ ] Implementar extracao de pose com YOLOv8-Pose
- [ ] Salvar keypoints por frame (JSON/CSV)
- [ ] Implementar normalizacao:
  - [ ] Centralizar quadril em (0,0)
  - [ ] Normalizar escala (altura = 1.0)
- [ ] Opcional: Lifting 3D com VideoPose3D

### FASE 5: Deteccao de Fase
- [ ] Definir criterios para cada fase:
  - [ ] Remada: surfista deitado, atras da onda
  - [ ] Drop: transicao deitado -> em pe
  - [ ] Bottom turn: na base da onda, curvando
  - [ ] Trim: na face da onda, horizontal
- [ ] Implementar classificador de fase
- [ ] Testar com videos diversos

### FASE 6: Classificador de Nivel
- [ ] Implementar calculo de metricas:
  - [ ] Tempo de pop-up
  - [ ] Angulo do joelho
  - [ ] Angulo da cabeca (olhar)
  - [ ] Variancia dos keypoints (estabilidade)
  - [ ] Deteccao de bottom turn
- [ ] Definir thresholds para cada nivel
- [ ] Treinar/ajustar classificador
- [ ] Validar com videos reais

### FASE 7: Biblioteca de Movimentos Ideais
- [ ] Processar videos de profissionais
- [ ] Extrair poses normalizadas por fase
- [ ] Criar "pose media ideal" para cada:
  - [ ] Beginner: Remada ideal
  - [ ] Beginner: Pop-up ideal
  - [ ] Beginner: Stance ideal
  - [ ] Intermediate: Bottom turn ideal
  - [ ] Intermediate: Trim ideal
- [ ] Armazenar em banco vetorial (FAISS ou JSON)

### FASE 8: Sincronizacao Temporal (DTW)
- [ ] Implementar Dynamic Time Warping
- [ ] Definir T=0 como momento do drop
- [ ] Alinhar video do usuario com modelo ideal
- [ ] Testar sincronizacao com casos diversos

### FASE 9: Sistema de Overlay (Ghost)
- [ ] Implementar projecao do esqueleto ideal
- [ ] Sistema de cores:
  - [ ] Verde = alinhado com ideal
  - [ ] Amarelo = pequeno desvio
  - [ ] Vermelho = erro critico
- [ ] Ajustar opacidade do ghost
- [ ] Renderizar video final com overlay

### FASE 10: Sistema de Feedback
- [ ] Criar banco de mensagens de feedback
- [ ] Mapear erros -> mensagens especificas
- [ ] Implementar geracao de relatorio:
  - [ ] Nivel detectado
  - [ ] Erros encontrados
  - [ ] Sugestoes de melhoria
  - [ ] Score geral

### FASE 11: Backend API
- [ ] Criar API com FastAPI
- [ ] Endpoints:
  - [ ] POST /upload - receber video
  - [ ] GET /status/{id} - status processamento
  - [ ] GET /result/{id} - video + feedback
- [ ] Integrar com Supabase Storage
- [ ] Implementar fila de processamento

### FASE 12: Frontend Dashboard
- [ ] Pagina de upload de video
- [ ] Visualizador de video processado
- [ ] Display do nivel detectado
- [ ] Lista de erros e sugestoes
- [ ] Comparacao lado-a-lado (usuario vs ideal)
- [ ] Historico de analises

### FASE 13: Integracao & Deploy
- [ ] Conectar frontend com backend API
- [ ] Deploy do backend (Railway/Render)
- [ ] Configurar Supabase producao
- [ ] Testes end-to-end
- [ ] Monitoramento e logs

---

## Stack Tecnologico

| Area | Tecnologia | Uso |
|------|------------|-----|
| **Linguagem** | Python 3.11+ | Backend, ML |
| **CV Model** | YOLOv8-Pose | Deteccao de pose |
| **Wave Detection** | YOLOv8 custom | Detectar ondas |
| **3D Lifting** | VideoPose3D | Converter 2D->3D |
| **Sync** | FastDTW | Alinhamento temporal |
| **Backend** | FastAPI | API REST |
| **Frontend** | HTML/JS ou React | Dashboard |
| **Hosting** | Netlify | Frontend |
| **Database** | Supabase | PostgreSQL + Storage |
| **Processing** | OpenCV, NumPy | Video/Imagem |

---

## Metricas de Sucesso (MVP)

- [ ] Detectar pose em 95%+ dos frames
- [ ] Classificar nivel com 80%+ precisao
- [ ] Detectar fase correta em 85%+ dos casos
- [ ] Overlay Ghost sincronizado visivelmente correto
- [ ] Tempo de processamento < 2x duracao do video
- [ ] Feedback relevante e acionavel

---

## Referencias e Fontes

- [Swell Surf Camp - Niveis de Surfista](https://swellsurfcamp.com/what-level-of-surfer-am-i/)
- [Solid Surf House - L1 a L4](https://solidsurfhouse.com/surf/surfing-skill-levels-explained-from-l1-to-l4/)
- [ML Surfing - Pocket Detection](https://medium.com/@2oliver.ricken/machine-learning-surfing-15b2ad1158c4)
- [The Inertia - Erros no Bottom Turn](https://www.theinertia.com/surf/5-common-mistakes-surfers-make-with-their-bottom-turn/)
- [YOLOv8 Pose Documentation](https://docs.ultralytics.com/tasks/pose/)

---

*Ultima atualizacao: Dezembro 2024*

// Roda o mesmo Python do projeto (pasta surf/) dentro do navegador, com o Pyodide. O video nao sai do computador.
import { loadPyodide } from "./pyodide/pyodide.mjs";
import { Input, BlobSource, CanvasSink, MP4, QTFF, WEBM, MATROSKA } from "./leitor/mediabunny.min.mjs";

const NUCLEOS = Math.min(6, Math.floor((navigator.hardwareConcurrency || 2) / 2) + 1);
const base = new URL("./", self.location).href;
let py, ajudantes = [], espera = new Map(), proximo = 0;

let contar = () => {};

async function baixar(nome) {
  const r = await fetch(base + nome);
  if (!r.ok) throw new Error(`Não consegui baixar ${nome}`);
  const partes = [], leitor = r.body.getReader();
  for (;;) {
    const { done, value } = await leitor.read();
    if (done) break;
    partes.push(value); contar(value.length);
  }
  return new Uint8Array(await new Blob(partes).arrayBuffer());
}
const baixarJson = async nome => JSON.parse(new TextDecoder().decode(await baixar(nome)));

// Os modelos vem como texto (base64), em partes; cada parte tem um numero inteiro de bytes.
async function baixarModelo(partes) {
  const bytes = (await Promise.all(partes.map(baixar))).map(b64 => {
    if (Uint8Array.fromBase64) return Uint8Array.fromBase64(new TextDecoder().decode(b64));
    const texto = new TextDecoder().decode(b64), blocos = [];
    for (let i = 0; i < texto.length; i += 262144) blocos.push(Uint8Array.from(atob(texto.slice(i, i + 262144)), c => c.charCodeAt(0)));
    return juntar(blocos);
  });
  return juntar(bytes).buffer;
}
function juntar(blocos) {
  const tudo = new Uint8Array(blocos.reduce((n, b) => n + b.length, 0));
  let i = 0;
  for (const b of blocos) { tudo.set(b, i); i += b.length; }
  return tudo;
}

function gravar(pasta, arquivos) {
  const criadas = new Set();
  for (const [nome, conteudo] of Object.entries(arquivos)) {
    const caminho = `${pasta}/${nome}`, dir = caminho.slice(0, caminho.lastIndexOf("/"));
    if (!criadas.has(dir)) { py.FS.mkdirTree(dir); criadas.add(dir); }
    py.FS.writeFile(caminho, conteudo);
  }
}

async function preparar() {
  const lista = await (await fetch(base + "arquivos.json")).json();
  let feito = 0;
  contar = n => { feito += n; postMessage({ tipo: "baixando", fracao: Math.min(feito / lista.total, 1) }); };
  const modelos = {};
  const baixando = Object.entries(lista.modelos).map(async ([tipo, m]) => { modelos[tipo] = await baixarModelo(m.partes); });
  const extensoes = Promise.all(Object.entries(lista.extensoes).map(async ([nome, arquivo]) => [nome, await baixar(arquivo)]));
  const bibliotecas = baixarJson("pyodide/bibliotecas.json"), padrao = baixarJson("pyodide/padrao.json");

  // O Pyodide espera a biblioteca padrao num zip: montamos um aqui, sem compressao, a partir dos arquivos soltos.
  py = await loadPyodide({ indexURL: base + "pyodide/", stdLibURL: URL.createObjectURL(new Blob([zipSimples(await padrao)])) });
  const pacotes = py.runPython("import site; site.getsitepackages()[0]");
  gravar(pacotes, await bibliotecas);
  gravar(pacotes, Object.fromEntries(await extensoes));
  gravar("/app", await (await fetch(base + "surf.json")).json());
  gravar("/app/surf", { "DejaVuSans.ttf": new Uint8Array(await (await fetch(base + "DejaVuSans.ttf")).arrayBuffer()) });
  py.runPython("import sys; sys.path.insert(0, '/app'); import ponte");
  await Promise.all(baixando);

  ajudantes = await Promise.all(Array.from({ length: NUCLEOS }, () => new Promise((ok, falha) => {
    const w = new Worker(base + "modelo.js");
    w.livre = true;
    w.onerror = e => falha(new Error(e.message || "O modelo não abriu neste navegador."));
    w.onmessage = ({ data }) => {
      if (data.pronto) return ok(w);
      if (data.id === undefined) return falha(new Error(data.erro));
      const { ok: resolve, falha: rejeita } = espera.get(data.id);
      espera.delete(data.id); w.livre = true; distribuir();
      data.erro ? rejeita(new Error(data.erro)) : resolve(data);
    };
    w.postMessage({ modelos });
  })));
  py.globals.set("LADOS", py.toPy(Object.fromEntries(Object.entries(lista.modelos).map(([t, m]) => [t, m.lado]))));
}

const fila = [];
function distribuir() {
  for (const w of ajudantes) if (w.livre && fila.length) { w.livre = false; w.postMessage(...fila.shift()); }
}
const pedir = (pedido, levar) => new Promise((ok, falha) => {
  const id = proximo++;
  espera.set(id, { ok, falha });
  fila.push([{ id, ...pedido }, levar]);
  distribuir();
});
// Chamado pelo Python: devolve a saida do modelo.
self.rodarModelo = (tipo, entrada, forma) => { entrada = new Float32Array(entrada); return pedir({ tipo, entrada, forma: [...forma] }, [entrada.buffer]); };
self.avisar = (etapa, fracao) => postMessage({ tipo: "andamento", etapa, fracao });

// Zip minimo, so com arquivos guardados sem compressao.
function zipSimples(arquivos) {
  const tabela = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
  const texto = new TextEncoder(), corpo = [], indice = [];
  let posicao = 0, tamanhoIndice = 0;
  const registro = (campos, n) => { const v = new DataView(new ArrayBuffer(n)); let i = 0; for (const [bytes, x] of campos) { bytes === 4 ? v.setUint32(i, x, true) : v.setUint16(i, x, true); i += bytes; } return new Uint8Array(v.buffer); };
  for (const [nome, conteudo] of Object.entries(arquivos)) {
    const n = texto.encode(nome), d = texto.encode(conteudo);
    let crc = -1;
    for (const b of d) crc = tabela[(crc ^ b) & 255] ^ (crc >>> 8);
    const comum = [[2, 20], [2, 0x800], [2, 0], [2, 0], [2, 0x5a21], [4, ~crc >>> 0], [4, d.length], [4, d.length], [2, n.length], [2, 0]];
    corpo.push(registro([[4, 0x04034b50], ...comum], 30), n, d);
    indice.push(registro([[4, 0x02014b50], [2, 20], ...comum, [2, 0], [2, 0], [2, 0], [4, 0], [4, posicao]], 46), n);
    posicao += 30 + n.length + d.length; tamanhoIndice += 46 + n.length;
  }
  const total = Object.keys(arquivos).length;
  return juntar([...corpo, ...indice, registro([[4, 0x06054b50], [2, 0], [2, 0], [2, total], [2, total], [4, tamanhoIndice], [4, posicao], [2, 0]], 22)]);
}

/* ---- ler o video ---- */

// Abre o arquivo e decodifica em sequencia, sem pular: num video longo e varias vezes mais rapido que o <video>.
// Quando o navegador nao deixa, quem entrega cada quadro e a pagina, pulando no <video> dela.
async function abrirVideo(arquivo) {
  try {
    const entrada = new Input({ source: new BlobSource(arquivo), formats: [MP4, QTFF, WEBM, MATROSKA] });
    const trilha = await entrada.getPrimaryVideoTrack();
    if (typeof VideoDecoder === "undefined" || !trilha || !(await trilha.canDecode())) return null;
    const largura = await trilha.getDisplayWidth(), altura = await trilha.getDisplayHeight(), primeiro = Math.max(0, await trilha.getFirstTimestamp());
    return { trilha, largura, altura, primeiro, duracao: await trilha.computeDuration() };
  } catch (e) { console.warn("leitura direta:", e); return null; }
}
function medida({ largura, altura }, maior) {
  const e = Math.min(1, maior / Math.max(largura, altura));
  return { width: Math.round(largura * e / 2) * 2, height: Math.round(altura * e / 2) * 2, fit: "fill" };
}
async function* quadros(video, tempos, maior) {
  if (video.trilha) {
    const fonte = new CanvasSink(video.trilha, { ...medida(video, maior), poolSize: 3 });
    let i = 0;
    for await (const q of fonte.canvasesAtTimestamps(tempos.map(t => Math.max(t, video.primeiro)))) {
      if (q) yield { t: tempos[i], imagem: q.canvas };
      i++;
    }
  } else for (const t of tempos) yield { t, imagem: await pedirQuadro(t, maior) };
}
let esperaQuadro = null, vez = Promise.resolve();  // um pedido por vez: a pagina so tem um <video>
const pedirQuadro = (t, maior) => vez = vez.catch(() => {}).then(() => new Promise((ok, falha) => { esperaQuadro = { ok, falha }; postMessage({ tipo: "quero-quadro", t, maior }); }));

let aberto = {};
async function abrir(arquivo, reserva) {
  if (aberto.arquivo !== arquivo.id) aberto = { arquivo: arquivo.id, video: (await abrirVideo(arquivo.blob)) || { ...reserva, primeiro: 0 } };
  return aberto.video;
}

/* ---- achar as ondas ---- */
let busca = null, pausa = null, seguir = () => {};  // a busca espera enquanto uma onda e analisada

async function procurar({ arquivo, reserva }) {
  const esta = busca = { parar: false };
  const regras = JSON.parse(py.globals.get("ponte").comecar_busca("video"));
  const video = await abrir(arquivo, reserva), n = Math.max(1, Math.ceil(video.duracao * regras.por_segundo)), ponte = py.globals.get("ponte");
  const tempos = Array.from({ length: n }, (_, i) => i / regras.por_segundo), emVoo = [], comeco = performance.now();
  let feitos = 0, enviadas = 0, parado = 0, mostrando = Promise.resolve();

  const mostrar = acabou => {
    const ondas = JSON.parse(ponte.ondas(acabou));
    for (const o of ondas.slice(enviadas)) { const i = enviadas++; mostrando = mostrando.then(() => o.pequena ? null : capa(video, o)).catch(() => null).then(imagem => { if (!esta.parar) postMessage({ tipo: "onda", i, onda: o, imagem }); }); }
  };
  const receber = async () => {
    const { t, resposta, menor } = emVoo.shift(), r = await resposta;
    ponte.juntar("video", t, r.dados, r.mini, menor);
    feitos++;
    if (feitos % 4 === 0) mostrar(false);
    postMessage({ tipo: "procurando", fracao: feitos / n, segundos: (performance.now() - comeco - parado) / 1000, ate: t });
  };
  for await (const { t, imagem } of quadros(video, tempos, 1280)) {
    if (pausa) { const antes = performance.now(); await pausa; parado += performance.now() - antes; }
    if (esta.parar) return;
    const copia = await createImageBitmap(imagem);
    emVoo.push({ t, menor: Math.min(imagem.width, imagem.height), resposta: pedir({ imagem: copia, ...regras.olhar }, [copia]) });
    if (emVoo.length > ajudantes.length + 2) await receber();
  }
  while (emVoo.length) { if (esta.parar) return; await receber(); }
  mostrar(true);
  await mostrando;
  if (!esta.parar) postMessage({ tipo: "procurou", duracao: video.duracao, segundos: (performance.now() - comeco - parado) / 1000 });
}

// Imagem da onda na lista: um recorte em pe em volta da pessoa, que de longe seria so um ponto.
async function capa(video, onda, marcar) {
  const LARGO = marcar ? 640 : 480, ALTO = marcar ? 640 : 664;
  for await (const { imagem } of quadros(video, [onda.capa], 1280)) {
    const [x0, y0, x1, y1] = onda.caixa, L = imagem.width, A = imagem.height;
    const altura = Math.min(A, L * ALTO / LARGO, Math.max(2.6 * Math.max(x1 - x0, y1 - y0), A / 2.4)), largura = altura * LARGO / ALTO;
    const x = Math.min(Math.max((x0 + x1) / 2 - largura / 2, 0), L - largura), y = Math.min(Math.max((y0 + y1) / 2 - altura / 2, 0), A - altura);
    const t = new OffscreenCanvas(LARGO, ALTO), c = t.getContext("2d"), e = LARGO / largura;
    c.imageSmoothingQuality = "high";
    c.drawImage(imagem, x, y, largura, altura, 0, 0, LARGO, ALTO);
    if (marcar) for (const [cor, grosso] of [["#06231f", 8], ["#fff", 4]]) { c.strokeStyle = cor; c.lineWidth = grosso; c.strokeRect((x0 - x) * e - 6, (y0 - y) * e - 6, (x1 - x0) * e + 12, (y1 - y0) * e + 12); }
    return t.convertToBlob({ type: "image/jpeg", quality: .85 });
  }
}

// Quem esta em pe no trecho, com uma imagem de cada um. E a mesma busca do video longo, so que em 8 segundos.
async function quemEsta(video, inicio, fim, lento) {
  const ponte = py.globals.get("ponte"), regras = JSON.parse(ponte.comecar_busca("trecho"));
  const passo = lento / regras.por_segundo, n = Math.floor((Math.min(fim, video.duracao) - inicio) / passo), pedidos = [];
  for await (const { t, imagem } of quadros(video, Array.from({ length: n }, (_, i) => inicio + i * passo), 1280)) {
    const copia = await createImageBitmap(imagem);
    pedidos.push({ t, menor: Math.min(imagem.width, imagem.height), resposta: pedir({ imagem: copia, ...regras.olhar }, [copia]) });
  }
  for (const { t, menor, resposta } of pedidos) { const r = await resposta; ponte.juntar("trecho", (t - inicio) / lento, r.dados, r.mini, menor); }
  const gente = JSON.parse(ponte.gente()).map(g => ({ t: inicio + g.capa * lento, caixa: g.caixa }));
  if (gente.length > 1) for (const g of gente) g.imagem = await capa(video, { capa: g.t, caixa: g.caixa }, true);
  return gente;
}

/* ---- analisar um trecho ---- */
async function analisar({ arquivo, reserva, inicio, fim, lento, fps, alvo, perguntar, soEle }) {
  const video = await abrir(arquivo, reserva);
  if (perguntar) {
    const gente = await quemEsta(video, inicio, fim, lento);
    if (gente.length > 1) return postMessage({ tipo: "escolha", gente });
  }
  const passo = lento / fps, total = Math.floor((Math.min(fim, video.duracao) - inicio) / passo), ponte = py.globals.get("ponte");
  let i = 0, copia;
  for await (const { imagem } of quadros(video, Array.from({ length: total }, (_, k) => inicio + (k + .5) * passo), 1280)) {
    copia ??= new OffscreenCanvas(imagem.width, imagem.height).getContext("2d", { willReadFrequently: true });
    copia.drawImage(imagem, 0, 0);
    ponte.guardar(copia.getImageData(0, 0, imagem.width, imagem.height).data, imagem.width, imagem.height, i === 0);
    postMessage({ tipo: "lendo", fracao: ++i / total });
  }
  if (!i) throw new Error("não consegui ler este trecho do vídeo");
  const mira = alvo ? py.toPy([(alvo.t - inicio) / lento, ...alvo.caixa]) : undefined;
  const r = await ponte.analisar(fps, py.globals.get("LADOS"), mira, !!soEle);
  postMessage({ tipo: "resultado", resposta: r ? { relatorio: JSON.parse(r[0]), quadros: r[1] } : null });
}

const pronto = preparar();
pronto.then(() => postMessage({ tipo: "pronto" }), e => postMessage({ tipo: "falhou", erro: String(e?.message || e) }));

self.onmessage = async ({ data }) => {
  if (data.quadro !== undefined) { const { ok, falha } = esperaQuadro; return data.quadro ? ok(data.quadro) : falha(new Error("O navegador travou ao ler o vídeo.")); }
  if (data.parar) { if (busca) busca.parar = true; return seguir(); }
  if (data.pausar) { pausa ??= new Promise(ok => seguir = () => { pausa = null; ok(); }); return; }
  if (data.continuar) return seguir();
  const tipo = data.procurar ? "procurar" : "analisar";
  try {
    await pronto;
    await (data.procurar ? procurar(data.procurar) : analisar(data.analisar));
  } catch (e) {
    console.error(e);
    postMessage({ tipo: "erro", em: tipo, erro: String(e?.message || e).trim().split("\n").pop() });
  }
};

// Roda o mesmo Python do projeto (pasta surf/) dentro do navegador, com o Pyodide. O video nao sai do computador.
import { loadPyodide } from "./pyodide/pyodide.mjs";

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
  for (const w of ajudantes) if (w.livre && fila.length) { w.livre = false; const p = fila.shift(); w.postMessage(p, [p.entrada.buffer]); }
}
// Chamado pelo Python: devolve a saida do modelo.
self.rodarModelo = (tipo, entrada, lado) => new Promise((ok, falha) => {
  const id = proximo++;
  espera.set(id, { ok, falha });
  fila.push({ id, tipo, entrada: new Float32Array(entrada), lado });
  distribuir();
});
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

const pronto = preparar();
pronto.then(() => postMessage({ tipo: "pronto" }), e => postMessage({ tipo: "falhou", erro: String(e?.message || e) }));

self.onmessage = async ({ data }) => {
  try {
    await pronto;
    if (data.quadro) return py.globals.get("ponte").guardar(data.quadro, data.largura, data.altura, !!data.primeiro);
    const r = await py.globals.get("ponte").analisar(data.fps, py.globals.get("LADOS"));
    postMessage({ tipo: "resultado", resposta: r ? { relatorio: JSON.parse(r[0]), quadros: r[1] } : null });
  } catch (e) {
    console.error(e);
    postMessage({ tipo: "erro", erro: String(e?.message || e).trim().split("\n").pop() });
  }
};

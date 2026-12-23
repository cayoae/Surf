// Um destes por nucleo do processador: recebe uma imagem e roda os modelos.
importScripts("ort/ort.wasm.min.js");
ort.env.wasm.numThreads = 1;
ort.env.wasm.wasmPaths = new URL("ort/", self.location).href;
const sessoes = {};
const telas = {};

const rodar = async (tipo, entrada, forma) => {
  const s = sessoes[tipo], r = await s.run({ [s.inputNames[0]]: new ort.Tensor("float32", entrada, forma) });
  return r[s.outputNames[0]];
};

function tela(nome, largura, altura) {
  const t = telas[nome] ??= new OffscreenCanvas(largura, altura).getContext("2d", { willReadFrequently: true });
  if (t.canvas.width !== largura || t.canvas.height !== altura) { t.canvas.width = largura; t.canvas.height = altura; }
  t.imageSmoothingQuality = "medium";
  return t;
}

// Canais separados, de 0 a 1, como o modelo espera.
function tensor(rgba, n, destino, inicio) {
  for (let i = 0; i < n; i++) for (let c = 0; c < 3; c++) destino[inicio + c * n + i] = rgba[4 * i + c] / 255;
}

// Fase 1 da busca num video longo: quem aparece no quadro e a chance de cada pessoa estar surfando em pe.
// Faz o mesmo que surf/busca.py (olhar), mas com o canvas do navegador, que e bem mais rapido que o Python daqui.
async function olhar({ imagem, lado, recorte, folga, menor, confianca, sobreposicao }) {
  const L = imagem.width, A = imagem.height, escala = lado / Math.max(L, A), l = Math.round(L * escala), a = Math.round(A * escala);
  const LL = Math.ceil(l / 32) * 32, AA = Math.ceil(a / 32) * 32;  // o modelo so aceita multiplos de 32
  let t = tela("inteira", LL, AA);
  t.fillStyle = "rgb(114,114,114)"; t.fillRect(0, 0, LL, AA); t.drawImage(imagem, 0, 0, l, a);
  const entrada = new Float32Array(3 * LL * AA);
  tensor(t.getImageData(0, 0, LL, AA).data, LL * AA, entrada, 0);
  const saida = await rodar("buscar", entrada, [1, 3, AA, LL]), n = saida.dims[2], d = saida.data, achados = [];
  for (let i = 0; i < n; i++) if (d[4 * n + i] > confianca) {
    const cx = d[i], cy = d[n + i], w = d[2 * n + i] / 2, h = d[3 * n + i] / 2;
    const cabe = (v, m) => Math.min(Math.max(v / escala, 0), m);
    achados.push([cabe(cx - w, L), cabe(cy - h, A), cabe(cx + w, L), cabe(cy + h, A), d[4 * n + i]]);
  }
  achados.sort((p, q) => q[4] - p[4]);
  const area = c => (c[2] - c[0]) * (c[3] - c[1]), pessoas = [];
  for (const c of achados) {
    const igual = p => { const i = Math.max(0, Math.min(c[2], p[2]) - Math.max(c[0], p[0])) * Math.max(0, Math.min(c[3], p[3]) - Math.max(c[1], p[1])); return i / (area(c) + area(p) - i + 1e-9) > sobreposicao; };
    if (!pessoas.some(igual)) pessoas.push(c);
  }
  if (pessoas.length) {
    const k = recorte * recorte, lote = new Float32Array(pessoas.length * 3 * k);
    t = tela("recorte", recorte, recorte);
    pessoas.forEach((c, i) => {
      const m = Math.max(c[2] - c[0], c[3] - c[1], menor * Math.max(L, A)) * folga, s = recorte / m;
      t.fillStyle = "rgb(114,114,114)"; t.fillRect(0, 0, recorte, recorte);
      t.drawImage(imagem, recorte / 2 - (c[0] + c[2]) / 2 * s, recorte / 2 - (c[1] + c[3]) / 2 * s, L * s, A * s);
      tensor(t.getImageData(0, 0, recorte, recorte).data, k, lote, i * 3 * k);
    });
    const notas = (await rodar("surfando", lote, [pessoas.length, 3, recorte, recorte])).data;
    pessoas.forEach((c, i) => c.push(notas[i]));
  }
  t = tela("mini", 160, 90); t.drawImage(imagem, 0, 0, 160, 90);  // para achar os cortes de cena
  const mini = t.getImageData(0, 0, 160, 90).data;
  imagem.close();
  return { dados: Float32Array.from(pessoas.flat()), mini };
}

self.onmessage = async ({ data }) => {
  try {
    if (data.modelos) {
      for (const [tipo, bytes] of Object.entries(data.modelos))
        sessoes[tipo] = await ort.InferenceSession.create(new Uint8Array(bytes), { executionProviders: ["wasm"] });
      return postMessage({ pronto: true });
    }
    if (data.imagem) {
      const r = await olhar(data);
      return postMessage({ id: data.id, ...r }, [r.dados.buffer, r.mini.buffer]);
    }
    const { id, tipo, entrada, lado } = data, saida = await rodar(tipo, entrada, [1, 3, lado, lado]), dados = saida.data.slice();
    postMessage({ id, dados, forma: saida.dims }, [dados.buffer]);
  } catch (e) {
    postMessage({ id: data.id, erro: String(e?.message || e) });
  }
};

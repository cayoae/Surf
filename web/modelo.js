// Um destes por nucleo do processador: recebe a imagem ja preparada e roda o modelo de pose.
importScripts("ort/ort.wasm.min.js");
ort.env.wasm.numThreads = 1;
ort.env.wasm.wasmPaths = new URL("ort/", self.location).href;
const sessoes = {};

self.onmessage = async ({ data }) => {
  try {
    if (data.modelos) {
      for (const [tipo, bytes] of Object.entries(data.modelos))
        sessoes[tipo] = await ort.InferenceSession.create(new Uint8Array(bytes), { executionProviders: ["wasm"] });
      return postMessage({ pronto: true });
    }
    const { id, tipo, entrada, lado } = data, s = sessoes[tipo];
    const r = await s.run({ [s.inputNames[0]]: new ort.Tensor("float32", entrada, [1, 3, lado, lado]) });
    const saida = r[s.outputNames[0]], dados = saida.data.slice();
    postMessage({ id, dados, forma: saida.dims }, [dados.buffer]);
  } catch (e) {
    postMessage({ id: data.id, erro: String(e?.message || e) });
  }
};

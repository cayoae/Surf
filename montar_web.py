"""Monta a versao que roda dentro do navegador, sem instalar nada, na pasta web_pronta/.

    python montar_web.py --pyodide pasta/pyodide --ort pasta/onnxruntime-web/dist --leitor pasta/mediabunny/dist/bundles
        --modelos pasta_dos_onnx

- pyodide: do pacote pyodide-<versao>.tar.bz2 (github.com/pyodide/pyodide/releases)
- ort: do pacote npm onnxruntime-web
- leitor: do pacote npm mediabunny (le o mp4 e entrega os quadros em sequencia)
- modelos: yolo26n.onnx e yolo26s_448.onnx, exportados com
  YOLO("yolo26n-pose.pt").export(format="onnx", imgsz=640, simplify=False, opset=17, dynamic=True)
  YOLO("yolo26s-pose.pt").export(format="onnx", imgsz=448, simplify=False, opset=17)
"""
import argparse
import base64
import json
import shutil
import zipfile
from pathlib import Path

AQUI = Path(__file__).parent
MODELOS = {"buscar": ("yolo26n.onnx", 640), "pose": ("yolo26s_448.onnx", 448), "surfando": (AQUI / "surf/surfando.onnx", 128)}
PACOTES = ("numpy-2", "opencv_python-", "pillow-")
PARTE = 15 * 1024**2  # em base64 cada parte fica com 20 MB, abaixo do limite de publicacao
FORA = ("test", "tests", "idlelib", "ensurepip", "_pyrepl", "f2py", "include", "lib2to3", "turtledemo", "pydoc_data")


def separar(pacote):
    """Separa um pacote em ({arquivo: texto}, {arquivo: binario}). O link publica texto e WebAssembly, nao zip."""
    textos, binarios = {}, {}
    with zipfile.ZipFile(pacote) as z:
        for nome in z.namelist():
            pastas = nome.split("/")
            if nome.endswith(".so"):
                if not any("test" in p for p in pastas):
                    binarios[nome] = z.read(nome)
            elif nome.endswith((".py", "METADATA")) and not set(pastas) & set(FORA):
                textos[nome] = z.read(nome).decode("utf-8", "replace")
    return textos, binarios


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pyodide", type=Path, required=True)
    ap.add_argument("--ort", type=Path, required=True)
    ap.add_argument("--leitor", type=Path, required=True)
    ap.add_argument("--modelos", type=Path, required=True)
    ap.add_argument("--exemplos", type=Path, help="pasta com nome.mp4 dos videos de exemplo e tela/*.webp, as imagens da tela inicial tiradas deles")
    ap.add_argument("--saida", type=Path, default=AQUI / "web_pronta")
    a = ap.parse_args()
    if a.saida.exists():
        shutil.rmtree(a.saida)
    for sub in ("pyodide", "ort", "leitor", "modelos"):
        (a.saida / sub).mkdir(parents=True)

    for nome in ("index.html", "motor.js", "modelo.js"):
        shutil.copy(AQUI / "web" / nome, a.saida)
    for nome in ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "pyodide-lock.json"):
        shutil.copy(a.pyodide / nome, a.saida / "pyodide")
    padrao, _ = separar(a.pyodide / "python_stdlib.zip")
    (a.saida / "pyodide/padrao.json").write_text(json.dumps(padrao, ensure_ascii=False), encoding="utf-8")
    bibliotecas, extensoes = {}, {}
    for f in sorted(a.pyodide.glob("*.whl")):
        if f.name.startswith(PACOTES):
            textos, binarios = separar(f)
            bibliotecas |= textos
            for nome, dados in binarios.items():
                extensoes[nome] = f"pyodide/{nome.split('.')[0].replace('/', '_')}.wasm"
                (a.saida / extensoes[nome]).write_bytes(dados)
    (a.saida / "pyodide/bibliotecas.json").write_text(json.dumps(bibliotecas, ensure_ascii=False), encoding="utf-8")
    for nome in ("ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"):
        shutil.copy(a.ort / nome, a.saida / "ort")

    shutil.copy(a.leitor / "mediabunny.min.mjs", a.saida / "leitor")

    lista = {}
    for tipo, (nome, lado) in MODELOS.items():
        dados = (a.modelos / nome).read_bytes()
        partes = []
        for i in range(0, len(dados), PARTE):
            partes.append(f"modelos/{tipo}_{i // PARTE}.txt")
            (a.saida / partes[-1]).write_bytes(base64.b64encode(dados[i:i + PARTE]))
        lista[tipo] = {"lado": lado, "partes": partes}
    total = sum(f.stat().st_size for sub in ("pyodide", "modelos") for f in (a.saida / sub).iterdir())
    (a.saida / "arquivos.json").write_text(json.dumps({"modelos": lista, "extensoes": extensoes, "total": total}))

    codigo = {f"surf/{p.name}": p.read_text(encoding="utf-8") for p in (AQUI / "surf").glob("*.py") if p.name != "servidor.py"}
    codigo["surf/referencia.json"] = (AQUI / "surf/referencia.json").read_text(encoding="utf-8")
    codigo["ponte.py"] = (AQUI / "web/ponte.py").read_text(encoding="utf-8")
    (a.saida / "surf.json").write_text(json.dumps(codigo, ensure_ascii=False), encoding="utf-8")
    shutil.copy(AQUI / "surf/DejaVuSans.ttf", a.saida)
    shutil.copytree(AQUI / "web/fontes", a.saida / "fontes")
    if a.exemplos:
        shutil.copytree(a.exemplos, a.saida / "exemplos")
    print(f"{a.saida}: {sum(f.stat().st_size for f in a.saida.rglob('*') if f.is_file()) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()

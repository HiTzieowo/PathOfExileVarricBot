"""Detecta parches de PoE 2, los traduce al español y los publica en Discord."""
import html, json, os, re, time
from pathlib import Path

import feedparser
import requests

FEED = "https://allpatchnotes.com/g/path-of-exile-2/feed.xml"
ESTADO = Path("vistos.json")
def limpiar(texto):
    texto = re.sub(r"<li[^>]*>", "\n- ", texto)
    texto = re.sub(r"<(br|/p|/h\d|/ul)[^>]*>", "\n", texto)
    texto = html.unescape(re.sub(r"<[^>]+>", "", texto))
    return re.sub(r"\n\s*\n+", "\n\n", texto).strip()

def partir(texto, limite=1900):
    """Corta por líneas para respetar el límite de Discord."""
    partes, actual = [], ""
    for linea in texto.split("\n"):
        while len(linea) > limite:
            linea, resto = linea[:limite], linea[limite:]
            partes += [p for p in (actual, linea) if p]
            actual, linea = "", resto
        if len(actual) + len(linea) + 1 > limite:
            partes.append(actual)
            actual = ""
        actual += linea + "\n"
    return [p for p in partes + [actual] if p.strip()]

def traducir(texto):
    """Traduce línea por línea con el modelo abierto Opus-MT inglés-español."""
    from transformers import MarianMTModel, MarianTokenizer

    nombre = "Helsinki-NLP/opus-mt-tc-big-en-es"
    tokenizador = MarianTokenizer.from_pretrained(nombre)
    modelo = MarianMTModel.from_pretrained(nombre, use_safetensors=True)

    lineas = texto.split("\n")
    llenas = [i for i, l in enumerate(lineas) if l.strip()]
    for n in range(0, len(llenas), 8):
        grupo = llenas[n:n + 8]
        # Se saca el guion de la viñeta para traducir solo la frase
        frases = [lineas[i].removeprefix("- ") for i in grupo]
        datos = tokenizador(frases, return_tensors="pt", padding=True,
                            truncation=True, max_length=512)
        salida = modelo.generate(**datos, max_length=512)
        for i, t in zip(grupo, tokenizador.batch_decode(salida, skip_special_tokens=True)):
            vineta = "- " if lineas[i].startswith("- ") else ""
            lineas[i] = vineta + t
    return "\n".join(lineas)

def publicar(mensaje):
    for parte in partir(mensaje):
        r = requests.post(os.environ["DISCORD_WEBHOOK"],
                          json={"content": parte, "allowed_mentions": {"parse": []}},
                          timeout=30)
        r.raise_for_status()
        time.sleep(1.5)

def main():
    r = requests.get(FEED, timeout=30, headers={"User-Agent": "bot-parches-poe2"})
    r.raise_for_status()
    entradas = feedparser.parse(r.content).entries
    if not entradas:
        raise SystemExit("El feed vino vacío o no se pudo leer.")

    ids = [e.get("id") or e.link for e in entradas]
    if ESTADO.exists():
        vistos = json.loads(ESTADO.read_text())
    else:
        # Primera vez: publica solo el más nuevo, para no inundar el canal
        vistos = ids[1:]

    for ident, e in reversed(list(zip(ids, entradas))):
        if ident in vistos:
            continue
        cuerpo = e.content[0].value if e.get("content") else e.get("summary", "")
        texto = traducir(f"{e.title}\n\n{limpiar(cuerpo)}")
        publicar(f"**Nuevo parche de PoE 2**\n{texto}\n\nOriginal: <{e.link}>")
        vistos.append(ident)
        ESTADO.write_text(json.dumps(vistos[-500:]))

if __name__ == "__main__":
    main()

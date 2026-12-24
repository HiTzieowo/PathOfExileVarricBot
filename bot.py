"""Detecta parches de PoE 2, los traduce al español y los publica en Discord."""
import html, json, os, re, time
from pathlib import Path

import argostranslate.package
import argostranslate.translate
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

def preparar_traductor():
    """Descarga el modelo inglés-español si todavía no está."""
    instalados = argostranslate.package.get_installed_packages()
    if any(p.from_code == "en" and p.to_code == "es" for p in instalados):
        return
    argostranslate.package.update_package_index()
    modelo = next(p for p in argostranslate.package.get_available_packages()
                  if p.from_code == "en" and p.to_code == "es")
    argostranslate.package.install_from_path(modelo.download())

def traducir(texto):
    preparar_traductor()
    return argostranslate.translate.translate(texto, "en", "es")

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

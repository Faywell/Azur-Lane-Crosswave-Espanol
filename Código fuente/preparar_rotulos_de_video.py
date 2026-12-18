"""Genera subtítulos gráficos en ASS a partir del inventario de rótulos revisado."""

import argparse
import json
import math
import os
from pathlib import Path

from PIL import ImageFont

ANCHO_VIDEO = 1920
ALTO_VIDEO = 1080

ENCABEZADO = """[Script Info]
Title: Rótulos en español para Azur Lane Crosswave
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Texto,Segoe UI Semibold,27,&H00FEF8F3,&H00FEF8F3,&H001D1510,&H80000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def instante(centisegundos):
    minutos, resto = divmod(centisegundos, 6000)
    segundos, fraccion = divmod(resto, 100)
    horas, minutos = divmod(minutos, 60)
    return f"{horas}:{minutos:02d}:{segundos:02d}.{fraccion:02d}"


def rectangulo(x, y, ancho, alto, posicion, color):
    return (rf"{{\an7{posicion(x,y)}\p1\bord0\shad0\1c&H{color}&}}"
            f"m 0 0 l {ancho} 0 {ancho} {alto} 0 {alto}" r"{\p0}")


def dialogo(capa, inicio, fin, texto):
    return f"Dialogue: {capa},{instante(inicio)},{instante(fin)},Texto,,0,0,0,,{texto}"


def pintar(etiqueta, velocidad=None):
    texto = etiqueta["texto"]
    if any(c in texto for c in "{}\\\r\n"):
        raise ValueError(f"Control de subtítulos inesperado en {texto!r}")
    x, y = etiqueta["x"], etiqueta["y"]
    ancho, alto = etiqueta["ancho"], etiqueta["alto"]
    lema = etiqueta.get("tema") == "lema"
    if velocidad:
        inicio = max(0, math.floor(100 * (y - ALTO_VIDEO - 8) / velocidad))
        fin = math.ceil(100 * (y + alto + 8) / velocidad)

        def ubicar(a, b):
            return (rf"\move({a:.1f},{b - velocidad * inicio / 100:.1f},"
                    rf"{a:.1f},{b - velocidad * fin / 100:.1f})")
    else:
        inicio = round(100 * etiqueta["inicio"])
        fin = round(100 * etiqueta["fin"])

        def ubicar(a, b):
            return rf"\pos({a:.1f},{b:.1f})"

    color = "6B4520" if lema else "281B10"
    if velocidad:
        # El texto en la segunda columna empieza en x=623.
        maximo = 613 - x if ":" not in texto else 1070 - x
        puntos = min(33, max(20, round(alto + 1)))
    else:
        maximo = ancho - 12
        puntos = 56 if lema else 30
    ruta_fuente = Path(os.environ["WINDIR"]) / "Fonts/seguisb.ttf"
    fuente = ImageFont.truetype(str(ruta_fuente), puntos)
    while fuente.getlength(texto) > maximo and puntos > 15:
        puntos -= 1
        fuente = ImageFont.truetype(str(ruta_fuente), puntos)
    largo = fuente.getlength(texto)
    if largo > maximo:
        raise ValueError(f"El rótulo {texto!r} excede el ancho disponible")
    _, superior, _, inferior = fuente.getbbox(texto)
    vertical = y + (alto - (inferior - superior)) / 2 - 1
    horizontal = x + (ancho - largo) / 2 if lema else x + 3
    margen = 4 if velocidad else 0
    ancho_fondo = max(ancho, min(maximo, largo * 1.08 + 7)) if velocidad else ancho
    mascara = rectangulo(x - margen, y - margen, math.ceil(ancho_fondo + margen * 2),
                         math.ceil(alto + margen * 2), ubicar, color)
    estilo = rf"{{\an7{ubicar(horizontal, vertical)}\fs{puntos}\1c&HFCF8EF&"
    estilo += r"\i1}" if lema else "}"
    return (dialogo(0, inicio, fin, mascara), dialogo(1, inicio, fin, estilo + texto))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path)
    args = parser.parse_args()
    raiz = Path(__file__).resolve().parent.parent
    origen = raiz / "Código fuente/Traducción/Rótulos de videos.json"
    videos = json.loads(origen.read_text(encoding="utf-8-sig"))
    destino = args.destino.resolve()
    if not destino.is_relative_to(raiz):
        raise ValueError("Los subtítulos compilados deben quedar dentro del proyecto")
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, datos in videos.items():
        creditos = datos.get("creditos", ())
        rotulos = datos.get("rotulos", ())
        eventos = [linea for rotulo in creditos for linea in pintar(rotulo, datos["velocidad"])]
        eventos.extend(linea for rotulo in rotulos for linea in pintar(rotulo))
        (destino / f"{nombre}.ass").write_text(ENCABEZADO + "\n".join(eventos) + "\n", encoding="utf-8-sig")
        print(f"{nombre}: {len(eventos) // 2} rótulos")


if __name__ == "__main__":
    main()

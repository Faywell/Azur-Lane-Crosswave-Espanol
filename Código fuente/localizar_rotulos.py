"""Sustituye rótulos integrados en atlas de SpriteStudio."""

import argparse
import hashlib
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from inspeccionar_textura import leer_bgra
from localizar_titulo import campos, grabar_texturas, vector
from recursos_unreal import exportar, guardar

def celdas_de(modelo, nombre):
    exportacion, = modelo["Exports"]
    lista = campos(exportacion["Data"])["CellmapList"]
    mapa, = [campos(m["Value"]) for m in lista
             if campos(m["Value"])["CellMapName"] == nombre]
    celdas = {}
    for entrada in mapa["Cells"]:
        celda = campos(entrada["Value"])
        clave = celda["CellName"]
        if clave in celdas:
            raise ValueError(f"Celda de SpriteStudio duplicada: {clave}")
        x, y = vector(celda["Pos"])
        w, h = vector(celda["Size"])
        celdas[clave] = ((x, y, x + w, y + h), bool(celda["Rotated"]))
    return celdas


def pintar(tamano, texto, datos):
    ancho, alto = tamano
    imagen = Image.new("RGBA", tamano)
    dibujo = ImageDraw.Draw(imagen)
    margen = datos.get("margen", 3)
    borde = datos.get("borde", 1)
    alineacion = datos.get("alineacion", "center")
    espaciado = datos.get("espaciado", 0)
    tipografia = Path(os.environ["WINDIR"]) / "Fonts/bahnschrift.ttf"
    for puntos in range(datos["puntos"], 7, -1):
        fuente = ImageFont.truetype(str(tipografia), puntos)
        fuente.set_variation_by_name(datos.get("variante", "Bold SemiCondensed"))
        x1, y1, x2, y2 = dibujo.multiline_textbbox(
            (0, 0), texto, font=fuente, spacing=espaciado, stroke_width=borde, align=alineacion)
        if x2 - x1 <= ancho - 2 * margen and y2 - y1 <= alto - 2 * margen:
            break
    else:
        raise ValueError(f"El rótulo {texto!r} no cabe en {ancho} × {alto}")
    anchura = x2 - x1
    x = {"left": margen, "center": (ancho - anchura) // 2,
         "right": ancho - anchura - margen}[alineacion]
    y = (alto - (y2 - y1)) // 2
    dibujo.multiline_text((x - x1, y - y1), texto, font=fuente, spacing=espaciado,
                          fill=datos.get("color", "#fbfcff"),
                          stroke_width=borde, stroke_fill=datos["contorno"], align=alineacion)
    if angulo := datos.get("angulo"):
        imagen = imagen.rotate(angulo, resample=Image.Resampling.BICUBIC)
    caja = imagen.getbbox()
    if caja is None or caja[0] == 0 or caja[1] == 0 or caja[2] == ancho or caja[3] == alto:
        raise ValueError(f"El rótulo {texto!r} toca el borde de su zona")
    return imagen


def limpiar_banda(celda, zona, pendiente, umbral):
    """Reconstruye el fondo bajo una etiqueta a partir de los píxeles de sus bordes."""
    banda = celda.crop(zona)
    w, h = banda.size
    x0, y0, x1, _ = zona
    pixeles = banda.load()
    muestras = celda.load()
    if w < 8 or h < 3:
        raise ValueError("La banda de texto es demasiado pequeña")
    for y in range(h):
        if umbral is None and (pixeles[0, y][3] == 0 or pixeles[w - 1, y][3] == 0):
            raise ValueError("La banda alcanza los bordes transparentes del botón")
        for x in range(1, w - 1):
            if umbral is not None and pixeles[x, y][3] < umbral:
                continue
            factor = x / (w - 1)
            y_izquierda = y + y0 - round(x * pendiente)
            y_derecha = y + y0 + round((w - 1 - x) * pendiente)
            izquierda = muestras[x0, y_izquierda] if 0 <= y_izquierda < celda.height else pixeles[0, y]
            derecha = muestras[x1 - 1, y_derecha] if 0 <= y_derecha < celda.height else pixeles[w - 1, y]
            if izquierda[3] == 0:
                izquierda = pixeles[0, y]
            if derecha[3] == 0:
                derecha = pixeles[w - 1, y]
            pixeles[x, y] = tuple(round(a + (b - a) * factor)
                                    for a, b in zip(izquierda, derecha))
    return banda


def componer_atlas(exportacion, datos, celdas):
    ancho, alto, pixeles = leer_bgra({"Exports": [exportacion]})
    nombre_atlas = exportacion["ObjectName"]
    original = Image.frombytes("RGBA", (ancho, alto), pixeles, "raw", "BGRA")
    salida = original.copy()
    zonas = []
    for nombre, especificacion in datos["rotulos"].items():
        celda = especificacion.get("celda", nombre)
        (ax, ay, bx, by), rotada = (
            celdas[celda] if celdas is not None else ((0, 0, ancho, alto), False))
        x, y, derecha, abajo = especificacion.get(
            "banda", especificacion.get("zona", (0, 0, bx - ax, by - ay)))
        caja = (ax + x, ay + y, ax + derecha, ay + abajo)
        if (rotada or not (0 <= ax <= caja[0] < caja[2] <= bx <= ancho)
                or not (0 <= ay <= caja[1] < caja[3] <= by <= alto)):
            raise ValueError(f"Zona de texto inadmisible en {nombre_atlas}, {nombre}")
        if any(max(caja[0], z[0]) < min(caja[2], z[2])
               and max(caja[1], z[1]) < min(caja[3], z[3]) for z in zonas):
            raise ValueError(f"Zonas de texto superpuestas en {nombre_atlas}, {nombre}")
        zonas.append(caja)
        tamanio = derecha - x, abajo - y
        if especificacion.get("ocultar"):
            salida.paste((0, 0, 0, 0), caja)
            continue
        texto = pintar(tamanio, especificacion["texto"], especificacion)
        if "banda" in especificacion:
            fondo = limpiar_banda(original.crop((ax, ay, bx, by)), (x, y, derecha, abajo),
                                   especificacion.get("pendiente", 0), especificacion.get("umbral_alfa"))
            texto = Image.alpha_composite(fondo, texto)
        elif "muestra" in especificacion:
            inicio, fin = especificacion["muestra"]
            if not 0 <= inicio < fin <= bx - ax or fin > x:
                raise ValueError(f"Muestra de fondo no admisible en {nombre_atlas}, {nombre}")
            muestra = original.crop((ax + inicio, caja[1], ax + fin, caja[3]))
            fondo = Image.new("RGBA", tamanio)
            for columna in range(0, tamanio[0], muestra.width):
                fondo.paste(muestra, (columna, 0))
            texto = Image.alpha_composite(fondo, texto)
        elif "cartela" in especificacion:
            fondo = original.crop(caja)
            cartela = Image.new("RGBA", tamanio)
            ImageDraw.Draw(cartela).rounded_rectangle(
                (0, 0, tamanio[0] - 1, tamanio[1] - 1), radius=3,
                fill=especificacion["cartela"])
            texto = Image.alpha_composite(Image.alpha_composite(fondo, cartela), texto)
        salida.paste(texto, caja[:2])

    control = original.copy()
    for zona in zonas:
        control.paste(salida.crop(zona), zona[:2])
    if control.tobytes() != salida.tobytes():
        raise ValueError(f"Cambiaron píxeles fuera de las zonas aprobadas: {nombre_atlas}")
    return salida


def preparar(guia, fuente, almacen, modelos, ruta, datos):
    origen = fuente / ruta
    temporales = modelos / ruta.parent
    temporales.mkdir(parents=True, exist_ok=True)
    modelo = exportar(guia, origen, temporales / f"{origen.stem} inglés.json")
    estructura = None
    if "sprite" in datos:
        sprite = fuente / datos["sprite"]
        if origen.parent != sprite.parent:
            raise ValueError("La textura y su proyecto de SpriteStudio deben compartir carpeta")
        estructura = exportar(guia, sprite, temporales / f"{sprite.stem} celdas.json")
    configuraciones = datos.get("exportaciones", {origen.stem: datos})
    salidas = {}
    for nombre, especificacion in configuraciones.items():
        numero, = [i for i, e in enumerate(modelo["Exports"]) if e["ObjectName"] == nombre]
        celdas = celdas_de(estructura, nombre) if estructura else None
        salida = componer_atlas(modelo["Exports"][numero], especificacion, celdas)
        salida.save(temporales / f"{origen.stem} {nombre} español.png"
                    if len(configuraciones) > 1 else temporales / f"{origen.stem} español.png")
        salidas[numero] = salida
    return grabar_texturas(guia, almacen / ruta.parent, origen, modelo, salidas,
                           temporales / f"{origen.stem} comprobado.json")


def main():
    from construir_piloto import leer_json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("herramienta", type=Path)
    args = parser.parse_args()
    raiz = Path(__file__).resolve().parent.parent
    fuente = raiz / "Código fuente/Insumos de reconstrucción/Steam inglés"
    arte = raiz / "Temporales/Interfaz localizada"
    almacen = arte / "Contenido"
    config = leer_json(raiz / "Código fuente/Traducción/Rótulos de atlas.json")
    huellas = {}
    for recurso, datos in config.items():
        ruta = Path(recurso)
        if ruta.parts[:2] != ("Azurlane", "Content") or ".." in ruta.parts:
            raise ValueError(f"Ruta de textura no admisible: {recurso}")
        archivos = preparar(args.herramienta.resolve(), fuente, almacen,
                            arte / "Modelos de atlas", ruta, datos)
        huellas.update({f.relative_to(almacen).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                        for f in archivos})
    guardar(arte / "Verificación de rótulos de atlas.json", {"archivos": huellas})
    print(f"{len(config)} atlas, {len(huellas)} archivos")


if __name__ == "__main__":
    main()

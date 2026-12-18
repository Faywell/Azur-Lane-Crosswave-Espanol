"""Compone las etiquetas en español dentro de las celdas del menú inicial."""

import argparse
import base64
import hashlib
import os
from pathlib import Path

from inspeccionar_textura import INICIO_BGRA, leer_bgra
from PIL import Image, ImageDraw, ImageFont
from recursos_unreal import exportar, guardar

ATLAS = "T_title_parts_anm_01"
ETIQUETAS = {
    "NewCell_1": ("NUEVA PARTIDA", False),
    "NewCell_2": ("NUEVA PARTIDA", True),
    "NewCell_3": ("CARGAR", False),
    "NewCell_4": ("CARGAR", True),
    "NewCell_5": ("OPCIONES", False),
    "NewCell_6": ("OPCIONES", True),
}


def campos(propiedades):
    return {propiedad["Name"]: propiedad.get("Value") for propiedad in propiedades}


def vector(propiedad):
    valores, = propiedad
    valor = valores["Value"]
    x, y = float(valor["X"]), float(valor["Y"])
    if not x.is_integer() or not y.is_integer():
        raise ValueError("La celda de SpriteStudio no está alineada al píxel.")
    return int(x), int(y)


def leer_celdas(modelo, ancho, alto):
    exportacion, = modelo["Exports"]
    mapa, = campos(exportacion["Data"])["CellmapList"]
    datos = campos(mapa["Value"])
    if datos["CellMapName"] != ATLAS or vector(datos["PixelSize"]) != (ancho, alto):
        raise ValueError("El mapa de SpriteStudio no corresponde al atlas de título.")
    celdas = {}
    for dato in datos["Cells"]:
        celda = campos(dato["Value"])
        if celda["Rotated"] or celda["CellName"] in celdas:
            raise ValueError("El atlas contiene una celda rotada o duplicada.")
        x, y = vector(celda["Pos"])
        w, h = vector(celda["Size"])
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > ancho or y + h > alto:
            raise ValueError("Una celda está fuera del atlas.")
        celdas[celda["CellName"]] = (x, y, x + w, y + h)
    if celdas.keys() != (ETIQUETAS.keys() | {"NewCell"}):
        raise ValueError("No se reconocen las siete celdas del título.")
    for izquierda, (ax, ay, bx, by) in celdas.items():
        for derecha, (cx, cy, dx, dy) in celdas.items():
            if izquierda != derecha and max(ax, cx) < min(bx, dx) and max(ay, cy) < min(by, dy):
                raise ValueError("Hay celdas gráficas superpuestas.")
    return celdas


def rotular(texto, w, h, resaltado, *, centrar):
    imagen = Image.new("RGBA", (w, h))
    dibujo = ImageDraw.Draw(imagen)
    ruta_fuente = Path(os.environ["WINDIR"]) / "Fonts/bahnschrift.ttf"
    borde = 2
    for puntos in range(39, 17, -1):
        fuente = ImageFont.truetype(str(ruta_fuente), puntos)
        fuente.set_variation_by_name("Bold SemiCondensed")
        x1, y1, x2, y2 = dibujo.textbbox((0, 0), texto, font=fuente, stroke_width=borde)
        ancho, alto = x2 - x1, y2 - y1
        if ancho <= w - 6 and alto <= h - 4:
            break
    else:
        raise ValueError(f"El rótulo {texto!r} no cabe en su celda.")
    x = ((w - ancho) // 2 if centrar else 3) - x1
    y = (h - alto) // 2 - y1
    color = "#ffcf57" if resaltado else "#f4f8ff"
    dibujo.text((x, y), texto, font=fuente, fill=color, stroke_width=borde, stroke_fill="#152654")
    caja = imagen.getbbox()
    if caja is None or caja[0] == 0 or caja[1] == 0 or caja[2] == w or caja[3] == h:
        raise ValueError(f"El rótulo {texto!r} llega al borde de su celda.")
    return imagen


def componer(imagen, etiquetas, *, centrar=False):
    salida = imagen.copy()
    for caja, texto, resaltado in etiquetas:
        x, y, derecha, abajo = caja
        salida.paste(rotular(texto, derecha - x, abajo - y, resaltado, centrar=centrar), (x, y))
    return salida


def grabar_texturas(guia, raiz, origen, modelo, salidas, comprobacion):
    uexp = origen.with_suffix(".uexp")
    datos = uexp.read_bytes()
    modificado = bytearray(datos)
    esperados = {}
    for numero, salida in salidas.items():
        exportacion = modelo["Exports"][numero]
        cola = base64.b64decode(exportacion["Extras"], validate=True)
        _, _, original = leer_bgra({"Exports": [exportacion]})
        pixeles = salida.tobytes("raw", "BGRA")
        if len(pixeles) != len(original) or datos.count(cola) != 1:
            raise ValueError(f"Los datos de {origen.name} no se pueden sustituir inequívocamente.")
        indice = datos.index(cola) + INICIO_BGRA
        modificado[indice:indice + len(original)] = pixeles
        esperados[numero] = pixeles
    destino = raiz / origen.name
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(origen.read_bytes())
    destino.with_suffix(".uexp").write_bytes(modificado)
    relectura = exportar(guia, destino, comprobacion)
    for numero, (antes, despues) in enumerate(zip(modelo["Exports"], relectura["Exports"], strict=True)):
        if numero in esperados:
            _, _, recuperados = leer_bgra({"Exports": [despues]})
            if recuperados != esperados[numero]:
                raise ValueError(f"No se recuperaron los píxeles localizados de {destino.name}.")
        elif antes["Extras"] != despues["Extras"]:
            raise ValueError(f"Cambiaron datos de una textura ajena en {destino.name}.")
        if {k: v for k, v in antes.items() if k != "Extras"} != {
                k: v for k, v in despues.items() if k != "Extras"}:
            raise ValueError(f"Los metadatos de {destino.name} cambiaron durante la preparación.")
    return destino, destino.with_suffix(".uexp")


def localizar(guia):
    raiz = Path(__file__).resolve().parent.parent
    fuente = raiz / "Código fuente/Insumos de reconstrucción/Steam inglés"
    base = fuente / "Azurlane/Content/System/Title"
    temporal = raiz / "Temporales/Interfaz localizada"
    almacen = temporal / "Contenido"
    modelos = temporal / "Modelos"
    modelos.mkdir(parents=True, exist_ok=True)
    modelos_atlas = exportar(guia, next(base.rglob("SS_title_parts_anm_01.uasset")), modelos / "SpriteStudio.json")
    archivos = {}
    for nombre in (ATLAS, "Exit1", "Exit2"):
        origen = next(base.rglob(f"{nombre}.uasset"))
        modelo = exportar(guia, origen, modelos / f"{nombre} inglés.json")
        w, h, bgra = leer_bgra(modelo)
        imagen = Image.frombytes("RGBA", (w, h), bgra, "raw", "BGRA")
        if nombre == ATLAS:
            celdas = leer_celdas(modelos_atlas, w, h)
            etiquetas = [(celdas[c], *rotulo) for c, rotulo in ETIQUETAS.items()]
            salida = componer(imagen, etiquetas)
            control = imagen.copy()
            for caja, _, _ in etiquetas:
                control.paste(salida.crop(caja), caja[:2])
            if control.tobytes() != salida.tobytes():
                raise ValueError("Cambiaron píxeles fuera de las celdas de texto.")
        else:
            if (w, h) != (165, 40):
                raise ValueError("El botón de salida tiene dimensiones desconocidas.")
            salida = componer(imagen, [((0, 0, w, h), "SALIR", nombre == "Exit1")], centrar=True)
        relativa = origen.relative_to(fuente)
        destinos = grabar_texturas(
            guia, almacen / relativa.parent, origen, modelo, {0: salida}, modelos / f"{nombre} español.json"
        )
        salida.save(temporal / f"{nombre} español.png")
        for destino in destinos:
            archivos[destino.relative_to(almacen).as_posix()] = hashlib.sha256(destino.read_bytes()).hexdigest()

    guardar(temporal / "Verificación de texturas de título.json", {
        "archivos": archivos,
        "rotulos": ["NUEVA PARTIDA", "CARGAR", "OPCIONES", "SALIR"],
        "coordenadas_atlas": celdas,
    })
    print(f"Rótulos reconstruidos y releídos en {len(archivos) // 2} recursos.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uassetgui", type=Path)
    argumentos = parser.parse_args()
    localizar(argumentos.uassetgui.resolve())

"""Localiza el aviso de arranque conservando los bloques DXT1 ajenos a los rótulos."""

import argparse
import base64
import hashlib
import io
import struct
from pathlib import Path

from PIL import Image

from localizar_rotulos import pintar
from recursos_unreal import exportar, guardar

RECURSO = Path("Azurlane/Content/Main/Texture/logo_Copy.uasset")
ROTULOS = (
    ((740, 308, 1148, 396), "Aviso", {"puntos": 69, "color": "#ff392b", "borde": 2, "contorno": "#70201a"}),
    ((1076, 396, 1136, 408), "", {}),
    ((120, 468, 1800, 616),
     "La ley prohíbe estrictamente distribuir este juego en Internet sin permiso del titular\n"
     "de los derechos de autor, así como descargar una copia distribuida ilegalmente.\n"
     "Gracias por tu comprensión y colaboración.",
     {"puntos": 40, "borde": 0, "contorno": "#000000", "variante": "Regular", "espaciado": 8}),
)


def preparar(herramienta):
    raiz = Path(__file__).resolve().parent.parent
    original = raiz / "Código fuente/Insumos de reconstrucción/Steam inglés" / RECURSO
    salida = raiz / "Temporales/Interfaz localizada"
    modelos = salida / "Aviso de arranque"
    modelos.mkdir(parents=True, exist_ok=True)
    modelo = exportar(herramienta, original, modelos / "Inglés.json")
    exportacion, = modelo["Exports"]
    cola = base64.b64decode(exportacion["Extras"], validate=True)
    ancho, alto = struct.unpack_from("<II", cola, 24)
    mip, cocido, flags, cantidad, tamano = struct.unpack_from("<IIIII", cola, 52)
    if (ancho, alto, mip, cocido, flags, cantidad, tamano) != (1920, 1080, 1, 1, 72, 1036800, 1036800):
        raise ValueError("Las dimensiones o los datos de la textura del aviso no coinciden")
    if cola[40:48] != b"PF_DXT1\0" or len(cola) != 80 + tamano + 20:
        raise ValueError("El aviso no contiene el mip DXT1 esperado")
    fourcc = int.from_bytes(b"DXT1", "little")
    campos = [124, 0x81007, alto, ancho, tamano, 0, 0] + [0] * 11
    campos += [32, 4, fourcc, 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0]
    cabecera = b"DDS " + struct.pack("<31I", *campos)
    bloques = cola[80:80 + tamano]
    modificados = bytearray(bloques)
    for (x, y, derecha, abajo), texto, especificacion in ROTULOS:
        if any(pos % 4 for pos in (x, y, derecha, abajo)):
            raise ValueError("Los rótulos deben abarcar bloques DXT1 completos")
        w, h = derecha - x, abajo - y
        fondo = Image.new("RGBA", (w, h), "#000000")
        if texto:
            fondo.alpha_composite(pintar((w, h), texto, especificacion))
        archivo_dds = io.BytesIO()
        fondo.convert("RGB").save(archivo_dds, format="DDS", pixel_format="DXT1")
        fila = w // 4 * 8
        carga = archivo_dds.getvalue()[128:]
        if len(carga) != fila * (h // 4):
            raise ValueError("El codificador no generó el DXT1 esperado")
        for r in range(h // 4):
            inicio = ((y // 4 + r) * (ancho // 4) + x // 4) * 8
            modificados[inicio:inicio + fila] = carga[r * fila:(r + 1) * fila]
    destino = salida / "Contenido" / RECURSO
    destino.parent.mkdir(parents=True, exist_ok=True)
    datos = original.with_suffix(".uexp").read_bytes()
    if datos.count(cola) != 1:
        raise ValueError("No se puede identificar el bloque de textura inequívocamente")
    destino.write_bytes(original.read_bytes())
    cola_nueva = cola[:80] + modificados + cola[80 + tamano:]
    destino.with_suffix(".uexp").write_bytes(datos.replace(cola, cola_nueva, 1))
    esperado = dict(exportacion, Extras=base64.b64encode(cola_nueva).decode("ascii"))
    if exportar(herramienta, destino, modelos / "Español comprobado.json")["Exports"] != [esperado]:
        raise ValueError("La relectura no reprodujo la textura y sus metadatos")
    Image.open(io.BytesIO(cabecera + modificados)).save(modelos / "Aviso en español.png")
    guardar(salida / "Verificación del aviso de arranque.json", {"archivos": {
        ruta.relative_to(salida / "Contenido").as_posix(): hashlib.sha256(ruta.read_bytes()).hexdigest()
        for ruta in (destino, destino.with_suffix(".uexp"))
    }})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uassetgui", type=Path)
    preparar(parser.parse_args().uassetgui.resolve(strict=True))

"""Obtiene una vista PNG de una textura BGRA del menú sin modificar el recurso."""

import argparse
import base64
import json
import struct
import zlib
from pathlib import Path

INICIO_BGRA = 84


def leer_bgra(modelo):
    exportacion, = modelo["Exports"]
    extras = base64.b64decode(exportacion["Extras"], validate=True)
    if len(extras) < 104 or extras[40:52] != b"PF_B8G8R8A8\0":
        raise ValueError("El recurso no coincide con la variante de textura BGRA del menú.")
    ancho, alto = struct.unpack_from("<II", extras, 24)
    mips, cocido, flags, elementos, tamano = struct.unpack_from("<IIIII", extras, 56)
    if (mips, cocido, flags) != (1, 1, 72) or elementos != tamano or tamano != ancho * alto * 4:
        raise ValueError("La textura no tiene un solo nivel BGRA de datos en línea.")
    inicio = INICIO_BGRA
    fin = inicio + tamano
    if not ancho or not alto or fin + 20 != len(extras):
        raise ValueError("El tamaño de los datos BGRA no coincide con el recurso.")
    if struct.unpack_from("<III", extras, fin) != (ancho, alto, 1):
        raise ValueError("Las dimensiones del nivel no coinciden con la textura.")
    return ancho, alto, extras[inicio:fin]


def bloque_png(tipo, carga):
    return struct.pack(">I", len(carga)) + tipo + carga + struct.pack(">I", zlib.crc32(tipo + carga))


def obtener_png(ancho, alto, bgra):
    rgba = bytearray(bgra)
    rgba[0::4], rgba[2::4] = rgba[2::4], rgba[0::4]
    ancho_fila = ancho * 4
    filas = b"".join(b"\0" + rgba[i : i + ancho_fila] for i in range(0, len(rgba), ancho_fila))
    cabecera = struct.pack(">IIBBBBB", ancho, alto, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + bloque_png(b"IHDR", cabecera)
        + bloque_png(b"IDAT", zlib.compress(filas))
        + bloque_png(b"IEND", b"")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modelo", type=Path, help="JSON de UAssetGUI extraído desde el recurso")
    argumentos = parser.parse_args()
    raiz = Path(__file__).resolve().parent.parent
    modelo = argumentos.modelo.resolve()
    if not modelo.is_relative_to(raiz / "Temporales") or modelo.suffix.lower() != ".json":
        raise ValueError("Indica un modelo JSON extraído en Temporales del proyecto.")
    datos = json.loads(modelo.read_text(encoding="utf-8-sig"))
    ancho, alto, pixeles = leer_bgra(datos)
    resultado = modelo.with_suffix(".png")
    if resultado.exists() and resultado.is_symlink():
        raise ValueError("La vista previa debe quedar en una ruta física del proyecto.")
    resultado.write_bytes(obtener_png(ancho, alto, pixeles))
    print(f"{resultado.name}: {ancho} × {alto}")


if __name__ == "__main__":
    main()

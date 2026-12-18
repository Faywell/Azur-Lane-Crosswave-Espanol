"""Inventario y edición de guiones FsScriptAsset de Crosswave para Steam."""

import argparse
import base64
import hashlib
import json
import re
import struct
from pathlib import Path

REFERENCIA_TEXTO = re.compile(rb"\x72\x01(..)(?:\x75\x00\x40\x20|\xb5\x00\x46\x20)", re.DOTALL)
MARCADOR = re.compile(r"</?[a-zA-Z]\w*(?:=[^<>\n]+)?>|\{[^{}\n]+\}|%[0-9]+[diuoxXfFeEgGaAcspn]?|%[a-zA-Z%]|[♪＞＿＜・☆●]")
FIN_PAQUETE = bytes.fromhex("c1832a9e")


def leer_guion(datos):
    if len(datos) < 64 or datos[-4:] != FIN_PAQUETE:
        raise ValueError("Exportación de Unreal truncada o desconocida")
    if datos[32:40] != bytes.fromhex("0102001002000010"):
        raise ValueError("Firma de FsScriptAsset desconocida")
    for posicion in (16, 20, 40):
        if struct.unpack_from("<I", datos, posicion)[0] != len(datos) - 36:
            raise ValueError("Tamaño interno incoherente")

    inicio = 32 + 2 * struct.unpack_from("<I", datos, 48)[0]
    fin = len(datos) - 4
    if not 52 <= inicio <= fin or datos[inicio : inicio + 2] != b"\0\0":
        raise ValueError("Inicio de tabla de texto incorrecto")

    textos = {}
    posicion = inicio + 2
    ultimo_texto = posicion
    while posicion < fin:
        siguiente = datos.index(0, posicion, fin)
        if siguiente != posicion:
            textos[(posicion - inicio) // 2] = datos[posicion:siguiente].decode("utf-8")
            ultimo_texto = (siguiente + 2) & ~1
        elif any(datos[posicion:fin]):
            raise ValueError("Entrada de texto vacía antes del fin de la tabla")
        posicion = (siguiente + 2) & ~1

    referencias = {}
    for coincidencia in REFERENCIA_TEXTO.finditer(datos, 52, inicio):
        if coincidencia.start() % 2:
            continue
        desplazamiento = struct.unpack("<H", coincidencia[1])[0]
        if desplazamiento == 0:
            continue
        if desplazamiento not in textos:
            raise ValueError(f"Referencia fuera de la tabla: {desplazamiento}")
        referencias.setdefault(desplazamiento, []).append(coincidencia.start(1))
    if textos.keys() != referencias.keys():
        raise ValueError("La tabla y las referencias del guion no coinciden")
    return inicio, ultimo_texto, textos, referencias


def aplicar(datos, cambios):
    inicio, ultimo_texto, textos, referencias = leer_guion(datos)
    if not cambios:
        return datos
    if cambios.keys() - textos.keys():
        raise ValueError("El lote incluye identificadores que no existen")

    salida = bytearray(datos[:inicio] + b"\0\0")
    esperado = {}
    for clave, original in textos.items():
        texto = cambios.get(clave, original)
        if not texto.strip() or "\0" in texto:
            raise ValueError(f"Texto vacío o con terminador interno en {clave}")
        if MARCADOR.findall(original) != MARCADOR.findall(texto):
            raise ValueError(f"Marcadores alterados en {clave}")
        desplazamiento = (len(salida) - inicio) // 2
        if desplazamiento > 0xFFFF:
            raise ValueError("La tabla excede el alcance de las referencias de 16 bits")
        esperado[desplazamiento] = texto
        for posicion in referencias[clave]:
            struct.pack_into("<H", salida, posicion, desplazamiento)
        salida.extend(texto.encode("utf-8") + b"\0")
        if len(salida) % 2:
            salida.append(0)

    salida.extend(datos[ultimo_texto:-4])
    if len(salida) % 4:
        salida.extend(b"\0" * (-len(salida) % 4))
    salida.extend(FIN_PAQUETE)
    for posicion in (16, 20, 40):
        struct.pack_into("<I", salida, posicion, len(salida) - 36)
    if leer_guion(bytes(salida))[2] != esperado:
        raise ValueError("El guion reconstruido no reproduce los textos previstos")
    return bytes(salida)


def guardar_json(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def inventariar(origen, destino):
    inventario = {}
    for archivo in sorted(origen.glob("*.uexp")):
        datos = archivo.read_bytes()
        _, _, textos, referencias = leer_guion(datos)
        inventario[archivo.stem] = {
            "sha256": hashlib.sha256(datos).hexdigest(),
            "textos": textos,
            "referencias": referencias,
        }
    if not inventario:
        raise ValueError("No se encontraron guiones")
    guardar_json(destino, inventario)
    print(f"{len(inventario)} guiones y {sum(len(g['textos']) for g in inventario.values())} entradas")


def preparar_exportacion(origen, modelo, lote, destino):
    json_original = json.loads(modelo.read_text(encoding="utf-8-sig"))
    traduccion = json.loads(lote.read_text(encoding="utf-8-sig"))
    datos = origen.read_bytes()
    if hashlib.sha256(datos).hexdigest() != traduccion["sha256"]:
        raise ValueError("La huella del guion no coincide con la del lote")
    exportacion, = json_original["Exports"]
    extras = base64.b64decode(exportacion["Extras"], validate=True)
    if datos[12:-4] != extras:
        raise ValueError("El modelo y la exportación de origen no coinciden")
    salida = aplicar(datos, {int(k): v for k, v in traduccion["textos"].items()})
    exportacion["Extras"] = base64.b64encode(salida[12:-4]).decode("ascii")
    guardar_json(destino, json_original)
    return salida


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    comandos = parser.add_subparsers(dest="operacion", required=True)
    inventario = comandos.add_parser("inventariar")
    inventario.add_argument("origen", type=Path)
    inventario.add_argument("destino", type=Path)
    exportacion = comandos.add_parser("preparar")
    for parametro in ("origen", "modelo", "lote", "destino"):
        exportacion.add_argument(parametro, type=Path)
    argumentos = parser.parse_args()
    if argumentos.operacion == "inventariar":
        inventariar(argumentos.origen, argumentos.destino)
    else:
        preparar_exportacion(argumentos.origen, argumentos.modelo, argumentos.lote, argumentos.destino)


if __name__ == "__main__":
    main()

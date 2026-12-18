"""Agrupa las variantes numéricas de las habilidades y valida su traducción."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from recursos_unreal import MARCADOR, guardar

NUMERO = re.compile(r"(?<![A-Za-z\d])\d+(?:\.\d+)?")
VARIABLE = re.compile(r"\{n([1-9]\d*)\}")
RECURSO = "Common/Database/DbSkill.uasset"


def separar(inventario):
    recurso = inventario[RECURSO]
    descripciones = Counter()
    nombres = Counter()
    for registro in recurso["textos"]:
        texto = registro["texto"]
        campo = registro["campo"]
        if campo == "m_Name":
            nombres[texto] += 1
        elif campo == "m_Comment":
            descripciones[NUMERO.sub("{n}", texto)] += 1
        else:
            raise ValueError(f"Campo de habilidad desconocido: {campo}")
    return recurso, nombres, descripciones


def reconstruir(inventario, borrador, permitir_parcial=False):
    recurso, nombres, descripciones = separar(inventario)
    if recurso["sha256_uexp"] != borrador["sha256_uexp"]:
        raise ValueError("El inventario original de habilidades cambió")
    for campo, previstos in (("nombres", nombres), ("descripciones", descripciones)):
        presentes = borrador[campo].keys()
        if presentes - previstos.keys() or (not permitir_parcial and presentes != previstos.keys()):
            raise ValueError(f"Cobertura incorrecta en las habilidades: {campo}")

    textos = {}
    for registro in recurso["textos"]:
        original = registro["texto"]
        if registro["campo"] == "m_Name":
            destino = borrador["nombres"].get(original)
            if destino is None:
                continue
        else:
            patron = NUMERO.sub("{n}", original)
            plantilla = borrador["descripciones"].get(patron)
            if plantilla is None:
                continue
            numeros = NUMERO.findall(original)
            variables = Counter(int(indice) for indice in VARIABLE.findall(plantilla))
            if variables != Counter(range(1, len(numeros) + 1)):
                raise ValueError(f"Valores omitidos, duplicados o inexistentes en {patron!r}")
            destino = VARIABLE.sub(lambda m: numeros[int(m[1]) - 1].replace(".", ","), plantilla)
        if not destino.strip() or "\0" in destino or MARCADOR.findall(original) != MARCADOR.findall(destino):
            raise ValueError(f"Texto o marcadores no válidos en {original!r}")
        if original in textos and textos[original] != destino:
            raise ValueError(f"El mismo original tiene traducciones incompatibles: {original!r}")
        textos[original] = destino
    return {"sha256_uexp": recurso["sha256_uexp"], "textos": textos}


def leer(ruta):
    return json.loads(ruta.read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventario", type=Path)
    parser.add_argument("--borrador", type=Path)
    parser.add_argument("--salida", type=Path)
    args = parser.parse_args()
    inventario = leer(args.inventario)
    if args.salida and not args.borrador:
        parser.error("--salida requiere --borrador")
    if args.borrador:
        lote = reconstruir(inventario, leer(args.borrador), permitir_parcial=not args.salida)
        if args.salida:
            guardar(args.salida, lote)
        print(f"{len(lote['textos'])} textos de habilidades comprobados")
    else:
        _, nombres, descripciones = separar(inventario)
        for tipo, conteo in (("nombres", nombres), ("descripciones", descripciones)):
            for indice, (texto, apariciones) in enumerate(conteo.most_common()):
                print(json.dumps([tipo, indice, apariciones, texto], ensure_ascii=False))


if __name__ == "__main__":
    main()

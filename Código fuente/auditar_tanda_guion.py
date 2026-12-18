"""Reconstruye y relee los guiones traducidos de una tanda."""

import argparse
import json
from pathlib import Path

from construir_piloto import compilar_guion, leer_json
from fontTools.ttLib import TTFont


def auditar(raiz, herramienta, nombres):
    origen = raiz / "Código fuente/Insumos de reconstrucción/Steam inglés"
    traducciones = raiz / "Código fuente/Traducción"
    temporales = raiz / "Temporales/Siguiente lote"
    temporales.mkdir(parents=True, exist_ok=True)
    inventario = leer_json(raiz / "Código fuente/Insumos de reconstrucción/Guion inglés.json")
    ruta_fuente = origen / "Azurlane/Content/Common/Font/FOT-SkipStd-B.ufont"
    with TTFont(ruta_fuente) as fuente:
        glifos = fuente.getBestCmap()

    reporte = {}
    for nombre in nombres:
        lote = traducciones / f"{nombre}.json"
        textos = leer_json(lote)["textos"]
        originales = inventario[nombre]["textos"]
        if textos.keys() != originales.keys():
            raise ValueError(f"{nombre}: la traducción no cubre todo el guion")
        heredados, largas, saltos = [], [], []
        for clave, texto in textos.items():
            original = originales[clave]
            for signo in sorted(set(texto)):
                if signo.isspace() or ord(signo) in glifos:
                    continue
                if texto.count(signo) > original.count(signo):
                    raise ValueError(f"{nombre}/{clave}: glifo añadido sin cobertura {signo!r}")
                heredados.append({"entrada": clave, "caracter": signo})
            lineas = texto.strip().splitlines()
            largas.extend(
                {"entrada": clave, "longitud": len(linea)}
                for linea in lineas
                if len(linea) > 53
            )
            if len(lineas) > max(3, len(original.strip().splitlines())):
                saltos.append({"entrada": clave, "lineas": len(lineas)})

        ruta, cantidad = compilar_guion(herramienta, origen, lote, temporales / "Contenido", temporales)
        reporte[nombre] = {
            "entradas": cantidad,
            "paquete": ruta.as_posix(),
            "glifos_ausentes_heredados": heredados,
            "lineas_extensas": largas,
            "entradas_con_saltos_adicionales": saltos,
        }
        print(f"{nombre}: {cantidad} entradas verificadas. Glifos heredados {heredados}. "
              f"Líneas extensas {largas}. Saltos adicionales {saltos}.")

    destino = temporales / f"Comprobación {nombres[0]} a {nombres[-1]}.json"
    destino.write_text(json.dumps({"guiones": reporte}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("herramienta", type=Path)
    parser.add_argument("guiones", nargs="+")
    opciones = parser.parse_args()
    auditar(Path(__file__).resolve().parent.parent, opciones.herramienta.resolve(), opciones.guiones)

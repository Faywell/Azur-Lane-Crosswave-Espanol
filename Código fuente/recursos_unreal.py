"""Inventario de textos de interfaz y tablas serializadas de Crosswave."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

MARCADOR = re.compile(r"%[0-9]+[diuoxXfFeEgGaAcspn]?|%[a-zA-Z%]|\{[a-zA-Z0-9_]+\}|</?[a-zA-Z]\w*(?:=[^<>\n]+)?>")


def recorrer(nodo, ruta=()):
    if isinstance(nodo, dict):
        yield ruta, nodo
        for clave, hijo in nodo.items():
            if isinstance(hijo, (list, dict)):
                yield from recorrer(hijo, (*ruta, clave))
    elif isinstance(nodo, list):
        for indice, hijo in enumerate(nodo):
            yield from recorrer(hijo, (*ruta, indice))


def descubrir(modelo, incluir_tablas):
    for ruta, nodo in recorrer(modelo["Exports"], ("Exports",)):
        clase = nodo.get("$type", "").split(",")[0].rsplit(".", 1)[-1]
        campos = ()
        if clase == "TextPropertyData":
            campos = ("CultureInvariantString",)
        elif clase == "FScriptText" and isinstance(nodo.get("SourceString"), str):
            campos = ("SourceString",)
        elif incluir_tablas and clase == "StrPropertyData":
            campos = ("Value",)
        for campo in campos:
            texto = nodo.get(campo)
            if isinstance(texto, str) and texto.strip():
                yield {"ruta": [*ruta, campo], "tipo": clase, "campo": nodo.get("Name"), "texto": texto}


def exportar(herramienta, archivo, destino):
    entorno = os.environ | {
        "TEMP": str(destino.parent),
        "TMP": str(destino.parent),
        "DOTNET_BUNDLE_EXTRACT_BASE_DIR": str(herramienta.parent / "Cache"),
    }
    proceso = subprocess.run(
        [str(herramienta), "tojson", str(archivo), str(destino), "VER_UE4_21"],
        cwd=herramienta.parent,
        env=entorno,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=50,
        check=False,
    )
    if proceso.returncode or not destino.is_file():
        raise ValueError(f"UAssetGUI no generó el modelo (código {proceso.returncode})")
    return json.loads(destino.read_text(encoding="utf-8-sig"))


def analizar(herramienta, raiz, archivo, directorio):
    ruta = archivo.relative_to(raiz).as_posix()
    with tempfile.TemporaryDirectory(prefix="Unreal-", dir=directorio) as temporal:
        try:
            modelo = exportar(herramienta, archivo, Path(temporal) / "modelo.json")
            textos = list(descubrir(modelo, ruta.startswith("Common/Database/")))
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            return ruta, {"error": str(exc)}

    resultado = {"textos": textos}
    if textos:
        resultado["sha256"] = hashlib.sha256(archivo.read_bytes()).hexdigest()
        exportacion = archivo.with_suffix(".uexp")
        if exportacion.exists():
            resultado["sha256_uexp"] = hashlib.sha256(exportacion.read_bytes()).hexdigest()
    return ruta, resultado


def guardar(destino, datos):
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", encoding="utf-8") as salida:
        json.dump(datos, salida, ensure_ascii=False, indent=2)
        salida.write("\n")


def inventariar(args):
    origen = args.origen.resolve()
    directorio = args.temporales.resolve()
    directorio.mkdir(parents=True, exist_ok=True)
    archivos = sorted(
        f
        for patron in args.patrones
        for f in origen.glob(patron)
        if f.is_file() and f.suffix in {".uasset", ".umap"}
    )
    archivos = list(dict.fromkeys(archivos))
    if not archivos:
        raise ValueError("No se encontraron recursos de Unreal para analizar")

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.procesos) as ejecutor:
        resultados = dict(
            ejecutor.map(lambda f: analizar(args.herramienta.resolve(), origen, f, directorio), archivos)
        )
    guardar(args.destino, resultados)
    print(
        f"{len(resultados)} recursos, "
        f"{sum(len(r.get('textos', ())) for r in resultados.values())} textos candidatos, "
        f"{sum('error' in r for r in resultados.values())} errores"
    )


def aplicar(modelo, textos):
    for entrada in textos:
        ruta = entrada["ruta"]
        contenedor = modelo
        for clave in ruta[:-1]:
            contenedor = contenedor[clave]
        campo = ruta[-1]
        original = contenedor[campo]
        if original != entrada["origen"]:
            raise ValueError(f"El texto de origen cambió en {ruta}")
        destino = entrada["es"]
        if not destino.strip() or "\0" in destino:
            raise ValueError(f"Texto vacío o con terminador interno en {ruta}")
        if MARCADOR.findall(original) != MARCADOR.findall(destino):
            raise ValueError(f"Marcadores alterados en {ruta}")
        contenedor[campo] = destino


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("herramienta", type=Path)
    parser.add_argument("origen", type=Path)
    parser.add_argument("temporales", type=Path)
    parser.add_argument("destino", type=Path)
    parser.add_argument("patrones", nargs="+")
    parser.add_argument("--procesos", type=int, choices=range(1, 5), default=3)
    inventariar(parser.parse_args())


if __name__ == "__main__":
    main()

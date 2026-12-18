"""Comprueba los recursos de la edición final sin ejecutar el instalador."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


PROYECTO = Path(__file__).resolve().parents[2]
TEMPORALES = PROYECTO / "Temporales"
ACUMULADO = TEMPORALES / "Paquete acumulado"
CODIGO = PROYECTO / "Código fuente"
INSUMOS = CODIGO / "Insumos de reconstrucción"
GUIONES = Path("Azurlane/Content/Event/Script")

sys.path.insert(0, str(CODIGO))
from guion import aplicar, leer_guion
from recursos_pe import recursos_del_exe


def leer_json(ruta):
    return json.loads(ruta.read_text(encoding="utf-8-sig"))


def huella_archivo(ruta):
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").hexdigest()



def main():
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("instalador", type=Path)
    opciones.add_argument("repak", type=Path)
    opciones.add_argument("--ffmpeg", type=Path)
    args = opciones.parse_args()

    exe = args.instalador.resolve(strict=True)
    paquete = ACUMULADO / "AzurLaneCrosswave-ES-Acumulado_P.pak"
    manifest = leer_json(ACUMULADO / "Verificación estática.json")
    rotulos = TEMPORALES / "Metadatos de voces y videos/Rótulos compilados"
    videos = leer_json(CODIGO / "Traducción/Rótulos de videos.json")
    archivos = {101: paquete, 102: args.ffmpeg.resolve(strict=True) if args.ffmpeg else Path(shutil.which("ffmpeg.exe"))}
    archivos.update({n: rotulos / f"{t}.ass" for n, t in enumerate(videos, 201)})
    recursos = recursos_del_exe(exe, archivos)
    icono = recursos_del_exe(exe, [1], tipo=14)
    for numero, archivo in archivos.items():
        assert recursos[numero]["sha256"] == huella_archivo(archivo), (numero, archivo)
    assert recursos[101]["sha256"] == manifest["sha256"]
    lista = subprocess.check_output([args.repak.resolve(strict=True), "hash-list", paquete], text=True)
    huellas = {ruta: huella for huella, ruta in (linea.split(" ", 1) for linea in lista.splitlines())}
    assert huellas == manifest["archivos"]
    inventario = leer_json(INSUMOS / "Inventario de interfaz y tablas.json")
    tablas = {Path(ruta).stem: datos["textos"] for ruta, datos in inventario.items()
              if ruta.startswith("Common/Database/Db")}
    assert {nombre for nombre, textos in tablas.items() if textos} == manifest["tablas"].keys()
    guiones = {p.stem: p for p in (CODIGO / "Traducción").glob("ev*.json")}
    assert guiones.keys() == manifest["guiones"].keys()
    for escena, archivo in guiones.items():
        ruta = GUIONES / f"{escena}.uexp"
        original = (INSUMOS / "Steam inglés" / ruta).read_bytes()
        traduccion = leer_json(archivo)
        textos = {int(clave): texto for clave, texto in traduccion["textos"].items()}
        assert traduccion["sha256"] == hashlib.sha256(original).hexdigest(), escena
        assert textos.keys() == leer_guion(original)[2].keys(), escena
        assert hashlib.sha256(aplicar(original, textos)).hexdigest() == huellas[ruta.as_posix()], escena
    referencia = leer_json(INSUMOS / "Manifiesto de la entrega.json")
    recibo = {"sha256 del instalador": huella_archivo(exe), "recursos": recursos, "grupo de iconos": icono[1],
              "PAK comprobado": manifest["sha256"], "archivos del PAK": len(huellas),
              "PAK idéntico a la entrega": manifest["sha256"] == referencia["sha256"],
              "entradas distintas de la entrega": sorted(
                  ruta for ruta in huellas.keys() | referencia["archivos"].keys()
                  if huellas.get(ruta) != referencia["archivos"].get(ruta)),
              "escenas": len(manifest["guiones"]), "textos de guion": manifest["textos_de_guion"],
              "tablas": manifest["tablas"], "subtítulos de combate": manifest["subtitulos_de_combate"],
              "tablas sin textos traducibles": sorted(nombre for nombre, textos in tablas.items() if not textos),
              "recursos de interfaz": manifest["interfaz"],
              "texturas de interfaz y aviso de arranque":
                  sum(Path(ruta).suffix == ".uasset" for ruta in manifest["texturas_de_interfaz"])}
    (TEMPORALES / "Verificación independiente del EXE.json").write_text(
        json.dumps(recibo, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(recibo["sha256 del instalador"], recibo["PAK comprobado"], len(huellas))


if __name__ == "__main__":
    main()

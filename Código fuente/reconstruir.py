"""Reconstruye el instalador completo a partir de las fuentes conservadas."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


FUENTE = Path(__file__).resolve().parent
PROYECTO = FUENTE.parent
TEMPORALES = PROYECTO / "Temporales"
HUELLA_PRIMERA_ENTREGA = "c7e77b5fb90a2f700c8794e6b008c060da8aa027a9ad045536838becdd815b62"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uassetgui", type=Path, required=True)
    parser.add_argument("--repak", type=Path, required=True)
    parser.add_argument("--ffmpeg", type=Path, required=True)
    parser.add_argument("--python-arte", type=Path, required=True)
    parser.add_argument("--pillow", type=Path, help="Carpeta que contiene el paquete PIL, si es externa")
    parser.add_argument("--trabajadores", type=int, default=4, help="Cantidad de guiones en paralelo")
    opciones = parser.parse_args()
    if opciones.trabajadores < 1:
        parser.error("--trabajadores debe ser positivo")
    uassetgui = opciones.uassetgui.resolve(strict=True)
    repak = opciones.repak.resolve(strict=True)
    ffmpeg = opciones.ffmpeg.resolve(strict=True)
    python_arte = opciones.python_arte.resolve(strict=True)
    TEMPORALES.mkdir(exist_ok=True)
    entorno = os.environ | {"TEMP": str(TEMPORALES), "TMP": str(TEMPORALES),
                           "PYTHONIOENCODING": "utf-8"}
    entorno_arte = entorno.copy()
    if opciones.pillow:
        entorno_arte["PYTHONPATH"] = str(opciones.pillow.resolve(strict=True))
    subprocess.run(
        [python_arte, "-B", "-c", "from PIL import Image, ImageFont"],
        cwd=PROYECTO, env=entorno_arte, check=True,
    )
    pasos = [
        (python_arte, entorno_arte, "localizar_titulo.py", uassetgui),
        (python_arte, entorno_arte, "localizar_rotulos.py", uassetgui),
        (python_arte, entorno_arte, "localizar_aviso.py", uassetgui),
        (sys.executable, entorno, "preparar_kismet.py", uassetgui),
        (python_arte, entorno_arte, "preparar_rotulos_de_video.py",
         TEMPORALES / "Metadatos de voces y videos/Rótulos compilados"),
        (sys.executable, entorno, "construir_piloto.py", uassetgui, repak, "--acumulado",
         "--trabajadores", str(opciones.trabajadores)),
        (sys.executable, entorno, "compilar_instalador_integrado.py",
         "--convertidor", ffmpeg, "--actualiza-desde", HUELLA_PRIMERA_ENTREGA),
    ]
    for python, variables, script, *argumentos in pasos:
        print(f"Ejecutando {script}", flush=True)
        subprocess.run([python, "-B", FUENTE / script, *argumentos],
                       cwd=PROYECTO, env=variables, check=True)


if __name__ == "__main__":
    main()

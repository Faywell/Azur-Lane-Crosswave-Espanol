"""Vuelve a enlazar el instalador con los recursos de la entrega verificada."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from reconstruir import FUENTE, HUELLA_PRIMERA_ENTREGA, PROYECTO, TEMPORALES
from recursos_pe import recursos_del_exe


def main():
    inicio = perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrega", type=Path, help="Ruta al instalador verificado")
    opciones = parser.parse_args()
    entrega = opciones.entrega or PROYECTO / "Producto terminado/AzurLaneCrosswave-ES.exe"
    entrega = entrega.resolve(strict=True)
    referencia = FUENTE / "Insumos de reconstrucción/Manifiesto de la entrega.json"
    manifiesto = json.loads(referencia.read_text(encoding="utf-8-sig"))
    config = json.loads((FUENTE / "Traducción/Rótulos de videos.json").read_text(encoding="utf-8-sig"))

    acumulado = TEMPORALES / "Paquete acumulado"
    rotulos = TEMPORALES / "Metadatos de voces y videos/Rótulos compilados"
    convertidor = TEMPORALES / "FFmpeg de la entrega/ffmpeg.exe"
    salidas = {101: acumulado / "AzurLaneCrosswave-ES-Acumulado_P.pak", 102: convertidor}
    salidas.update({numero: rotulos / f"{nombre}.ass" for numero, nombre in enumerate(config, 201)})
    for ruta in salidas.values():
        ruta.parent.mkdir(parents=True, exist_ok=True)
    recursos = recursos_del_exe(entrega, salidas, salidas=salidas)
    if recursos[101]["sha256"] != manifiesto["sha256"]:
        raise ValueError("El paquete de la entrega no coincide con el manifiesto conservado")
    shutil.copyfile(referencia, acumulado / "Verificación estática.json")

    entorno = os.environ | {"TEMP": str(TEMPORALES), "TMP": str(TEMPORALES),
                           "PYTHONIOENCODING": "utf-8"}
    subprocess.run(
        [sys.executable, "-B", FUENTE / "compilar_instalador_integrado.py", "--convertidor",
         convertidor, "--actualiza-desde", HUELLA_PRIMERA_ENTREGA],
        cwd=PROYECTO, env=entorno, check=True,
    )
    candidato = TEMPORALES / "Instalador integrado/AzurLaneCrosswave-ES.exe"
    if recursos_del_exe(candidato, salidas) != recursos:
        raise ValueError("Los recursos del instalador recompilado difieren de la entrega")
    recibo = {"recursos": recursos, "segundos": round(perf_counter() - inicio, 2)}
    (TEMPORALES / "Verificación de recompilación rápida.json").write_text(
        json.dumps(recibo, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("Cinco recursos incrustados verificados contra la entrega.")


if __name__ == "__main__":
    main()

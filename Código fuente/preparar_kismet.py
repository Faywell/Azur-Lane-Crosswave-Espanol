"""Compila el localizador de literales con los ensamblados de UAssetGUI 1.1.0."""

import argparse
import io
import os
import struct
import subprocess
import zlib
from pathlib import Path

FIRMA = bytes.fromhex("8b1202b96a612038727b930214d7a03213f5b9e6efae3318ee3b2dce24b36aae")
ENSAMBLADOS = {"Newtonsoft.Json.dll", "UAssetAPI.dll"}


def cadena(buffer):
    tamano = 0
    for desplazamiento in range(0, 35, 7):
        dato, = buffer.read(1)
        tamano |= (dato & 127) << desplazamiento
        if dato < 128:
            return buffer.read(tamano).decode("utf-8")
    raise ValueError("El paquete .NET contiene una cadena con tamaño inválido")


def extraer(ejecutable, salida):
    datos = ejecutable.read_bytes()
    marca = datos.find(FIRMA)
    if marca < 8:
        raise ValueError("UAssetGUI no contiene la firma del paquete .NET")
    inicio, = struct.unpack_from("<Q", datos, marca - 8)
    buffer = io.BytesIO(datos)
    buffer.seek(inicio)
    version, _, entradas = struct.unpack("<III", buffer.read(12))
    if version != 6 or entradas > 1024:
        raise ValueError("Esta preparación requiere el paquete .NET v6 de UAssetGUI 1.1.0")
    cadena(buffer)
    buffer.seek(40, io.SEEK_CUR)
    encontrados = set()
    for _ in range(entradas):
        offset, tamano, comprimido, _ = struct.unpack("<QQQB", buffer.read(25))
        nombre = cadena(buffer)
        if nombre not in ENSAMBLADOS:
            continue
        carga = datos[offset:offset + (comprimido or tamano)]
        if comprimido:
            carga = zlib.decompress(carga, -15)
        if len(carga) != tamano or nombre in encontrados:
            raise ValueError(f"Datos incompletos o repetidos de {nombre}")
        encontrados.add(nombre)
        destino = salida / nombre
        if not destino.exists() or destino.read_bytes() != carga:
            destino.write_bytes(carga)
    if encontrados != ENSAMBLADOS:
        raise ValueError("Faltan ensamblados en el paquete de UAssetGUI")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uassetgui", type=Path)
    args = parser.parse_args()
    fuente = Path(__file__).resolve().parent
    trabajo = fuente.parent / "Temporales/Conversión de interfaz/Ensamblados de UAssetGUI"
    trabajo.mkdir(parents=True, exist_ok=True)
    extraer(args.uassetgui.resolve(strict=True), trabajo)
    entorno = os.environ | {
        "TMP": str(trabajo), "TEMP": str(trabajo), "DOTNET_CLI_HOME": str(trabajo),
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1",
        "NUGET_PACKAGES": str(trabajo / "Paquetes"),
    }
    subprocess.run(["dotnet", "build", fuente / "Kismet/LocalizarKismet.csproj",
                    "-o", trabajo / "Remapeador", f"-p:BaseIntermediateOutputPath={trabajo / 'Objetos'}/",
                    f"-p:DirectorioUAssetApi={trabajo}", "-p:NuGetAudit=false"],
                   cwd=trabajo, env=entorno, check=True)

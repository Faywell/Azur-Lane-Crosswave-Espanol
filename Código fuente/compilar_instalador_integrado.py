"""Compila el instalador autónomo con el PAK y los rótulos de video verificados."""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

from construir_piloto import leer_json


def huella(ruta):
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").hexdigest()


def entrada_recurso(identificador, ruta):
    return f'{identificador} RCDATA "{ruta.as_posix()}"'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--convertidor", type=Path, help="Ejecutable local de FFmpeg con libass y libx264")
    parser.add_argument("--salida", type=Path, help="Otra carpeta candidata dentro de Temporales")
    parser.add_argument("--actualiza-desde", default="", help="SHA-256 de la edición anterior del parche público")
    args = parser.parse_args()
    if args.actualiza_desde and not re.fullmatch(r"[a-fA-F0-9]{64}", args.actualiza_desde):
        parser.error("La huella de la edición anterior debe contener 64 caracteres hexadecimales.")
    fuente = Path(__file__).resolve().parent
    proyecto = fuente.parent
    temporales = proyecto / "Temporales"
    acumulado = temporales / "Paquete acumulado"
    paquete = acumulado / "AzurLaneCrosswave-ES-Acumulado_P.pak"
    comprobacion = leer_json(acumulado / "Verificación estática.json")
    firma_pak = huella(paquete)
    if firma_pak != comprobacion["sha256"] or comprobacion["tablas"].get("DbSecretary") != 2351:
        raise ValueError("Se requiere el PAK acumulado comprobado con todas las secretarias")

    convertidor = args.convertidor or shutil.which("ffmpeg.exe")
    if not convertidor:
        raise ValueError("No se encontró FFmpeg")
    convertidor = Path(convertidor).resolve(strict=True)
    formatos = subprocess.check_output([convertidor, "-hide_banner", "-filters"], text=True)
    codificadores = subprocess.check_output([convertidor, "-hide_banner", "-encoders"], text=True)
    if not any(fila.split()[1:2] == ["ass"] for fila in formatos.splitlines()) or "libx264" not in codificadores:
        raise ValueError("FFmpeg debe disponer del filtro ASS y del codificador libx264")

    salida = args.salida.resolve() if args.salida else temporales / "Instalador integrado"
    if not salida.is_relative_to(temporales.resolve()):
        parser.error("La salida debe quedar en Temporales.")
    salida.mkdir(parents=True, exist_ok=True)
    destino = salida / "AzurLaneCrosswave-ES.exe"
    carpeta_rotulos = temporales / "Metadatos de voces y videos/Rótulos compilados"
    datos_videos = leer_json(fuente / "Traducción/Rótulos de videos.json")
    filas = []
    icono = (fuente / "crosswave.ico").resolve(strict=True)
    recursos = ["#pragma code_page(65001)", f'1 ICON "{icono.as_posix()}"',
                entrada_recurso(101, paquete), entrada_recurso(102, convertidor)]
    for numero, (nombre, configuracion) in enumerate(datos_videos.items(), 201):
        rotulos = carpeta_rotulos / f"{nombre}.ass"
        if not nombre.startswith("AZLN_CW_") or not rotulos.is_file():
            raise ValueError(f"Falta preparar el video {nombre}")
        filas.append(f'    {{L"{nombre}.mp4", "{configuracion["sha256"]}", {numero}, "{huella(rotulos)}"}},')
        recursos.append(entrada_recurso(numero, rotulos))
    if len(filas) != 3:
        raise ValueError("La edición de Steam requiere tres videos localizados")

    (salida / "huellas.hpp").write_text(
        "#pragma once\n"
        'constexpr auto sha_original = "0a5427bb1d99622d5d8f6fc25ee93d572683b490031610a77ad6f4112ee16ad1";\n'
        f'constexpr auto sha_parche = "{firma_pak}";\n'
        f'constexpr auto sha_parche_anterior = "{args.actualiza_desde.lower()}";\n', encoding="ascii")
    cabecera = ("#pragma once\n"
                "struct DatosVideo { const wchar_t* nombre; const char* sha_original; "
                "int recurso; const char* sha_rotulos; };\n"
                f'constexpr auto sha_convertidor = "{huella(convertidor)}";\n'
                "constexpr DatosVideo videos[] = {\n" + "\n".join(filas) + "\n};\n")
    (salida / "huellas_videos.hpp").write_text(cabecera, encoding="ascii")
    (salida / "recursos.rc").write_text("\n".join(recursos) + "\n", encoding="utf-8")

    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    visual_studio = subprocess.check_output(
        [vswhere, "-latest", "-products", "*", "-requires",
         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
        text=True,
    ).strip()
    if not visual_studio:
        raise ValueError("No se encontró Visual Studio con el compilador C++ para Windows")
    entorno = os.environ | {
        "AZURLANE_VS": str(Path(visual_studio) / "VC/Auxiliary/Build/vcvars64.bat"),
        "AZURLANE_FUENTE": str(fuente / "instalador.cpp"),
        "TEMP": str(salida),
        "TMP": str(salida),
    }
    comando = salida / "compilar.cmd"
    comando.write_text(
        '@echo off\ncall "%AZURLANE_VS%" >nul\n'
        'if errorlevel 1 exit /b 1\n'
        'rc.exe /nologo /fo recursos.res recursos.rc\n'
        'if errorlevel 1 exit /b 1\n'
        'cl.exe /nologo /DLOCALIZACION_FINAL /std:c++20 /W4 /WX /EHsc /utf-8 /O2 /MT /I . '
        '"%AZURLANE_FUENTE%" recursos.res /Fe:AzurLaneCrosswave-ES.nuevo.exe '
        '/link /SUBSYSTEM:WINDOWS bcrypt.lib user32.lib ole32.lib shell32.lib uuid.lib gdi32.lib comctl32.lib\n'
        'if errorlevel 1 exit /b 1\n'
        'dumpbin.exe /dependents AzurLaneCrosswave-ES.nuevo.exe > dependencias.txt\n',
        encoding="ascii",
    )
    subprocess.run(["cmd.exe", "/d", "/c", comando.name], cwd=salida, env=entorno, check=True)
    destino.with_suffix(".nuevo.exe").replace(destino)
    print(f"{destino}\nSHA-256: {huella(destino)}")


if __name__ == "__main__":
    main()

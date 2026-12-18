"""Construye y vuelve a leer el paquete piloto de escenas y mensajes."""

import argparse
import hashlib
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from guion import aplicar as reconstruir_guion
from guion import leer_guion, preparar_exportacion
from preparar_habilidades import reconstruir as reconstruir_habilidades
from recursos_unreal import MARCADOR, aplicar, descubrir, exportar, guardar, recorrer


def leer_json(ruta):
    return json.loads(ruta.read_text(encoding="utf-8-sig"))


def importar(herramienta, json_path, destino, temporales):
    variables = os.environ | {
        "TEMP": str(temporales),
        "TMP": str(temporales),
        "DOTNET_BUNDLE_EXTRACT_BASE_DIR": str(herramienta.parent / "Cache"),
    }
    destino.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(herramienta), "fromjson", str(json_path), str(destino)],
        cwd=herramienta.parent,
        env=variables,
        timeout=50,
        creationflags=subprocess.CREATE_NO_WINDOW,
        check=True,
    )
    if not destino.is_file() or not destino.with_suffix(".uexp").is_file():
        raise ValueError(f"No se generaron ambos archivos en {destino.name}")


def mensajes(modelo):
    tabla, = modelo["Exports"][0]["Data"]
    if tabla["Name"] != "m_InfoList":
        raise ValueError("Se desconoce la estructura de la tabla de mensajes")
    for indice, fila in enumerate(tabla["Value"]):
        identificador, nombre = fila["Value"]
        if identificador["Name"] != "m_No" or nombre["Name"] != "m_Name":
            raise ValueError("Se desconoce la estructura de una fila de mensajes")
        yield identificador["Value"], indice, nombre["Value"]


def compilar_guion(guia, fuente, lote, almacen, temporal, huellas):
    nombre = lote.stem
    ruta = Path(f"Azurlane/Content/Event/Script/{nombre}.uasset")
    base = fuente / ruta
    traduccion = leer_json(lote)
    binario_original = base.with_suffix(".uexp").read_bytes()
    if hashlib.sha256(binario_original).hexdigest() != traduccion["sha256"]:
        raise ValueError(f"Cambió el guion original: {nombre}")
    cambios = {int(k): v for k, v in traduccion["textos"].items()}
    if cambios.keys() != leer_guion(binario_original)[2].keys():
        raise ValueError(f"El lote debe cubrir todas las entradas de {nombre}")

    preparado = almacen / ruta
    archivos = (preparado, preparado.with_suffix(".uexp"))
    if all(f.is_file()
           and hashlib.sha256(f.read_bytes()).hexdigest() == huellas.get(f.relative_to(almacen).as_posix())
           for f in archivos):
        esperado = reconstruir_guion(binario_original, cambios)
        if archivos[1].read_bytes() == esperado:
            return ruta, len(cambios)

    modelo_origen = temporal / f"{nombre} inglés.json"
    modelo_destino = temporal / f"{nombre} español.json"
    exportar(guia, base, modelo_origen)
    esperado = preparar_exportacion(base.with_suffix(".uexp"), modelo_origen, lote, modelo_destino)
    importar(guia, modelo_destino, almacen / ruta, temporal)
    if esperado != (almacen / ruta).with_suffix(".uexp").read_bytes():
        raise ValueError(f"La exportación de {nombre} no coincide con la edición comprobada")
    return ruta, len(cambios)


def compilar_tabla(guia, fuente, lote, almacen, temporal):
    nombre = lote.stem
    ruta = Path(f"Azurlane/Content/Common/Database/{nombre}.uasset")
    base = fuente / ruta
    traduccion = leer_json(lote)
    huella = hashlib.sha256(base.with_suffix(".uexp").read_bytes()).hexdigest()
    if huella != traduccion["sha256_uexp"]:
        raise ValueError(f"La huella de la tabla {nombre} no coincide con la del lote")
    modelo = exportar(guia, base, temporal / f"{nombre} inglés.json")
    entradas = list(descubrir(modelo, incluir_tablas=True))
    textos = traduccion["textos"]
    candidatos = {entrada["texto"] for entrada in entradas if entrada["texto"] != "0"}
    if candidatos != textos.keys():
        raise ValueError(f"Glosario de {nombre} incompleto. Faltan {candidatos-textos.keys()}; sobran {textos.keys()-candidatos}")
    cambios = [
        {"ruta": e["ruta"], "origen": e["texto"], "es": textos[e["texto"]]}
        for e in entradas if e["texto"] in textos
    ]
    aplicar(modelo, cambios)
    archivo = temporal / f"{nombre} español.json"
    guardar(archivo, modelo)
    importar(guia, archivo, almacen / ruta, temporal)
    releido = exportar(guia, almacen / ruta, temporal / f"{nombre} comprobado.json")
    if list(descubrir(modelo, incluir_tablas=True)) != list(descubrir(releido, incluir_tablas=True)):
        raise ValueError(f"La tabla reconstruida {nombre} no coincide con el modelo editado")
    return ruta, len(cambios)


def compilar_subtitulos(guia, fuente, lote, almacen, temporal):
    ruta = Path("Azurlane/Content/Battle/VoiceTemp/voicelist.uasset")
    base = fuente / ruta
    traduccion = leer_json(lote)
    for extension in (".uasset", ".uexp"):
        huella = hashlib.sha256(base.with_suffix(extension).read_bytes()).hexdigest()
        if huella != traduccion[f"sha256_{extension[1:]}"]:
            raise ValueError(f"Cambió el archivo original de subtítulos {extension}")

    modelo = exportar(guia, base, temporal / "voicelist inglés.json")
    tabla = modelo["Exports"][0]["Table"]["Data"]
    textos = traduccion["textos"]
    filas = {}
    for indice, fila in enumerate(tabla):
        identidad, subtitulo = fila["Value"]
        if (fila["StructType"] != "VoiceTemp"
                or str(identidad["Value"]) != fila["Name"]
                or not identidad["Name"].startswith("ID_")
                or not subtitulo["Name"].startswith("Text_")
                or fila["Name"] in filas):
            raise ValueError("La tabla de subtítulos tiene una fila o un ID inesperado")
        filas[fila["Name"]] = indice
    if len(filas) != 841 or textos.keys() != filas.keys():
        raise ValueError("El lote de subtítulos debe cubrir los 841 identificadores originales")

    cambios = [
        {"ruta": ["Exports", 0, "Table", "Data", filas[clave], "Value", 1, "Value"],
         "origen": par[0], "es": par[1]}
        for clave, par in textos.items()
    ]
    aplicar(modelo, cambios)
    archivo = temporal / "voicelist español.json"
    guardar(archivo, modelo)
    importar(guia, archivo, almacen / ruta, temporal)
    releido = exportar(guia, almacen / ruta, temporal / "voicelist comprobado.json")
    if releido["Exports"][0]["Table"] != modelo["Exports"][0]["Table"]:
        raise ValueError("Los textos o metadatos de combate difieren tras la relectura")
    return ruta, len(cambios), len(tabla)


def compilar_interfaz(guia, fuente, lote, almacen, temporal):
    resultados = {}
    for recurso, datos in leer_json(lote).items():
        relativo = Path(recurso)
        if (relativo.is_absolute() or relativo.drive or ".." in relativo.parts
                or relativo.suffix not in {".uasset", ".umap"}):
            raise ValueError(f"Ruta de interfaz no admisible: {recurso}")
        ruta = Path("Azurlane/Content") / relativo
        base = fuente / ruta
        for archivo, campo in ((base, "sha256"), (base.with_suffix(".uexp"), "sha256_uexp")):
            if hashlib.sha256(archivo.read_bytes()).hexdigest() != datos[campo]:
                raise ValueError(f"Cambió el archivo original de interfaz: {archivo.name}")

        modelos = temporal / "Interfaz" / relativo.parent
        modelos.mkdir(parents=True, exist_ok=True)
        modelo = exportar(guia, base, modelos / f"{relativo.stem} inglés.json")
        entradas = list(descubrir(modelo, incluir_tablas=False))
        textos = datos["textos"]
        cambios = [
            {"ruta": e["ruta"], "origen": e["texto"], "es": textos[e["texto"]]}
            for e in entradas if e["texto"] in textos
        ]
        if {c["origen"] for c in cambios} != textos.keys():
            raise ValueError(f"No se encontraron todos los textos previstos en {recurso}")
        aplicar(modelo, cambios)
        destino = modelos / f"{relativo.stem} español.json"
        guardar(destino, modelo)
        importar(guia, destino, almacen / ruta, modelos)
        adicionales = datos.get("kismet", {})
        cadenas = datos.get("cadenas_kismet", {})
        if adicionales or cadenas:
            remapeador = (Path(__file__).resolve().parent.parent / "Temporales/Conversión de interfaz"
                          / "Ensamblados de UAssetGUI/Remapeador/LocalizarKismet.dll")
            cambios_kismet = modelos / f"{relativo.stem} rótulos de Kismet.json"
            cambios_cadenas = modelos / f"{relativo.stem} cadenas de Kismet.json"
            guardar(cambios_kismet, adicionales)
            for origen, traduccion in cadenas.items():
                if MARCADOR.findall(origen) != MARCADOR.findall(traduccion):
                    raise ValueError(f"Marcadores alterados en una cadena de {recurso}")
            guardar(cambios_cadenas, cadenas)
            entorno = os.environ | {"DOTNET_CLI_HOME": str(remapeador.parent), "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
                                    "TEMP": str(modelos), "TMP": str(modelos)}
            subprocess.run(["dotnet", str(remapeador), str(almacen / ruta),
                            str(cambios_kismet), str(cambios_cadenas)],
                           cwd=modelos, env=entorno, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        releido = exportar(guia, almacen / ruta, modelos / f"{relativo.stem} comprobado.json")
        if list(descubrir(releido, incluir_tablas=False)) != list(descubrir(modelo, incluir_tablas=False)):
            raise ValueError(f"La interfaz reconstruida difiere del modelo editado: {recurso}")
        resultados[ruta] = len(cambios) + sum(
            1 for _, nodo in recorrer(releido["Exports"])
            if isinstance(nodo.get("LocalizedSource"), dict)
            and nodo["LocalizedSource"].get("Value") in adicionales.values()
        ) + sum(
            1 for _, nodo in recorrer(releido["Exports"])
            if nodo.get("Value") in cadenas.values()
            and nodo.get("$type", "").split(",")[0].endswith(("EX_StringConst", "EX_UnicodeStringConst"))
        )
    return resultados


def cambios_secretarias(modelo, textos):
    listado, = modelo["Exports"][0]["Data"]
    if listado["Name"] != "m_InfoList":
        raise ValueError("No se reconoce el listado de secretarias")
    voces = {}
    for grupo_indice, grupo in enumerate(listado["Value"]):
        personaje, voz, parejas = grupo["Value"]
        if [prop["Name"] for prop in (personaje, voz, parejas)] != [
                "m_CharaNo", "m_VoiceInfos", "m_PairCharaNos"]:
            raise ValueError("No se reconoce el grupo de voces de la secretaria")
        for voz_indice, linea in enumerate(voz["Value"]):
            identidad, rostro, mensaje = linea["Value"]
            if [prop["Name"] for prop in (identidad, rostro, mensaje)] != [
                    "m_VoicId", "m_FaceNo", "m_Message"]:
                raise ValueError("No se reconoce una línea de voz de secretaria")
            original = mensaje["Value"]
            if isinstance(original, str) and original.strip():
                clave = f"{personaje['Value']}:{identidad['Value']}"
                if clave in voces:
                    raise ValueError(f"Identificador repetido de secretaria: {clave}")
                ruta = ["Exports", 0, "Data", 0, "Value", grupo_indice, "Value", 1,
                        "Value", voz_indice, "Value", 2, "Value"]
                voces[clave] = (ruta, original)
    if len(voces) != 2351 or textos.keys() - voces.keys():
        raise ValueError("El inventario de voces de secretarias difiere del original")
    cambios = []
    for clave, (original, destino) in textos.items():
        ruta, esperado = voces[clave]
        if original != esperado:
            raise ValueError(f"Cambió la línea original de secretaria {clave}")
        cambios.append({"ruta": ruta, "origen": original, "es": destino})
    return cambios


def compilar_secretarias(guia, fuente, lote, almacen, temporal):
    ruta = Path("Azurlane/Content/Common/Database/DbSecretary.uasset")
    base = fuente / ruta
    traduccion = leer_json(lote)
    for archivo, campo in ((base, "sha256"), (base.with_suffix(".uexp"), "sha256_uexp")):
        if hashlib.sha256(archivo.read_bytes()).hexdigest() != traduccion[campo]:
            raise ValueError(f"Cambió el archivo original de secretarias: {archivo.name}")
    modelo = exportar(guia, base, temporal / "DbSecretary inglés.json")
    cambios = cambios_secretarias(modelo, traduccion["textos"])
    if len(cambios) != 2351:
        raise ValueError("El lote debe cubrir las 2351 apariciones de texto de secretarias")
    aplicar(modelo, cambios)
    destino = temporal / "DbSecretary español.json"
    guardar(destino, modelo)
    importar(guia, destino, almacen / ruta, temporal)
    releido = exportar(guia, almacen / ruta, temporal / "DbSecretary comprobado.json")
    if releido["Exports"][0]["Data"] != modelo["Exports"][0]["Data"]:
        raise ValueError("Las voces o metadatos de secretarias cambiaron tras la relectura")
    return ruta, len(cambios)


def construir(guia, repak, *, acumulado=False, trabajadores=1):
    raiz = Path(__file__).resolve().parent.parent
    fuente = raiz / "Código fuente/Insumos de reconstrucción/Steam inglés"
    traduccion = raiz / "Código fuente/Traducción"
    nombre = "Acumulado" if acumulado else "Piloto"
    temporal = raiz / "Temporales" / ("Paquete acumulado" if acumulado else "Piloto estático")
    almacen = temporal / "Contenido"
    temporal.mkdir(parents=True, exist_ok=True)
    recibo = temporal / "Verificación estática.json"
    huellas = leer_json(recibo)["archivos"] if recibo.is_file() else {}

    ruta_tabla = Path("Azurlane/Content/Common/Database/DbSystemMessage.uasset")
    lotes = sorted(traduccion.glob("ev*.json"))

    def compilar_lote(lote):
        return compilar_guion(guia, fuente, lote, almacen, temporal, huellas)

    with ThreadPoolExecutor(max_workers=trabajadores) as ejecutor:
        guiones = dict(ejecutor.map(compilar_lote, lotes))

    modelo = exportar(guia, fuente / ruta_tabla, temporal / "DbSystemMessage inglés.json")
    lote = {int(k): v for k, v in leer_json(traduccion / "DbSystemMessage.json").items()}
    cambios = []
    sin_texto = set()
    for clave, indice, valor in mensajes(modelo):
        if valor is None:
            sin_texto.add(clave)
            continue
        origen, destino = lote[clave]
        cambios.append({
            "ruta": ["Exports", 0, "Data", 0, "Value", indice, "Value", 1, "Value"],
            "origen": origen,
            "es": destino,
        })
    if len(cambios) != len(lote):
        raise ValueError("El lote no coincide con todas las filas traducibles")
    aplicar(modelo, cambios)
    guardar(temporal / "DbSystemMessage español.json", modelo)
    importar(guia, temporal / "DbSystemMessage español.json", almacen / ruta_tabla, temporal)
    releido = exportar(guia, almacen / ruta_tabla, temporal / "DbSystemMessage comprobado.json")
    valores = {clave: valor for clave, _, valor in mensajes(releido) if valor is not None}
    if valores != {clave: par[1] for clave, par in lote.items()}:
        raise ValueError("La tabla reimportada difiere de las traducciones previstas")
    if {clave for clave, _, valor in mensajes(releido) if valor is None} != sin_texto:
        raise ValueError("Cambió una fila sin texto del original")

    tablas = {ruta_tabla: len(cambios)}
    for lote in sorted(traduccion.glob("Db*.json")):
        if lote.stem != ruta_tabla.stem:
            ruta, total = compilar_tabla(guia, fuente, lote, almacen, temporal)
            tablas[ruta] = total

    plantillas_habilidades = traduccion / "Plantillas de habilidades.json"
    if acumulado and plantillas_habilidades.is_file():
        inventario = leer_json(fuente.parent / "Inventario de interfaz y tablas.json")
        lote_habilidades = temporal / "DbSkill.json"
        guardar(lote_habilidades, reconstruir_habilidades(inventario, leer_json(plantillas_habilidades)))
        ruta, total = compilar_tabla(guia, fuente, lote_habilidades, almacen, temporal)
        tablas[ruta] = total

    lote_secretarias = traduccion / "Voces de secretarias.json"
    if acumulado and lote_secretarias.is_file():
        ruta, total = compilar_secretarias(guia, fuente, lote_secretarias, almacen, temporal)
        tablas[ruta] = total

    subtitulos = {}
    lote_voz = traduccion / "Subtítulos de combate.json"
    if acumulado and lote_voz.is_file():
        ruta, total, inventariados = compilar_subtitulos(
            guia, fuente, lote_voz, almacen, temporal
        )
        subtitulos[ruta] = {"traducidos": total, "inventariados": inventariados}

    lote_interfaz = traduccion / "Textos de interfaz.json"
    interfaz = (
        compilar_interfaz(guia, fuente, lote_interfaz, almacen, temporal)
        if acumulado and lote_interfaz.is_file() else {}
    )

    texturas = {}
    otros_rotulos = {}
    arte = raiz / "Temporales/Interfaz localizada"
    comprobacion = arte / "Verificación de texturas de título.json"
    if acumulado and comprobacion.is_file():
        texturas = leer_json(comprobacion)["archivos"]
    comprobacion_rotulos = arte / "Verificación de rótulos de atlas.json"
    if acumulado and comprobacion_rotulos.is_file():
        otros_rotulos = leer_json(comprobacion_rotulos)["archivos"]
    comprobacion_aviso = arte / "Verificación del aviso de arranque.json"
    if acumulado and comprobacion_aviso.is_file():
        aviso = leer_json(comprobacion_aviso)["archivos"]
        if otros_rotulos.keys() & aviso.keys():
            raise ValueError("El aviso de arranque y los atlas repiten una ruta")
        otros_rotulos |= aviso
    if texturas.keys() & otros_rotulos.keys():
        raise ValueError("Los manifiestos gráficos incluyen una misma ruta en dos grupos")
    if acumulado:
        for nombre_recurso, sha256 in (texturas | otros_rotulos).items():
            ruta = Path(nombre_recurso)
            interfaz_de_sistema = ruta.parts[:3] == ("Azurlane", "Content", "System")
            interfaz_de_batalla = ruta.parts[:4] == ("Azurlane", "Content", "Battle", "UI")
            interfaz_comun = ruta.parts[:4] == ("Azurlane", "Content", "Common", "UI")
            interfaz_del_mapa = ruta.parts[:4] == ("Azurlane", "Content", "World", "Ss")
            aviso_de_arranque = ruta.as_posix() in {
                "Azurlane/Content/Main/Texture/logo_Copy.uasset",
                "Azurlane/Content/Main/Texture/logo_Copy.uexp",
            }
            if (not (interfaz_de_sistema or interfaz_de_batalla or interfaz_comun
                     or interfaz_del_mapa or aviso_de_arranque)
                    or ".." in ruta.parts
                    or ruta.suffix not in {".uasset", ".uexp"}):
                raise ValueError(f"Ruta no admisible para una textura de interfaz: {nombre_recurso}")
            if nombre_recurso in texturas and ruta.parts[3] != "Title":
                raise ValueError(f"El manifiesto de título contiene una ruta ajena: {nombre_recurso}")
            datos = (arte / "Contenido" / ruta).read_bytes()
            if hashlib.sha256(datos).hexdigest() != sha256:
                raise ValueError(f"Cambió una textura del menú después de su verificación: {nombre_recurso}")
            destino = almacen / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(datos)

    archivos = {
        ruta.relative_to(almacen).as_posix(): hashlib.sha256(ruta.read_bytes()).hexdigest()
        for ruta in almacen.rglob("*")
        if ruta.is_file()
    }
    previstos = {archivo.as_posix() for ruta in (*guiones, *tablas, *subtitulos, *interfaz)
                 for archivo in (ruta, ruta.with_suffix(".uexp"))}
    if archivos.keys() != (previstos | texturas.keys() | otros_rotulos.keys()):
        raise ValueError("Hay archivos inesperados en el directorio de empaquetado")
    paquete = temporal / f"AzurLaneCrosswave-ES-{nombre}_P.pak"
    nuevo = paquete.with_suffix(".nuevo.pak")
    subprocess.run(
        [repak, "pack", "--version", "V7", "--compression", "Zlib", almacen, nuevo],
        cwd=temporal, check=True,
    )
    detalle = subprocess.check_output([repak, "hash-list", nuevo], cwd=temporal, text=True)
    huellas = {ruta: huella for huella, ruta in (linea.split(" ", 1) for linea in detalle.splitlines())}
    if huellas != archivos:
        raise ValueError("Las huellas del paquete y de los recursos preparados no coinciden")
    nuevo.replace(paquete)
    guardar(temporal / "Verificación estática.json", {
        "sha256": hashlib.sha256(paquete.read_bytes()).hexdigest(),
        "archivos": archivos,
        "guiones": {ruta.stem: total for ruta, total in guiones.items()},
        "textos_de_guion": sum(guiones.values()),
        "tablas": {ruta.stem: total for ruta, total in tablas.items()},
        "textos_de_tablas": sum(tablas.values()),
        "subtitulos_de_combate": {ruta.as_posix(): datos for ruta, datos in subtitulos.items()},
        "interfaz": {ruta.as_posix(): total for ruta, total in interfaz.items()},
        "texturas_de_titulo": sorted(texturas),
        "texturas_de_interfaz": sorted(otros_rotulos),
    })
    print(paquete)


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("uassetgui", type=Path)
    argumentos.add_argument("repak", type=Path)
    argumentos.add_argument("--acumulado", action="store_true", help="Conservar aparte el piloto del instalador")
    argumentos.add_argument("--trabajadores", type=int, default=1, help="Guiones distintos procesados en paralelo")
    parametros = argumentos.parse_args()
    if parametros.trabajadores < 1:
        argumentos.error("--trabajadores debe ser positivo")
    construir(parametros.uassetgui.resolve(), parametros.repak.resolve(), acumulado=parametros.acumulado,
              trabajadores=parametros.trabajadores)

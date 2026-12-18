# Reconstrucción de Azur Lane Crosswave en español

El instalador se prepara para Windows de 64 bits y para la edición inglesa de Steam, aplicación 1150080, compilación 5668371, depósito 1150083. Puedes ejecutar el EXE desde una carpeta accesible y con el juego cerrado. Reserva unos 5 GB para el respaldo y la preparación de los videos.

## Aplicación y restauración

Abre el instalador, pulsa **Examinar…** y selecciona la carpeta que contiene `Azurlane.exe`. La comprobación arranca automáticamente. Cuando termine, pulsa **Aplicar traducción** o **Restaurar original**. El juego carga los textos españoles desde `Azurlane/Content/Paks/AzurLaneCrosswave-ES_P.pak`. El instalador guarda el PAK base y los tres videos originales en `Respaldo Azur Lane Crosswave ES`, dentro de la carpeta del juego. Una huella SHA-256 incompatible detiene la aplicación. La primera instalación tarda varios minutos porque recompone los rótulos de tres videos.

Para actualizar desde la primera entrega, selecciona la misma carpeta con el juego cerrado y pulsa **Actualizar traducción**. Si esta edición ya está instalada, puedes pulsar **Reinstalar traducción**. El instalador reconoce el PAK por su huella y reutiliza los respaldos originales verificados. La restauración devuelve el texto y los videos originales de la edición inglesa.

Desde PowerShell puedes ejecutar la misma operación sustituyendo la ruta de ejemplo por la carpeta real del juego.

```powershell
Start-Process -FilePath '.\AzurLaneCrosswave-ES.exe' -ArgumentList '--aplicar "D:\Juegos\Azur Lane Crosswave"' -Wait
Start-Process -FilePath '.\AzurLaneCrosswave-ES.exe' -ArgumentList '--comprobar "D:\Juegos\Azur Lane Crosswave"' -Wait
Start-Process -FilePath '.\AzurLaneCrosswave-ES.exe' -ArgumentList '--restaurar "D:\Juegos\Azur Lane Crosswave"' -Wait
```

## Qué conservar para rehacer el parche

- `Código fuente` contiene los scripts, el instalador C++, el remapeador de Unreal en C# y la localización editable. Las escenas están en `Traducción/ev*.json`. Los archivos de tablas, voces, subtítulos y textos de interfaz están en esa misma carpeta. `Rótulos de atlas.json` y `Rótulos de videos.json` definen texto, posiciones y tiempos. El glosario y las decisiones editoriales sirven de referencia.
- `Código fuente/Insumos de reconstrucción` contiene los índices, las huellas y los extractos mínimos de la edición inglesa. Incluye los pares `.uasset` o `.umap` y `.uexp`, los mapas de celdas de los atlas y el inventario de interfaz y tablas. Conserva esta carpeta junto a los scripts. Solo la recuperación de un extracto perdido requiere volver al PAK inglés de Steam. En ese caso, usa el índice para recuperar la ruta interna exacta con repak, conserva la estructura `Azurlane/Content` y coteja la huella cuando figure en el lote editable.
- `Producto terminado` guarda el EXE verificado. La ruta rápida lo usa para reproducir la entrega exacta. La reconstrucción de la traducción desde las fuentes usa los insumos de `Código fuente`. `Temporales` se puede vaciar después de verificar una entrega.

## Preparación en Windows

Usa UAssetGUI **1.1.0** para recursos de Unreal **4.21**, repak **0.2.3**, Python **3.13.15** y Python **3.10 x64** con Pillow **12.3.0**. Los atlas usan Bahnschrift y el cálculo de anchura de créditos usa Segoe UI Semibold, ambas de Windows. Usa el SDK **.NET 9** para el remapeador y Visual Studio con las herramientas **C++ x64** y el **SDK de Windows** para el EXE. El instalador incorpora FFmpeg **9.0.1 full build de Gyan** con `libass` y `libx264`. El ensamblado del parche usa las herramientas compartidas. El EXE incluye sus propios recursos y FFmpeg.

## Reconstrucción desde cero

Abre PowerShell en la raíz del proyecto y ejecuta los comandos. Si usas otro Windows, ajusta las rutas a las herramientas allí disponibles.

```powershell
$h = 'D:\Entornos CLI\Chatpgt\Herramientas\Instaladas'
$python = Join-Path $h 'Python\3.13.15\python.exe'
$uassetgui = Join-Path $h 'UAssetGUI\1.1.0\UAssetGUI.exe'
$repak = Join-Path $h 'repak\0.2.3\repak.exe'
$pillow = Join-Path $h 'FHA Python 3.10'
$pythonArte = (& py -3.10 -B -c 'import sys; print(sys.executable)').Trim()
$ffmpeg = (Get-Command ffmpeg.exe -ErrorAction Stop).Source

& $python -B 'Código fuente/reconstruir.py' --uassetgui $uassetgui --repak $repak --ffmpeg $ffmpeg --python-arte $pythonArte --pillow $pillow
if ($LASTEXITCODE -ne 0) { throw 'La reconstrucción se detuvo. Revisa el error anterior.' }

& $python -B 'Código fuente/Verificación/comprobar_exe.py' 'Temporales/Instalador integrado/AzurLaneCrosswave-ES.exe' $repak --ffmpeg $ffmpeg
if ($LASTEXITCODE -ne 0) { throw 'El EXE y el paquete no pasaron la comprobación.' }
```

Si Pillow ya está instalado en el Python de arte, puedes omitir `--pillow`. El preparador procesa cuatro guiones en paralelo de forma predeterminada. Usa `--trabajadores 1` si tienes poca memoria. Los pasos de reconstrucción solo leen los insumos de `Código fuente` y las herramientas indicadas. Los modelos de una compilación terminada se reutilizan en las iteraciones posteriores mientras sigan presentes en `Temporales`. Si editas el icono, ejecuta `generar_icono.py` con el Python de arte antes de compilar. El recurso `crosswave.ico` ya está incluido.

## Recompilación rápida de la entrega publicada

Para volver a enlazar el instalador con la traducción publicada, ejecuta desde la raíz con el mismo Python de 64 bits y las herramientas C++ de Visual Studio.

```powershell
& $python -B 'Código fuente/recompilar_entrega.py'
```

El script extrae del EXE publicado los recursos RCDATA 101, 102 y 201–203. Recupera el PAK, el convertidor integrado y los tres ASS sin ejecutar el instalador. Coteja el PAK con `Insumos de reconstrucción/Manifiesto de la entrega.json` y compara los cinco recursos del EXE recompilado con los de la entrega. El resultado queda en `Temporales/Instalador integrado`. Para aplicar cambios a guiones, tablas, interfaz o rótulos desde las fuentes editables, ejecuta la reconstrucción desde cero. Usa una carpeta temporal vacía para que la vía rápida y la completa tengan comprobantes independientes.

## Cómo se creó el parche

1. Se identificó el depósito inglés y se inventariaron los textos de campaña, DLC, tablas, interfaz, subtítulos, voces y gráficos. Los lotes editables conservan las claves y las huellas de sus recursos de origen. Al traducir, mantén las claves, los marcadores de formato y las referencias del guion. Usa hasta 53 caracteres por línea para los guiones.
2. `localizar_titulo.py`, `localizar_rotulos.py` y `localizar_aviso.py` regeneran las texturas a partir de los originales. `preparar_kismet.py` extrae las bibliotecas de UAssetGUI y compila el localizador de literales. `preparar_rotulos_de_video.py` traduce la configuración editorial de apertura y créditos a archivos ASS.
3. `construir_piloto.py --acumulado` verifica los recursos de origen, reconstruye guiones y recursos de Unreal, comprueba lo que se lee tras la importación y empaqueta los archivos en un PAK V7 con Zlib. El manifiesto almacena una huella SHA-256 por entrada. Los originales del juego conservan su ruta y contenido.
4. `compilar_instalador_integrado.py` incorpora el PAK, FFmpeg y los tres ASS como recursos RCDATA del EXE. El instalador valida la edición inglesa, prepara el respaldo y pone el PAK español junto al original. FFmpeg aplica los rótulos a copias de los videos y conserva las pistas de audio. El instalador reconoce la primera entrega por su SHA-256 y restaura los originales desde el respaldo.

## Hallazgos técnicos que conviene conservar

- La versión de Steam usa textos de juego serializados en recursos de Unreal. Los `.locres` encontrados pertenecen al motor y a sus módulos de red. Los guiones `FsScriptAsset` guardan cadenas UTF-8 terminadas en cero y referencias a posiciones alineadas de dos en dos. `guion.py` reconstruye la tabla, reasigna las referencias y verifica sus tamaños y su firma. Usa los identificadores de cada lote para vincular texto y escena. Hay 466 escenas, incluidas las del DLC y los juramentos.
- La interfaz mezcla valores de propiedades de texto, constantes `FText` y cadenas ANSI o Unicode en bytecode Kismet. GameStartMap construye los avisos de DLC, SubMenuMap contiene una confirmación de salida distinta y PhotoSequenceMap proporciona un rótulo del modo foto. El remapeador vuelve a calcular los saltos al variar la longitud. Conserva `%0`, los delimitadores `・`, las secuencias de formato y los nombres internos de las tablas. Las plantillas numéricas de habilidades conservan sus variables.
- Los atlas SpriteStudio se regeneran desde sus celdas. El título toma sus coordenadas de `SS_title_parts_anm_01`, que se conserva como insumo aunque no se incluya en el PAK. El aviso de arranque usa DXT1. La receta de cada atlas, la geometría original y la comprobación de píxeles externos permiten reproducir los cambios sin localizar a mano los rótulos.
- Los seis MP4 están fuera del PAK. Tres contienen marcas editoriales y se preservan como originales. La apertura y los dos cierres reciben rótulos ASS por intervalos con los créditos configurados en `Rótulos de videos.json`. Las voces se conservan en su audio original. El instalador comprueba los respaldos y reconoce versiones por sus huellas.

## Verificación y entrega

El candidato queda en `Temporales/Instalador integrado`. El PAK y su manifiesto quedan en `Temporales/Paquete acumulado`. El verificador vuelve a leer el PAK, valida las escenas contra las fuentes y comprueba los recursos incrustados en el EXE. Escribe `Temporales/Verificación independiente del EXE.json`.

Para reproducir la entrega archivada, coteja las entradas con [el manifiesto de la entrega](Insumos%20de%20reconstrucción/Manifiesto%20de%20la%20entrega.json). Para comparar los cinco recursos incrustados byte a byte, usa la recompilación rápida con el EXE publicado. Las huellas de los archivos internos y de los ASS permiten distinguir cambios de contenido de diferencias de empaquetado o de enlace. Si editas textos o arte, revisa las diferencias esperadas. Para publicar un candidato, aplica y restaura en una copia aislada de la edición inglesa. Comprueba las huellas del PAK y los tres videos originales, el audio y la carga del español antes de sustituir el EXE de `Producto terminado`.

La edición verificada usa el PAK español SHA-256 `3e8b0a6eaeacf812c794538dc32bdfc5001e2def8c956dd4bae946921a1c6eaa` y el ejecutable SHA-256 `df8817465f13353f0bfe38ddf3a6951943b434ca5583c3954a1079049318c6cf`. El PAK inglés admitido tiene SHA-256 `0a5427bb1d99622d5d8f6fc25ee93d572683b490031610a77ad6f4112ee16ad1`. Para reconstruir solo el instalador cuando ya existe un PAK válido y están los tres ASS, ejecuta `compilar_instalador_integrado.py` con `--convertidor` y con la huella del PAK de la primera entrega, `--actualiza-desde c7e77b5fb90a2f700c8794e6b008c060da8aa027a9ad045536838becdd815b62`. [Arquitectura del parche](ARQUITECTURA.md)

En la prueba desde temporales vacíos, el PAK reconstruido conservó la huella de sus 1.112 archivos internos, y el convertidor y los tres ASS coincidieron con los publicados. El PAK recién empaquetado tiene una huella global diferente. En la recompilación rápida se recuperó el PAK publicado byte a byte y se comprobaron los cinco recursos incrustados en 25 segundos.

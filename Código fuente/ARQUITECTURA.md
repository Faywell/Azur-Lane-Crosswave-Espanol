# Arquitectura del parche de Azur Lane Crosswave

El parche instala una localización al español sobre la edición inglesa de Steam para Windows. Unreal Engine carga los recursos del PAK español junto al PAK base. La apertura y los dos cierres reciben rótulos en español mediante una transformación local de los videos de la instalación.

## Construcción

```text
Traducción editable + insumos conservados
    → guiones, tablas, interfaz y atlas de Unreal
    → PAK V7 con Zlib
    → EXE con PAK, FFmpeg y tres archivos ASS
```

| Componente | Responsabilidad |
| --- | --- |
| [Traducción](Traducci%C3%B3n/) | Guiones, tablas, interfaz, voces, subtítulos y recetas de rótulos. Conserva claves, marcadores y glosario al editar. |
| [Insumos de reconstrucción](Insumos%20de%20reconstrucci%C3%B3n/) | Extractos mínimos de Unreal, inventarios, huellas de origen y manifiesto de la entrega. |
| [Reconstrucción](reconstruir.py) | Ejecuta en orden las herramientas de gráficos, el remapeador, la compilación del PAK y el enlace del EXE. |
| [Guiones](guion.py) y [Kismet](Kismet/Program.cs) | Reescriben cadenas, reconstruyen referencias y recalculan saltos del bytecode. |
| [Construcción del PAK](construir_piloto.py) | Relee y compara los recursos reconstruidos, comprueba la cobertura y empaqueta el resultado. |
| [Compilación del instalador](compilar_instalador_integrado.py) | Incrusta el PAK en el recurso 101, FFmpeg en el 102 y los tres ASS en los recursos 201 a 203. |
| [Interfaz Win32](ventana_crosswave.hpp) e [icono](generar_icono.py) | Presenta la selección de carpeta, comprobación, aplicación y restauración, con progreso y créditos en el pie. El generador crea el icono náutico que se incrusta en el ejecutable. |

La construcción completa trabaja con los insumos de esta carpeta. El EXE publicado se usa en la recompilación rápida, que recupera sus recursos sin ejecutarlo. Los comandos, requisitos y hashes de referencia están en el [manual de reconstrucción](REPRODUCIR.md).

## Aplicación y restauración

1. [instalador.cpp](instalador.cpp) localiza la raíz que contiene `Azurlane.exe`, valida la huella SHA-256 del PAK inglés y reconoce el PAK español existente. Un mutex evita dos instalaciones concurrentes. El modo gráfico ejecuta la comprobación, la aplicación o la restauración en un hilo de trabajo y muestra su estado. El modo de consola admite `--comprobar`, `--aplicar` o `--restaurar`.
2. La aplicación guarda y verifica los originales en `Respaldo Azur Lane Crosswave ES`. [videos_instalador.hpp](videos_instalador.hpp) prepara la apertura y ambos cierres con los ASS incrustados, copia las pistas de audio y registra las huellas de las versiones reconocidas. El EXE publica el PAK español en `Azurlane/Content/Paks`. El juego usa las rutas habituales de los videos.
3. La restauración usa los respaldos verificados para reponer los videos y retira el PAK español reconocido. Conserva el PAK base y los archivos ajenos.

La ventana inicia el diagnóstico de solo lectura al seleccionar o escribir una carpeta. La aplicación y la restauración se habilitan cuando la comprobación termina correctamente. El diagnóstico reconoce una instalación inglesa compatible, una traducción verificada y una primera entrega que puede actualizarse. También detecta archivos desconocidos, respaldos dañados y videos que requieren reaplicar la traducción.

## Verificación

El [verificador](Verificaci%C3%B3n/comprobar_exe.py) relee el PAK, coteja el contenido de sus escenas con los lotes editables y comprueba los recursos del EXE. El [manifiesto de la entrega](Insumos%20de%20reconstrucci%C3%B3n/Manifiesto%20de%20la%20entrega.json) identifica por SHA-256 cada archivo empaquetado. Para validar una edición nueva, comprueba también la aplicación y la restauración sobre una copia aislada de Steam.

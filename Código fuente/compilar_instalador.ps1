[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Paquete
)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path $PSScriptRoot
$salida = Join-Path $raiz 'Temporales/Piloto estático/Instalador'
$pak = (Get-Item -LiteralPath $Paquete).FullName
if ((Split-Path $pak) -ne (Split-Path $salida) -or (Split-Path $pak -Leaf) -ne 'AzurLaneCrosswave-ES-Piloto_P.pak') {
    throw 'Primero genera el paquete piloto en la carpeta prevista.'
}

$vswhere = Join-Path ([Environment]::GetEnvironmentVariable('ProgramFiles(x86)')) 'Microsoft Visual Studio/Installer/vswhere.exe'
$visualStudio = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$visualStudio) { throw 'No se encontró un compilador C++ de Visual Studio.' }

New-Item -ItemType Directory -Path $salida -Force | Out-Null
$env:AZURLANE_VS = Join-Path $visualStudio 'VC/Auxiliary/Build/vcvars64.bat'
$env:AZURLANE_FUENTE = Join-Path $PSScriptRoot 'instalador.cpp'
$env:TEMP = $salida
$env:TMP = $salida
$suma = (Get-FileHash -LiteralPath $pak -Algorithm SHA256).Hash.ToLowerInvariant()
@"
#pragma once
constexpr auto sha_original = "0a5427bb1d99622d5d8f6fc25ee93d572683b490031610a77ad6f4112ee16ad1";
constexpr auto sha_parche = "$suma";
"@ | Set-Content -LiteralPath (Join-Path $salida 'huellas.hpp') -Encoding ascii
'101 RCDATA "../AzurLaneCrosswave-ES-Piloto_P.pak"' | Set-Content -LiteralPath (Join-Path $salida 'recursos.rc') -Encoding ascii

@'
@echo off
call "%AZURLANE_VS%" >nul
if errorlevel 1 exit /b 1
rc.exe /nologo /fo recursos.res recursos.rc
if errorlevel 1 exit /b 1
cl.exe /nologo /std:c++20 /W4 /WX /EHsc /utf-8 /O2 /MT /I . "%AZURLANE_FUENTE%" recursos.res /Fe:AzurLaneCrosswave-ES-Piloto.exe /link /SUBSYSTEM:WINDOWS bcrypt.lib user32.lib ole32.lib shell32.lib
if errorlevel 1 exit /b 1
dumpbin.exe /dependents AzurLaneCrosswave-ES-Piloto.exe > dependencias.txt
'@ | Set-Content -LiteralPath (Join-Path $salida 'compilar.cmd') -Encoding ascii

Push-Location -LiteralPath $salida
try {
    cmd.exe /d /c compilar.cmd
    if ($LASTEXITCODE) { throw 'Falló la compilación del piloto.' }
} finally {
    Pop-Location
}
Get-Item -LiteralPath (Join-Path $salida 'AzurLaneCrosswave-ES-Piloto.exe')

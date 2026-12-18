#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <bcrypt.h>
#include <shobjidl.h>
#include <shlobj.h>
#include <shlguid.h>
#include <shellapi.h>
#include <commctrl.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include "huellas.hpp"

namespace fs = std::filesystem;

constexpr auto original = L"Azurlane-WindowsNoEditor.pak";
constexpr auto directorio_paks = L"Azurlane/Content/Paks";
#ifdef LOCALIZACION_FINAL
constexpr auto titulo = L"Azur Lane Crosswave en español";
constexpr auto nombre_parche = L"AzurLaneCrosswave-ES_P.pak";
#else
constexpr auto titulo = L"Azur Lane Crosswave en español · Piloto";
constexpr auto nombre_parche = L"AzurLaneCrosswave-ES-Piloto_P.pak";
#endif

struct Mensaje {
    const wchar_t* texto;
};

struct Hash {
    BCRYPT_ALG_HANDLE algoritmo = nullptr;
    BCRYPT_HASH_HANDLE objeto = nullptr;

    ~Hash() {
        if (objeto) BCryptDestroyHash(objeto);
        if (algoritmo) BCryptCloseAlgorithmProvider(algoritmo, 0);
    }
};

std::string sha256(const fs::path& ruta) {
    std::ifstream entrada(ruta, std::ios::binary);
    if (!entrada) throw Mensaje{L"No se pudo leer un archivo del juego o del respaldo."};

    Hash hash;
    if (BCryptOpenAlgorithmProvider(&hash.algoritmo, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0 ||
        BCryptCreateHash(hash.algoritmo, &hash.objeto, nullptr, 0, nullptr, 0, 0) < 0) {
        throw Mensaje{L"No se pudo iniciar la comprobación SHA-256."};
    }

    std::vector<unsigned char> bloque(1024 * 1024);
    while (entrada.read(reinterpret_cast<char*>(bloque.data()), bloque.size()) || entrada.gcount()) {
        if (BCryptHashData(hash.objeto, bloque.data(), static_cast<ULONG>(entrada.gcount()), 0) < 0) {
            throw Mensaje{L"Falló la comprobación SHA-256."};
        }
    }
    if (!entrada.eof() || entrada.bad()) throw Mensaje{L"Lectura incompleta durante la comprobación."};

    std::array<unsigned char, 32> suma{};
    if (BCryptFinishHash(hash.objeto, suma.data(), static_cast<ULONG>(suma.size()), 0) < 0) {
        throw Mensaje{L"No se pudo completar la comprobación SHA-256."};
    }
    constexpr char hex[] = "0123456789abcdef";
    std::string texto;
    for (const auto byte : suma) {
        texto.push_back(hex[byte >> 4]);
        texto.push_back(hex[byte & 15]);
    }
    return texto;
}

class Temporal {
public:
    explicit Temporal(const fs::path& directorio) {
        std::array<wchar_t, MAX_PATH> nombre{};
        if (!GetTempFileNameW(directorio.c_str(), L"alc", 0, nombre.data())) {
            throw Mensaje{L"No se pudo crear un archivo temporal al lado del destino."};
        }
        ruta = nombre.data();
    }

    ~Temporal() {
        std::error_code ignorado;
        fs::remove(ruta, ignorado);
    }

    void publicar(const fs::path& destino, bool reemplazar = false) const {
        const DWORD opciones = MOVEFILE_WRITE_THROUGH | (reemplazar ? MOVEFILE_REPLACE_EXISTING : 0);
        if (!MoveFileExW(ruta.c_str(), destino.c_str(), opciones)) {
            throw Mensaje{L"No se pudo colocar el archivo. Comprueba el espacio, los permisos y si el juego está abierto."};
        }
    }

    fs::path ruta;
};

bool archivo_seguro(const fs::path& ruta) {
    const auto atributos = GetFileAttributesW(ruta.c_str());
    return atributos != INVALID_FILE_ATTRIBUTES &&
           (atributos & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY)) == 0;
}

void verificar(const fs::path& ruta, const char* suma, const wchar_t* error) {
    if (!archivo_seguro(ruta) || sha256(ruta) != suma) throw Mensaje{error};
}

void respaldar(const fs::path& base, const fs::path& destino, const char* huella = sha_original) {
    if (fs::exists(destino)) {
        verificar(destino, huella, L"El respaldo existente no coincide con la versión de Steam admitida.");
        return;
    }
    fs::create_directories(destino.parent_path());
    const Temporal copia(destino.parent_path());
    fs::copy_file(base, copia.ruta, fs::copy_options::overwrite_existing);
    verificar(copia.ruta, huella, L"El respaldo quedó incompleto. Comprueba el espacio disponible.");
    copia.publicar(destino);
}

void extraer_recurso(int numero, const fs::path& destino, const char* huella) {
    const auto instancia = GetModuleHandleW(nullptr);
    const auto recurso = FindResourceW(instancia, MAKEINTRESOURCEW(numero), MAKEINTRESOURCEW(10));
    const auto cargado = recurso ? LoadResource(instancia, recurso) : nullptr;
    const auto* datos = cargado ? static_cast<const char*>(LockResource(cargado)) : nullptr;
    const auto bytes = recurso ? SizeofResource(instancia, recurso) : 0;
    if (!datos || !bytes) throw Mensaje{L"Falta un recurso incorporado en el instalador."};

    std::ofstream salida(destino, std::ios::binary | std::ios::trunc);
    salida.write(datos, bytes);
    salida.close();
    if (!salida) throw Mensaje{L"No se pudo escribir un recurso del instalador."};
    verificar(destino, huella, L"La huella de un recurso extraído no coincide con la del instalador.");
}

void escribir_parche(const fs::path& destino, const std::string& huella_previa) {
    const Temporal copia(destino.parent_path());
    extraer_recurso(101, copia.ruta, sha_parche);
    if (!huella_previa.empty()) {
        verificar(destino, huella_previa.c_str(), L"El paquete instalado cambió durante la actualización.");
    }
    copia.publicar(destino, !huella_previa.empty());
}

#ifdef LOCALIZACION_FINAL
#include "videos_instalador.hpp"

class VentanaDeProgreso {
public:
    VentanaDeProgreso(bool visible, const wchar_t* accion) {
        if (visible && SUCCEEDED(CoCreateInstance(CLSID_ProgressDialog, nullptr, CLSCTX_INPROC_SERVER,
                                                  IID_PPV_ARGS(&dialogo)))) {
            dialogo->SetTitle(titulo);
            dialogo->SetLine(1, accion, FALSE, nullptr);
            dialogo->StartProgressDialog(nullptr, nullptr, PROGDLG_MARQUEEPROGRESS | PROGDLG_NOCANCEL, nullptr);
        }
    }
    ~VentanaDeProgreso() {
        if (dialogo) {
            dialogo->StopProgressDialog();
            dialogo->Release();
        }
    }
    IProgressDialog* dialogo = nullptr;
};
#endif

void ejecutar(const fs::path& raiz, bool aplicar, bool visible) {
    std::unique_ptr<void, decltype(&CloseHandle)> exclusion(
        CreateMutexW(nullptr, TRUE, L"Local\\AzurLaneCrosswaveEspInstalador"), CloseHandle);
    if (!exclusion || GetLastError() == ERROR_ALREADY_EXISTS) {
        throw Mensaje{L"Hay otra operación del instalador abierta."};
    }
    const auto carpeta = raiz / directorio_paks;
    const auto base = carpeta / original;
    const auto destino = carpeta / nombre_parche;
    const auto respaldo = raiz / L"Respaldo Azur Lane Crosswave ES";
    if (!archivo_seguro(raiz / L"Azurlane.exe") || !archivo_seguro(base)) {
        throw Mensaje{L"Selecciona la carpeta de Azur Lane Crosswave que contiene Azurlane.exe."};
    }

    std::string huella_instalada;
    if (fs::exists(destino)) {
        if (archivo_seguro(destino)) huella_instalada = sha256(destino);
        bool reconocida = huella_instalada == sha_parche;
#ifdef LOCALIZACION_FINAL
        reconocida |= !huella_instalada.empty() && huella_instalada == sha_parche_anterior;
#endif
        if (!reconocida) {
            throw Mensaje{L"Ya existe un paquete con ese nombre y contenido distinto."};
        }
    }
#ifdef LOCALIZACION_FINAL
    const VentanaDeProgreso progreso(visible, aplicar ? L"Comprobando el juego y preparando el respaldo."
                                                    : L"Comprobando los archivos antes de restaurar.");
#else
    (void)visible;
#endif
    if (!aplicar) {
#ifdef LOCALIZACION_FINAL
        restaurar_videos(raiz, respaldo);
#endif
        if (!huella_instalada.empty()) {
            verificar(destino, huella_instalada.c_str(), L"El paquete instalado cambió durante la restauración.");
            if (!fs::remove(destino)) throw Mensaje{L"No se pudo retirar el paquete español."};
        }
        return;
    }

    verificar(base, sha_original, L"El paquete original no coincide con la edición inglesa de Steam admitida.");
#ifdef LOCALIZACION_FINAL
    auto videos_preparados = examinar_videos(raiz, respaldo);
#endif
    const auto copia = respaldo / original;
    respaldar(base, copia);
#ifdef LOCALIZACION_FINAL
    aplicar_videos(videos_preparados, progreso.dialogo);
#endif
    if (huella_instalada != sha_parche) escribir_parche(destino, huella_instalada);
}

fs::path elegir_carpeta(HWND propietario = nullptr) {
    IFileOpenDialog* dialogo = nullptr;
    if (FAILED(CoCreateInstance(CLSID_FileOpenDialog, nullptr, CLSCTX_INPROC_SERVER,
                                IID_PPV_ARGS(&dialogo)))) {
        throw Mensaje{L"No se pudo abrir el selector de carpeta de Windows."};
    }
    DWORD opciones = 0;
    dialogo->GetOptions(&opciones);
    dialogo->SetOptions(opciones | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST |
                        FOS_HIDEPINNEDPLACES | FOS_DONTADDTORECENT);
    dialogo->SetTitle(L"Selecciona la carpeta de Azur Lane Crosswave");
    IShellItem* equipo = nullptr;
    if (SUCCEEDED(SHGetKnownFolderItem(FOLDERID_ComputerFolder, KF_FLAG_DEFAULT, nullptr,
                                      IID_PPV_ARGS(&equipo)))) {
        dialogo->SetFolder(equipo);
        equipo->Release();
    }
    fs::path resultado;
    if (SUCCEEDED(dialogo->Show(propietario))) {
        IShellItem* carpeta = nullptr;
        if (SUCCEEDED(dialogo->GetResult(&carpeta))) {
            PWSTR nombre = nullptr;
            if (SUCCEEDED(carpeta->GetDisplayName(SIGDN_FILESYSPATH, &nombre))) {
                resultado = nombre;
                CoTaskMemFree(nombre);
            }
            carpeta->Release();
        }
    }
    dialogo->Release();
    return resultado;
}

void escribir_consola(DWORD canal, const wchar_t* texto) {
    const auto salida = GetStdHandle(canal);
    if (!salida || salida == INVALID_HANDLE_VALUE) return;
    const std::wstring linea = std::wstring(texto) + L"\r\n";
    DWORD modo, escritos;
    if (GetConsoleMode(salida, &modo)) {
        WriteConsoleW(salida, linea.data(), static_cast<DWORD>(linea.size()), &escritos, nullptr);
        return;
    }
    const auto caracteres = static_cast<int>(linea.size());
    const auto bytes = WideCharToMultiByte(CP_UTF8, 0, linea.data(), caracteres, nullptr, 0, nullptr, nullptr);
    if (bytes <= 0) return;
    std::string utf8(bytes, '\0');
    if (WideCharToMultiByte(CP_UTF8, 0, linea.data(), caracteres, utf8.data(), bytes, nullptr, nullptr) == bytes)
        WriteFile(salida, utf8.data(), static_cast<DWORD>(bytes), &escritos, nullptr);
}

void mostrar_error(bool consola, const wchar_t* texto) {
    if (consola) escribir_consola(STD_ERROR_HANDLE, texto);
    else MessageBoxW(nullptr, texto, titulo, MB_OK | MB_ICONERROR);
}

#ifdef LOCALIZACION_FINAL
enum class EstadoTraduccion { original, actualizar, instalada };

struct RevisionInstalacion {
    EstadoTraduccion estado;
    const wchar_t* detalle;
};

RevisionInstalacion comprobar_instalacion(const fs::path& raiz) {
    const auto carpeta = raiz / directorio_paks;
    const auto respaldo = raiz / L"Respaldo Azur Lane Crosswave ES";
    if (!archivo_seguro(raiz / L"Azurlane.exe"))
        throw Mensaje{L"Selecciona la carpeta que contiene Azurlane.exe."};
    verificar(carpeta / original, sha_original, L"El PAK base no coincide con la edición inglesa compatible.");
    const auto estado_videos = examinar_videos(raiz, respaldo);
    for (const auto& video : estado_videos) {
        if (fs::exists(video.respaldo))
            verificar(video.respaldo, video.datos->sha_original, L"El respaldo de uno de los videos está dañado.");
    }
    const auto copia = respaldo / original;
    if (fs::exists(copia)) verificar(copia, sha_original, L"El respaldo del PAK base está dañado.");
    const auto parche = carpeta / nombre_parche;
    if (!fs::exists(parche)) {
        const bool video_parcheado = std::any_of(estado_videos.begin(), estado_videos.end(),
            [](const auto& video) { return video.actual != video.datos->sha_original; });
        if (video_parcheado)
            return {EstadoTraduccion::actualizar, L"Hay videos localizados. Puedes completar la instalación o restaurarlos."};
        return {EstadoTraduccion::original, L"Edición inglesa compatible. Puedes aplicar la traducción."};
    }
    if (!archivo_seguro(parche)) throw Mensaje{L"El PAK español no es un archivo normal."};
    const auto instalada = sha256(parche);
    if (instalada != sha_parche && instalada != sha_parche_anterior)
        throw Mensaje{L"Hay un PAK ajeno con el nombre del parche."};
    if (instalada == sha_parche_anterior)
        return {EstadoTraduccion::actualizar, L"Primera edición reconocida. Puedes actualizar la traducción."};
    for (const auto& video : estado_videos) {
        const auto esperado = std::find_if(video.versiones.begin(), video.versiones.end(),
            [&](const auto& version) {
                return version.first == video.datos->sha_rotulos && version.second == video.actual;
            });
        if (esperado == video.versiones.end())
            return {EstadoTraduccion::actualizar, L"Parche reconocido. Puedes actualizar los videos."};
    }
    verificar(copia, sha_original, L"Falta el respaldo del PAK base.");
    return {EstadoTraduccion::instalada, L"Traducción instalada. PAK, videos y respaldos comprobados."};
}

#include "ventana_crosswave.hpp"
#endif

int WINAPI wWinMain([[maybe_unused]] HINSTANCE instancia, HINSTANCE, PWSTR, int) {
    int total = 0;
    auto argumentos = CommandLineToArgvW(GetCommandLineW(), &total);
    if (!argumentos) return 1;
    bool aplicar = false;
#ifdef LOCALIZACION_FINAL
    bool comprobar = false;
#endif
    const bool consola = total > 1;
    fs::path raiz;
    if (consola && total == 3) {
        const std::wstring accion = argumentos[1];
        if (accion == L"--aplicar" || accion == L"--restaurar") {
            aplicar = accion == L"--aplicar";
            raiz = argumentos[2];
        }
#ifdef LOCALIZACION_FINAL
        if (accion == L"--comprobar") {
            comprobar = true;
            raiz = argumentos[2];
        }
#endif
    }
    LocalFree(argumentos);

    const auto com = consola ? E_FAIL : CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
    int resultado = 0;
    try {
        if (!consola) {
            if (FAILED(com)) throw Mensaje{L"No se pudo iniciar el selector de archivos."};
#ifdef LOCALIZACION_FINAL
            resultado = mostrar_instalador(instancia);
#else
            const int respuesta = MessageBoxW(
                nullptr,
                         L"Este piloto traduce el inicio de la campaña y parte de la interfaz.\n\n"
                         L"Sí: aplicar el piloto y guardar un respaldo.\n"
                         L"No: retirar el piloto.\nCancelar: salir.",
                titulo, MB_YESNOCANCEL | MB_ICONINFORMATION | MB_DEFBUTTON3);
            if (respuesta == IDYES || respuesta == IDNO) {
                aplicar = respuesta == IDYES;
                raiz = elegir_carpeta();
            }
#endif
        }
        if (!raiz.empty()) {
#ifdef LOCALIZACION_FINAL
            if (comprobar) {
                const auto estado = comprobar_instalacion(fs::absolute(raiz));
                escribir_consola(STD_OUTPUT_HANDLE, estado.detalle);
            } else {
                ejecutar(fs::absolute(raiz), aplicar, !consola);
            }
#else
            ejecutar(fs::absolute(raiz), aplicar, !consola);
            if (!consola) MessageBoxW(nullptr, aplicar ? L"Piloto aplicado." : L"Piloto retirado.", titulo, MB_OK);
#endif
        } else if (consola) {
            resultado = 2;
        }
    } catch (const Mensaje& error) {
        mostrar_error(consola, error.texto);
        resultado = 1;
    } catch (const std::exception&) {
        mostrar_error(consola, L"Falló el acceso a los archivos. Comprueba los permisos y el espacio disponible.");
        resultado = 1;
    }
    if (SUCCEEDED(com)) CoUninitialize();
    return resultado;
}

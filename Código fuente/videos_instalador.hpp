#pragma once

#include "huellas_videos.hpp"

struct EstadoVideo {
    const DatosVideo* datos;
    fs::path original;
    fs::path respaldo;
    fs::path recibo;
    std::string actual;
    std::vector<std::pair<std::string, std::string>> versiones;
    std::unique_ptr<Temporal> preparado;
};

bool parece_huella(const std::string& valor) {
    return valor.size() == 64 && valor.find_first_not_of("0123456789abcdef") == std::string::npos;
}

std::vector<std::pair<std::string, std::string>> leer_versiones(const fs::path& ruta) {
    std::vector<std::pair<std::string, std::string>> versiones;
    if (!fs::exists(ruta)) return versiones;
    if (!archivo_seguro(ruta)) throw Mensaje{L"El registro de videos no es un archivo normal."};
    std::ifstream entrada(ruta);
    for (std::string rotulos, video; entrada >> rotulos;) {
        if (!(entrada >> video) || !parece_huella(rotulos) || !parece_huella(video))
            throw Mensaje{L"El registro previo de un video está dañado."};
        versiones.emplace_back(std::move(rotulos), std::move(video));
    }
    if (!entrada.eof() || entrada.bad())
        throw Mensaje{L"No se pudo leer el registro previo de un video."};
    return versiones;
}

std::vector<EstadoVideo> examinar_videos(const fs::path& raiz, const fs::path& respaldo) {
    std::vector<EstadoVideo> estados;
    const auto originales = raiz / L"Azurlane/Content/Movies";
    const auto copias = respaldo / L"Videos";
    for (const auto& datos : videos) {
        const auto ruta = originales / datos.nombre;
        const auto copia = copias / datos.nombre;
        auto recibo = copia;
        recibo += L".sha256";
        if (!archivo_seguro(ruta)) throw Mensaje{L"Falta uno de los videos originales en la carpeta Movies."};
        auto actual = sha256(ruta);
        auto versiones = leer_versiones(recibo);
        if (actual != datos.sha_original) {
            bool conocido = false;
            for (const auto& version : versiones) conocido |= version.second == actual;
            if (!conocido)
                throw Mensaje{L"Hay un video de una versión distinta o modificado por otro parche."};
            verificar(copia, datos.sha_original, L"Falta el respaldo original de un video localizado.");
        }
        estados.push_back({&datos, ruta, copia, recibo, std::move(actual), std::move(versiones), nullptr});
    }
    return estados;
}

void guardar_version(const EstadoVideo& estado, const std::string& huella) {
    Temporal temporal(estado.recibo.parent_path());
    std::ofstream salida(temporal.ruta, std::ios::trunc);
    for (const auto& version : estado.versiones) salida << version.first << ' ' << version.second << '\n';
    salida << estado.datos->sha_rotulos << ' ' << huella << '\n';
    salida.close();
    if (!salida) throw Mensaje{L"No se pudo guardar la huella de un video localizado."};
    temporal.publicar(estado.recibo, true);
}

std::wstring entre_comillas(const fs::path& ruta) {
    return L"\"" + ruta.wstring() + L"\"";
}

void producir_video(const fs::path& herramienta, const EstadoVideo& estado, const fs::path& rotulos) {
    const auto carpeta = rotulos.parent_path();
    auto argumentos = entre_comillas(herramienta)
        + L" -nostdin -hide_banner -loglevel error -y -threads 2 -filter_threads 2 -i "
        + entre_comillas(estado.respaldo)
        + L" -map 0:v:0 -map 0:a:0 -map_metadata 0 -vf ass=" + rotulos.filename().wstring()
        + L" -c:v libx264 -pix_fmt yuv420p -preset fast -crf 16 -threads 4 -c:a copy"
          L" -movflags +faststart -f mp4 " + entre_comillas(estado.preparado->ruta);
    STARTUPINFOW inicio{};
    inicio.cb = sizeof(inicio);
    PROCESS_INFORMATION proceso{};
    if (!CreateProcessW(herramienta.c_str(), argumentos.data(), nullptr, nullptr, FALSE,
                        CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS, nullptr, carpeta.c_str(),
                        &inicio, &proceso)) {
        throw Mensaje{L"No se pudo iniciar el preparador incluido para localizar los videos."};
    }
    CloseHandle(proceso.hThread);
    const auto espera = WaitForSingleObject(proceso.hProcess, INFINITE);
    DWORD resultado = 1;
    const auto leido = GetExitCodeProcess(proceso.hProcess, &resultado);
    CloseHandle(proceso.hProcess);
    if (espera != WAIT_OBJECT_0 || !leido || resultado != 0
        || !archivo_seguro(estado.preparado->ruta) || fs::file_size(estado.preparado->ruta) < 100000) {
        throw Mensaje{L"No se completó la localización de un video. Comprueba el espacio disponible."};
    }
}

void aplicar_videos(std::vector<EstadoVideo>& estados, IProgressDialog* progreso) {
    std::unique_ptr<Temporal> herramienta;
    for (auto& estado : estados) {
        respaldar(estado.original, estado.respaldo, estado.datos->sha_original);
        bool vigente = false;
        for (const auto& version : estado.versiones)
            vigente |= version.first == estado.datos->sha_rotulos && version.second == estado.actual;
        if (vigente) continue;

        if (progreso) {
            progreso->SetLine(1, L"Localizando los videos. Esto puede tardar varios minutos.", FALSE, nullptr);
            progreso->SetLine(2, estado.datos->nombre, FALSE, nullptr);
        }
        if (!herramienta) {
            herramienta = std::make_unique<Temporal>(estado.respaldo.parent_path());
            extraer_recurso(102, herramienta->ruta, sha_convertidor);
        }
        const Temporal rotulos(estado.respaldo.parent_path());
        extraer_recurso(estado.datos->recurso, rotulos.ruta, estado.datos->sha_rotulos);
        estado.preparado = std::make_unique<Temporal>(estado.original.parent_path());
        producir_video(herramienta->ruta, estado, rotulos.ruta);
        guardar_version(estado, sha256(estado.preparado->ruta));
    }
    for (auto& estado : estados) {
        if (estado.preparado) {
            verificar(estado.original, estado.actual.c_str(), L"El video cambió mientras se preparaba su traducción.");
            estado.preparado->publicar(estado.original, true);
        }
    }
}

void restaurar_videos(const fs::path& raiz, const fs::path& respaldo) {
    auto estados = examinar_videos(raiz, respaldo);
    for (auto& estado : estados) {
        if (estado.actual == estado.datos->sha_original) continue;
        estado.preparado = std::make_unique<Temporal>(estado.original.parent_path());
        fs::copy_file(estado.respaldo, estado.preparado->ruta, fs::copy_options::overwrite_existing);
        verificar(estado.preparado->ruta, estado.datos->sha_original,
                  L"No se pudo preparar una copia íntegra del video original.");
    }
    for (auto& estado : estados) {
        if (estado.preparado) {
            verificar(estado.original, estado.actual.c_str(), L"El video cambió mientras se preparaba su restauración.");
            estado.preparado->publicar(estado.original, true);
        }
    }
}

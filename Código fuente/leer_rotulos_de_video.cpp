#include <algorithm>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>

#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Media.Ocr.h>
#include <winrt/Windows.Storage.Streams.h>
#include <winrt/Windows.Storage.h>

namespace fs = std::filesystem;
using namespace winrt::Windows;

int wmain(int argc, wchar_t** argv) {
    if (argc != 2) {
        std::cerr << "Indica la carpeta de fotogramas PNG.\n";
        return 2;
    }
    try {
        winrt::init_apartment();
        auto reconocedor = Media::Ocr::OcrEngine::TryCreateFromLanguage(Globalization::Language(L"es-MX"));
        if (!reconocedor) {
            std::cerr << "El idioma es-MX no está disponible en el motor de reconocimiento.\n";
            return 3;
        }

        std::vector<fs::path> imagenes;
        for (const auto& entrada : fs::directory_iterator(argv[1])) {
            if (entrada.is_regular_file() && entrada.path().extension() == L".png")
                imagenes.push_back(entrada.path());
        }
        std::sort(imagenes.begin(), imagenes.end());
        if (imagenes.empty()) {
            std::cerr << "No hay imágenes PNG en la carpeta.\n";
            return 4;
        }

        std::cout << "fotograma\tx\ty\tancho\talto\ttexto\n";
        for (const auto& ruta : imagenes) {
            auto archivo = Storage::StorageFile::GetFileFromPathAsync(fs::absolute(ruta).wstring()).get();
            auto flujo = archivo.OpenAsync(Storage::FileAccessMode::Read).get();
            auto lector = Graphics::Imaging::BitmapDecoder::CreateAsync(flujo).get();
            auto mapa = lector.GetSoftwareBitmapAsync().get();
            auto resultado = reconocedor.RecognizeAsync(mapa).get();
            for (const auto& linea : resultado.Lines()) {
                auto palabras = linea.Words();
                if (palabras.Size() == 0) continue;
                const auto primera = palabras.GetAt(0).BoundingRect();
                float x = primera.X;
                float y = primera.Y;
                float derecha = x + primera.Width;
                float abajo = y + primera.Height;
                for (const auto& palabra : palabras) {
                    const auto caja = palabra.BoundingRect();
                    x = std::min(x, caja.X);
                    y = std::min(y, caja.Y);
                    derecha = std::max(derecha, caja.X + caja.Width);
                    abajo = std::max(abajo, caja.Y + caja.Height);
                }
                std::cout << winrt::to_string(ruta.filename().wstring()) << '\t' << x << '\t' << y << '\t'
                          << derecha - x << '\t' << abajo - y << '\t'
                          << winrt::to_string(linea.Text()) << '\n';
            }
            mapa.Close();
            flujo.Close();
        }
    } catch (const winrt::hresult_error& e) {
        std::cerr << winrt::to_string(e.message()) << '\n';
        return 5;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 6;
    }
}

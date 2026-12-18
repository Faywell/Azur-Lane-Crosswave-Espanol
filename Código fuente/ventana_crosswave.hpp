#pragma once

namespace interfaz {
constexpr wchar_t clase[] = L"CrosswaveInstalador";
constexpr UINT operacion_lista = WM_APP + 1;
constexpr UINT_PTR revisar_ruta = 1;
constexpr COLORREF fondo = RGB(12, 25, 43);
constexpr COLORREF panel = RGB(22, 41, 63);
constexpr COLORREF texto = RGB(226, 242, 250);
constexpr COLORREF tenue = RGB(162, 193, 211);
constexpr COLORREF acento = RGB(85, 225, 211);
constexpr COLORREF borde = RGB(69, 116, 139);
enum Boton { carpeta = 101, comprobar, aplicar, restaurar, campo_ruta };

struct Ventana {
    HWND hwnd{}, ruta{}, estado{}, barra{};
    std::array<HWND, 3> botones{};
    HFONT normal{}, encabezado{}, destacado{};
    HBRUSH brocha{};
    HICON icono{};
    std::thread trabajo;
    std::wstring resultado;
    bool ocupada = false;
    bool apta = false;
    bool exito = false;
    int operacion = 0;
    EstadoTraduccion deteccion = EstadoTraduccion::original;
    UINT dpi = 96;

    ~Ventana() {
        if (trabajo.joinable()) trabajo.join();
        for (auto fuente : {normal, encabezado, destacado}) DeleteObject(fuente);
        DeleteObject(brocha);
        if (icono) DestroyIcon(icono);
    }

    int px(int valor) const { return MulDiv(valor, static_cast<int>(dpi), 96); }

    HWND control(const wchar_t* clase_control, const wchar_t* nombre, DWORD estilo,
                 int x, int y, int w, int h, int id = 0, DWORD ex = 0) const {
        return CreateWindowExW(ex, clase_control, nombre, WS_CHILD | WS_VISIBLE | estilo,
            px(x), px(y), px(w), px(h), hwnd,
            reinterpret_cast<HMENU>(static_cast<INT_PTR>(id)), GetModuleHandleW(nullptr), nullptr);
    }

    void crear() {
        normal = CreateFontW(-px(16), 0, 0, 0, FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                             CLEARTYPE_QUALITY, 0, L"Segoe UI");
        encabezado = CreateFontW(-px(35), 0, 0, 0, FW_BOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                                 CLEARTYPE_QUALITY, 0, L"Bahnschrift");
        destacado = CreateFontW(-px(16), 0, 0, 0, FW_SEMIBOLD, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                                CLEARTYPE_QUALITY, 0, L"Segoe UI");
        brocha = CreateSolidBrush(panel);
        ruta = control(L"EDIT", L"", WS_TABSTOP | ES_AUTOHSCROLL,
                       44, 168, 490, 32, campo_ruta, WS_EX_CLIENTEDGE);
        estado = control(L"STATIC", L"La carpeta del juego se comprueba al seleccionarla.",
                         SS_LEFT, 44, 318, 620, 48);
        barra = control(PROGRESS_CLASSW, L"", PBS_MARQUEE, 44, 364, 620, 5);
        ShowWindow(barra, SW_HIDE);
        botones = {
            control(L"BUTTON", L"Examinar…", WS_TABSTOP | BS_OWNERDRAW, 548, 166, 116, 37, carpeta),
            control(L"BUTTON", L"Aplicar traducción", WS_TABSTOP | BS_OWNERDRAW, 44, 224, 303, 47, aplicar),
            control(L"BUTTON", L"Restaurar original", WS_TABSTOP | BS_OWNERDRAW, 361, 224, 303, 47, restaurar),
        };
        for (HWND control_hwnd : {ruta, estado})
            SendMessageW(control_hwnd, WM_SETFONT, reinterpret_cast<WPARAM>(normal), TRUE);
        SendMessageW(ruta, EM_SETLIMITTEXT, 32766, 0);
        activar_controles();
        icono = static_cast<HICON>(LoadImageW(GetModuleHandleW(nullptr), MAKEINTRESOURCEW(1),
                                            IMAGE_ICON, px(64), px(64), LR_DEFAULTCOLOR));
    }

    void activar_controles() const {
        EnableWindow(ruta, !ocupada);
        EnableWindow(botones[0], !ocupada);
        EnableWindow(botones[1], !ocupada && apta);
        EnableWindow(botones[2], !ocupada && apta);
    }

    void cambio_ruta() {
        if (ocupada) return;
        KillTimer(hwnd, revisar_ruta);
        apta = false;
        SetWindowTextW(botones[1], L"Aplicar traducción");
        activar_controles();
        if (GetWindowTextLengthW(ruta) == 0) {
            SetWindowTextW(estado, L"La carpeta del juego se comprueba al seleccionarla.");
            return;
        }
        SetWindowTextW(estado, L"Comprobación pendiente…");
        SetTimer(hwnd, revisar_ruta, 800, nullptr);
    }

    void rotulo(HDC dc, const wchar_t* valor, int x, int y, HFONT fuente, COLORREF color) const {
        const auto anterior = SelectObject(dc, fuente);
        SetBkMode(dc, TRANSPARENT);
        SetTextColor(dc, color);
        TextOutW(dc, px(x), px(y), valor, lstrlenW(valor));
        SelectObject(dc, anterior);
    }

    void pintar(HDC dc) const {
        RECT total{};
        GetClientRect(hwnd, &total);
        SetDCBrushColor(dc, fondo);
        FillRect(dc, &total, static_cast<HBRUSH>(GetStockObject(DC_BRUSH)));
        const RECT tarjeta{px(24), px(123), px(686), px(392)};
        FillRect(dc, &tarjeta, brocha);
        const auto lapiz = SelectObject(dc, GetStockObject(DC_PEN));
        SetDCPenColor(dc, borde);
        for (int i = 0; i < 3; ++i) {
            const POINT onda[] = {{px(492), px(106 - i * 10)}, {px(550), px(77 - i * 10)},
                {px(617), px(94 - i * 10)}, {px(708), px(48 - i * 10)}};
            Polyline(dc, onda, static_cast<int>(std::size(onda)));
        }
        SelectObject(dc, lapiz);
        if (icono) DrawIconEx(dc, px(32), px(26), icono, px(60), px(60), 0, nullptr, DI_NORMAL);
        rotulo(dc, L"Azur Lane Crosswave", 110, 22, encabezado, texto);
        rotulo(dc, L"Parche en español  ·  Steam / edición inglesa", 112, 70, normal, acento);
        rotulo(dc, L"Carpeta del juego", 44, 140, destacado, texto);
        rotulo(dc, L"Estado de la instalación", 44, 291, destacado, acento);
        rotulo(dc, L"FaYwell  ·  Traducción e instalador", 25, 404, normal, tenue);
        const RECT ia{px(281), px(398), px(486), px(430)};
        FillRect(dc, &ia, brocha);
        rotulo(dc, L"✦  Con asistencia de IA", 291, 405, destacado, acento);
    }

    void pintar_boton(const DRAWITEMSTRUCT& d) const {
        const bool principal = d.CtlID == aplicar;
        const bool pulsado = (d.itemState & ODS_SELECTED) != 0;
        const bool apagado = (d.itemState & ODS_DISABLED) != 0;
        SetDCBrushColor(d.hDC, apagado ? RGB(39, 61, 78) : principal ?
            (pulsado ? RGB(55, 189, 181) : acento) : (pulsado ? RGB(43, 83, 107) : RGB(27, 56, 77)));
        FillRect(d.hDC, &d.rcItem, static_cast<HBRUSH>(GetStockObject(DC_BRUSH)));
        SetDCBrushColor(d.hDC, borde);
        FrameRect(d.hDC, &d.rcItem, static_cast<HBRUSH>(GetStockObject(DC_BRUSH)));
        wchar_t etiqueta[80]{};
        GetWindowTextW(d.hwndItem, etiqueta, static_cast<int>(std::size(etiqueta)));
        const auto anterior = SelectObject(d.hDC, destacado);
        SetBkMode(d.hDC, TRANSPARENT);
        SetTextColor(d.hDC, apagado ? tenue : principal ? fondo : texto);
        RECT r = d.rcItem;
        DrawTextW(d.hDC, etiqueta, -1, &r, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
        SelectObject(d.hDC, anterior);
        if (d.itemState & ODS_FOCUS) {
            InflateRect(&r, -px(4), -px(4));
            DrawFocusRect(d.hDC, &r);
        }
    }

    void operar(int id) {
        if (ocupada) return;
        if (id == carpeta) {
            const auto elegida = elegir_carpeta(hwnd);
            if (!elegida.empty()) {
                SetWindowTextW(ruta, elegida.c_str());
            }
            return;
        }
        if (id != comprobar && id != aplicar && id != restaurar) return;
        if (id != comprobar && !apta) return;
        const auto longitud = GetWindowTextLengthW(ruta);
        std::wstring valor(static_cast<size_t>(longitud) + 1, L'\0');
        GetWindowTextW(ruta, valor.data(), longitud + 1);
        valor.resize(static_cast<size_t>(longitud));
        if (valor.empty()) {
            SetWindowTextW(estado, L"Selecciona primero la carpeta del juego.");
            SetFocus(ruta);
            return;
        }
        if (id == restaurar && MessageBoxW(hwnd, L"¿Restaurar el idioma original desde el respaldo?",
                titulo, MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2) != IDYES) return;
        ocupada = true;
        exito = false;
        operacion = id;
        activar_controles();
        SetWindowTextW(estado, id == comprobar ? L"Verificando archivos…" :
            id == aplicar ? L"Aplicando la traducción y comprobando el respaldo…" : L"Restaurando los originales…");
        ShowWindow(barra, SW_SHOW);
        SendMessageW(barra, PBM_SETMARQUEE, TRUE, 40);
        try {
            trabajo = std::thread([this, id, valor] {
                try {
                    const auto raiz = fs::absolute(fs::path(valor));
                    if (id == comprobar) {
                        const auto revision = comprobar_instalacion(raiz);
                        deteccion = revision.estado;
                        resultado = revision.detalle;
                    }
                    else {
                        ejecutar(raiz, id == aplicar, false);
                        deteccion = id == aplicar ? EstadoTraduccion::instalada : EstadoTraduccion::original;
                        resultado = id == aplicar ? L"Traducción aplicada. Ya puedes abrir el juego." :
                                                    L"Idioma original restaurado.";
                    }
                    exito = true;
                } catch (const Mensaje& error) {
                    resultado = error.texto;
                } catch (const std::exception&) {
                    resultado = L"Falló la operación. Revisa los permisos y el espacio disponible.";
                }
                PostMessageW(hwnd, operacion_lista, 0, 0);
            });
        } catch (const std::exception&) {
            resultado = L"No se pudo iniciar la operación.";
            terminar();
        }
    }

    void terminar() {
        if (trabajo.joinable()) trabajo.join();
        ocupada = false;
        if (operacion == comprobar) apta = exito;
        SendMessageW(barra, PBM_SETMARQUEE, FALSE, 0);
        ShowWindow(barra, SW_HIDE);
        activar_controles();
        if (exito) {
            const auto accion = deteccion == EstadoTraduccion::instalada ? L"Reinstalar traducción" :
                deteccion == EstadoTraduccion::actualizar ? L"Actualizar traducción" : L"Aplicar traducción";
            SetWindowTextW(botones[1], accion);
        }
        SetWindowTextW(estado, resultado.c_str());
    }
};

LRESULT CALLBACK mensaje(HWND hwnd, UINT id, WPARAM w, LPARAM l) {
    if (id == WM_NCCREATE) {
        auto* ventana = static_cast<Ventana*>(reinterpret_cast<CREATESTRUCTW*>(l)->lpCreateParams);
        ventana->hwnd = hwnd;
        SetWindowLongPtrW(hwnd, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(ventana));
    }
    auto* v = reinterpret_cast<Ventana*>(GetWindowLongPtrW(hwnd, GWLP_USERDATA));
    if (!v) return DefWindowProcW(hwnd, id, w, l);
    switch (id) {
    case WM_CREATE: v->crear(); return 0;
    case WM_COMMAND:
        if (LOWORD(w) == campo_ruta && HIWORD(w) == EN_CHANGE) {
            v->cambio_ruta();
            return 0;
        }
        if (HIWORD(w) == BN_CLICKED) {
            try { v->operar(LOWORD(w)); }
            catch (const Mensaje& error) { SetWindowTextW(v->estado, error.texto); }
        }
        return 0;
    case WM_TIMER:
        if (w == revisar_ruta) {
            KillTimer(hwnd, revisar_ruta);
            v->operar(comprobar);
            return 0;
        }
        break;
    case operacion_lista: v->terminar(); return 0;
    case WM_DRAWITEM: v->pintar_boton(*reinterpret_cast<DRAWITEMSTRUCT*>(l)); return TRUE;
    case WM_CTLCOLOREDIT:
    case WM_CTLCOLORSTATIC:
        SetTextColor(reinterpret_cast<HDC>(w), texto);
        SetBkColor(reinterpret_cast<HDC>(w), panel);
        return reinterpret_cast<LRESULT>(v->brocha);
    case WM_PAINT: {
        PAINTSTRUCT ps{};
        v->pintar(BeginPaint(hwnd, &ps));
        EndPaint(hwnd, &ps);
        return 0;
    }
    case WM_CLOSE: if (!v->ocupada) DestroyWindow(hwnd); return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    default: break;
    }
    return DefWindowProcW(hwnd, id, w, l);
}
}

int mostrar_instalador(HINSTANCE instancia) {
    SetProcessDPIAware();
    INITCOMMONCONTROLSEX controles{sizeof(controles), ICC_PROGRESS_CLASS};
    InitCommonControlsEx(&controles);
    WNDCLASSW clase{};
    clase.lpfnWndProc = interfaz::mensaje;
    clase.hInstance = instancia;
    clase.hIcon = LoadIconW(instancia, MAKEINTRESOURCEW(1));
    clase.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512));
    clase.lpszClassName = interfaz::clase;
    if (!RegisterClassW(&clase)) throw Mensaje{L"No se pudo iniciar la interfaz del parche."};
    interfaz::Ventana ventana;
    ventana.dpi = GetDpiForSystem();
    constexpr DWORD estilo = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_CLIPCHILDREN;
    RECT rect{0, 0, ventana.px(710), ventana.px(446)};
    AdjustWindowRectEx(&rect, estilo, FALSE, 0);
    const HWND hwnd = CreateWindowExW(0, interfaz::clase, titulo, estilo, CW_USEDEFAULT, CW_USEDEFAULT,
        rect.right - rect.left, rect.bottom - rect.top, nullptr, nullptr, instancia, &ventana);
    if (!hwnd) throw Mensaje{L"No se pudo abrir la ventana del instalador."};
    ShowWindow(hwnd, SW_SHOWNORMAL);
    UpdateWindow(hwnd);
    MSG evento{};
    while (GetMessageW(&evento, nullptr, 0, 0) > 0) {
        if (!IsDialogMessageW(hwnd, &evento)) {
            TranslateMessage(&evento);
            DispatchMessageW(&evento);
        }
    }
    return static_cast<int>(evento.wParam);
}

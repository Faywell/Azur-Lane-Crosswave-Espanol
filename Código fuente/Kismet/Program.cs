using System.Text.Json;
using UAssetAPI;
using UAssetAPI.ExportTypes;
using UAssetAPI.Kismet.Bytecode;
using UAssetAPI.Kismet.Bytecode.Expressions;
using UAssetAPI.UnrealTypes;

if (args.Length is < 2 or > 3)
    throw new ArgumentException("Indica el recurso, el JSON de textos de Kismet y, si corresponde, el JSON de cadenas.");

var ruta = args[0];
var traducciones = JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(args[1]))
    ?? throw new InvalidDataException("Faltan las traducciones de Kismet.");
var cadenas = args.Length == 3
    ? JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(args[2]))
        ?? throw new InvalidDataException("Faltan las cadenas de Kismet.")
    : new Dictionary<string, string>();
var recurso = new UAsset(ruta, EngineVersion.VER_UE4_21);
var funciones = recurso.Exports.OfType<FunctionExport>()
    .Where(f => f.ScriptBytecode is { Length: > 0 }).ToArray();
var porIndice = recurso.Exports.Select((exportacion, indice) => (exportacion, indice))
    .Where(e => e.exportacion is FunctionExport)
    .ToDictionary(e => e.indice + 1, e => (FunctionExport)e.exportacion);
var traslados = new Dictionary<FunctionExport, Dictionary<uint, uint>>();
var coincidencias = traducciones.Keys.ToDictionary(t => t, _ => 0);
var coincidenciasCadenas = cadenas.Keys.ToDictionary(t => t, _ => 0);

foreach (var funcion in funciones)
{
    var antes = Medir(recurso, funcion);
    var contextos = antes.Nodos.Select(n => n.Codigo).OfType<EX_Context>()
        .ToDictionary(n => n, n => n.ContextExpression.GetSize(recurso));
    var finesDeSeleccion = antes.Nodos.Where(n => n.Codigo is EX_SwitchValue)
        .ToDictionary(n => (EX_SwitchValue)n.Codigo, n => n.Posicion + n.Codigo.GetSize(recurso));
    var partesDeTexto = new HashSet<KismetExpression>();
    bool cambio = false;
    foreach (var instruccion in antes.Nodos.Select(n => n.Codigo).OfType<EX_TextConst>())
    {
        var valor = instruccion.Value;
        foreach (var parte in new[] {valor.LocalizedSource, valor.LocalizedKey, valor.LocalizedNamespace,
                     valor.InvariantLiteralString, valor.LiteralString, valor.StringTableId, valor.StringTableKey})
            if (parte is not null)
                partesDeTexto.Add(parte);
        var fuente = valor.LocalizedSource;
        var texto = Texto(fuente);
        if (texto is null || !traducciones.TryGetValue(texto, out var localizado))
            continue;
        if (string.IsNullOrWhiteSpace(localizado) || localizado.Contains('\0'))
            throw new InvalidDataException("Texto de reemplazo inválido.");
        instruccion.Value.LocalizedSource = new EX_UnicodeStringConst { Value = localizado };
        coincidencias[texto]++;
        cambio = true;
    }
    foreach (var (codigo, _) in antes.Nodos)
    {
        if (partesDeTexto.Contains(codigo) || Texto(codigo) is not string origen
            || !cadenas.TryGetValue(origen, out var localizado))
            continue;
        if (string.IsNullOrWhiteSpace(localizado) || localizado.Contains('\0'))
            throw new InvalidDataException("Cadena de reemplazo inválida.");
        if (codigo is EX_StringConst ansi)
        {
            if (localizado.Any(c => c > 127))
                throw new InvalidDataException("Una cadena de bytecode no admite caracteres fuera de ASCII.");
            ansi.Value = localizado;
        }
        else if (codigo is EX_UnicodeStringConst unicode)
            unicode.Value = localizado;
        coincidenciasCadenas[origen]++;
        cambio = true;
    }
    if (!cambio)
        continue;

    if (antes.Tamano != funcion.ScriptBytecodeSize)
        throw new InvalidDataException($"El cálculo original de posiciones no coincide en {funcion.ObjectName}.");
    var despues = Medir(recurso, funcion);
    var mapa = antes.Nodos.Zip(despues.Nodos,
        (origen, destino) => (origen.Posicion, Nueva: destino.Posicion)).ToDictionary(p => p.Posicion, p => p.Nueva);
    if (antes.Nodos.Length != despues.Nodos.Length)
        throw new InvalidDataException("Cambió el número de instrucciones al sustituir texto.");
    mapa.Add(antes.Tamano, despues.Tamano);
    traslados.Add(funcion, mapa);

    uint Mover(uint posicion) => mapa.TryGetValue(posicion, out var nueva)
        ? nueva : throw new InvalidDataException($"Salto sin instrucción de destino en {funcion.ObjectName}: {posicion}.");
    foreach (var (codigo, posicion) in despues.Nodos)
    {
        switch (codigo)
        {
            case EX_Context contexto:
                if (contextos[contexto] != contexto.ContextExpression.GetSize(recurso))
                {
                    if (contexto.Offset != contextos[contexto])
                        throw new InvalidDataException("El salto relativo de contexto no apunta al final de la expresión.");
                    contexto.Offset = contexto.ContextExpression.GetSize(recurso);
                }
                break;
            case EX_Jump salto:
                salto.CodeOffset = Mover(salto.CodeOffset);
                break;
            case EX_JumpIfNot salto:
                salto.CodeOffset = Mover(salto.CodeOffset);
                break;
            case EX_PushExecutionFlow flujo:
                flujo.PushingAddress = Mover(flujo.PushingAddress);
                break;
            case EX_SkipOffsetConst salto:
                salto.Value = Mover(salto.Value);
                break;
            case EX_SwitchValue seleccion:
                if (seleccion.EndGotoOffset != finesDeSeleccion[seleccion])
                    throw new InvalidDataException("El salto de salida del selector no coincide con su límite.");
                seleccion.EndGotoOffset = posicion + seleccion.GetSize(recurso);
                for (int i = 0; i < seleccion.Cases.Length; i++)
                    seleccion.Cases[i].NextOffset = Mover(seleccion.Cases[i].NextOffset);
                break;
            case EX_Skip:
                throw new InvalidDataException("La función usa un salto relativo que requiere otra comprobación.");
        }
    }
    funcion.ScriptBytecodeSize = checked((int)despues.Tamano);
}

if (coincidencias.Values.Concat(coincidenciasCadenas.Values).Any(cantidad => cantidad == 0))
    throw new InvalidDataException("No se encontraron todas las cadenas de Kismet indicadas.");

var graficos = traslados.Keys.Where(f => f.ObjectName.ToString().StartsWith("ExecuteUbergraph_"))
    .ToDictionary(f => f.ObjectName.ToString(), f => f);
foreach (var funcion in funciones)
{
    foreach (var (codigo, _) in Medir(recurso, funcion).Nodos)
    {
        switch (codigo)
        {
            case EX_FinalFunction llamada:
                ActualizarEntrada(porIndice.GetValueOrDefault(llamada.StackNode.Index), llamada.Parameters);
                break;
            case EX_VirtualFunction llamada:
                ActualizarEntrada(graficos.GetValueOrDefault(llamada.VirtualFunctionName.ToString()), llamada.Parameters);
                break;
        }
    }
}

void ActualizarEntrada(FunctionExport? destino, KismetExpression[] parametros)
{
    if (destino is null || !graficos.ContainsKey(destino.ObjectName.ToString()))
        return;
    if (parametros is not [EX_IntConst posicion] || posicion.Value < 0
        || !traslados[destino].TryGetValue((uint)posicion.Value, out var nueva))
        throw new InvalidDataException($"Punto de entrada de Kismet inválido para {destino.ObjectName}.");
    posicion.Value = checked((int)nueva);
}

recurso.Write(ruta);
var releido = new UAsset(ruta, EngineVersion.VER_UE4_21);
var funcionesReleidas = releido.Exports.OfType<FunctionExport>()
    .Where(f => f.ScriptBytecode is { Length: > 0 }).ToArray();
foreach (var (funcion, comprobada) in funciones.Zip(funcionesReleidas))
{
    if (funcion.ObjectName.ToString() != comprobada.ObjectName.ToString()
        || recurso.SerializeJsonObject(funcion.ScriptBytecode, false)
            != releido.SerializeJsonObject(comprobada.ScriptBytecode, false))
        throw new InvalidDataException($"La relectura del código no coincide en {funcion.ObjectName}.");
}
if (funciones.Length != funcionesReleidas.Length)
    throw new InvalidDataException("Cambió el número de funciones al releer el recurso.");
Console.WriteLine($"{Path.GetFileName(ruta)}: {coincidencias.Values.Sum()} rótulos, "
                  + $"{coincidenciasCadenas.Values.Sum()} cadenas y {traslados.Count} funciones comprobados.");

static string? Texto(KismetExpression? literal) => literal switch
{
    EX_StringConst texto => texto.Value,
    EX_UnicodeStringConst texto => texto.Value,
    _ => null,
};

static (uint Tamano, (KismetExpression Codigo, uint Posicion)[] Nodos) Medir(UAsset recurso, FunctionExport funcion)
{
    uint posicion = 0;
    var nodos = new List<(KismetExpression, uint)>();
    foreach (var instruccion in funcion.ScriptBytecode)
        instruccion.Visit(recurso, ref posicion, (expresion, offset) => nodos.Add((expresion, offset)));
    return (posicion, nodos.ToArray());
}

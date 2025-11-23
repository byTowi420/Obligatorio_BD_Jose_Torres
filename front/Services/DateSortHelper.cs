using System;
using System.Globalization;

namespace FRONT_BD.Services;

/// <summary>
/// Utilidad que intenta parsear cadenas de fechas en multiples formatos/culturas
/// para obtener un <see cref="DateTime"/> comparable dentro de las tablas BI.
/// </summary>
public static class DateSortHelper
{
    private static readonly string[] KnownFormats =
    {
        "dd/MM/yyyy",
        "d/M/yyyy",
        "dd-MM-yyyy",
        "d-M-yyyy",
        "yyyy-MM-dd",
        "yyyy/MM/dd",
        "dd MMM yyyy",
        "d MMM yyyy",
        "dd MMMM yyyy",
        "d MMMM yyyy"
    };

    private static readonly CultureInfo CultureEsEs = new("es-ES");
    private static readonly CultureInfo CultureEsUy = new("es-UY");
    private static readonly CultureInfo CultureEnUs = new("en-US");
    private static readonly CultureInfo[] Cultures =
    {
        CultureEsEs,
        CultureEsUy,
        CultureInfo.InvariantCulture,
        CultureEnUs
    };

    /// <summary>
    /// Devuelve un DateTime utilitario para ordenar fechas representadas como cadenas (dd/MM/yyyy, dd MMM yyyy, etc).
    /// Si la cadena no puede parsearse, devuelve DateTime.MinValue para mantener un orden estable.
    /// </summary>
    /// <param name="raw">Cadena original tal como se muestra en la UI.</param>
    /// <returns>Fecha interpretada o <see cref="DateTime.MinValue"/> cuando no se pudo convertir.</returns>
    public static DateTime GetDateForSort(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return DateTime.MinValue;
        }

        raw = raw.Trim()
                 .Replace('\u00A0', ' ')   // nbsp
                 .Replace('\u200F', ' ')   // rtl mark
                 .Replace('\u200E', ' ');  // ltr mark

        foreach (var format in KnownFormats)
        {
            foreach (var culture in Cultures)
            {
                if (DateTime.TryParseExact(raw, format, culture, DateTimeStyles.None, out var parsed))
                {
                    return parsed;
                }
            }
        }

        foreach (var culture in Cultures)
        {
            if (DateTime.TryParse(raw, culture, DateTimeStyles.None, out var parsed))
            {
                return parsed;
            }
        }

        return DateTime.MinValue;
    }
}

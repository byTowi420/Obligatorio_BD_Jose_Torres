using System;

namespace FRONT_BD.Services;

/// <summary>
/// Matriz centralizada de permisos de navegacion. Se usa para renderizar el menu
/// y para bloquear rutas segun el rol autenticado (admin, bi o user).
/// </summary>
internal static class RolePermissions
{
    private static readonly string[] ReportRoutePrefixes =
    {
        "/reservas/carreras",
        "/reservas/rol-tipo",
        "/reservas/ratio-uso",
        "/reservas/top-turnos",
        "/salas/promedio-participantes",
        "/salas/top",
        "/salas/top-turnos",
        "/salas/edificios",
        "/sanciones/rol-tipo",
        "/sanciones/historial",
        "/participantes/top",
        "/participantes/historial-reservas"
    };

    /// <summary>Indica si el rol equivale a admin (case-insensitive).</summary>
    internal static bool IsAdmin(string? role) => string.Equals(role, "admin", StringComparison.OrdinalIgnoreCase);

    /// <summary>Indica si el rol equivale a bi (case-insensitive).</summary>
    internal static bool IsBi(string? role) => string.Equals(role, "bi", StringComparison.OrdinalIgnoreCase);

    /// <summary>Indica si el rol equivale a user (case-insensitive).</summary>
    internal static bool IsUser(string? role) => string.Equals(role, "user", StringComparison.OrdinalIgnoreCase);

    /// <summary>Los ABM completos solo estan disponibles para admin.</summary>
    internal static bool CanSeeAbm(string? role) => IsAdmin(role);

    /// <summary>Los reportes se habilitan para admin o BI.</summary>
    internal static bool CanSeeReports(string? role) => IsAdmin(role) || IsBi(role);

    /// <summary>
    /// Evalua si el rol puede acceder al menos a una de las rutas provistas.
    /// </summary>
    internal static bool CanAccessAny(string? role, params string[] routes)
    {
        foreach (var route in routes)
        {
            if (CanAccessRoute(role, route))
            {
                return true;
            }
        }

        return false;
    }

    /// <summary>
    /// Regla general de acceso a rutas basada en prefijos y rol actual.
    /// </summary>
    internal static bool CanAccessRoute(string? role, string? path)
    {
        if (string.IsNullOrWhiteSpace(path))
            return false;

        var normalizedPath = NormalizePath(path);

        if (normalizedPath == "/login" || normalizedPath == "/error")
            return true;

        if (IsAdmin(role))
            return true;

        if (normalizedPath == "/" || normalizedPath == "/home")
            return true;

        if (IsBi(role))
        {
            foreach (var prefix in ReportRoutePrefixes)
            {
                if (normalizedPath.StartsWith(prefix, StringComparison.Ordinal))
                    return true;
            }
            return false;
        }

        if (IsUser(role))
            return normalizedPath == "/" || normalizedPath == "/home";

        return false;
    }

    /// <summary>
    /// Normaliza rutas para comparaciones (agrega slash inicial, quita slash final, pasa a minusculas).
    /// </summary>
    private static string NormalizePath(string path)
    {
        var trimmed = path.Trim();
        if (!trimmed.StartsWith("/", StringComparison.Ordinal))
        {
            trimmed = "/" + trimmed;
        }

        return trimmed.Length == 1 ? "/" : trimmed.TrimEnd('/').ToLowerInvariant();
    }
}

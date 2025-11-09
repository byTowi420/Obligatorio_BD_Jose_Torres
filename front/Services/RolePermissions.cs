using System;

namespace FRONT_BD.Services;

/// <summary>
/// Matriz centralizada de permisos de navegación. Se usa tanto para dibujar el
/// menú como para evitar accesos manuales a rutas restringidas.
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

    internal static bool IsAdmin(string? role) => string.Equals(role, "admin", StringComparison.OrdinalIgnoreCase);
    internal static bool IsBi(string? role) => string.Equals(role, "bi", StringComparison.OrdinalIgnoreCase);
    internal static bool IsUser(string? role) => string.Equals(role, "user", StringComparison.OrdinalIgnoreCase);

    internal static bool CanSeeAbm(string? role) => IsAdmin(role);
    internal static bool CanSeeReports(string? role) => IsAdmin(role) || IsBi(role);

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

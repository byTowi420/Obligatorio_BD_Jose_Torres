using System;
using System.Net;
using System.Net.Http.Headers;
using Microsoft.AspNetCore.WebUtilities;

namespace FRONT_BD.Services;

/// <summary>
/// DelegatingHandler que agrega automáticamente el token actual a todas las
/// llamadas hacia el backend (header Authorization + querystring auth_token)
/// y detecta cuándo /auth/me devuelve 401 para invalidar la sesión local.
/// </summary>
public sealed class AuthTokenHandler(AuthState authState) : DelegatingHandler
{
    private readonly AuthState _authState = authState;

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
    {
        await _authState.EnsureTokenLoadedAsync();
        var token = _authState.Token;
        var hadToken = !string.IsNullOrWhiteSpace(token);

        if (hadToken)
        {
            request.Headers.Remove("Authorization");
            request.Headers.TryAddWithoutValidation("Authorization", $"Bearer {token}");

            if (request.RequestUri is not null &&
                !string.IsNullOrWhiteSpace(request.RequestUri.ToString()))
            {
                var uriString = request.RequestUri.ToString();
                var pathValue = request.RequestUri.AbsolutePath ?? string.Empty;
                if (!uriString.Contains("auth_token=")
                    && !pathValue.StartsWith("/auth/login", StringComparison.OrdinalIgnoreCase)
                    && !pathValue.StartsWith("/auth/logout", StringComparison.OrdinalIgnoreCase))
                {
                    var newUri = new Uri(QueryHelpers.AddQueryString(uriString, "auth_token", token!));
                    request.RequestUri = newUri;
                }
            }
        }
        else
        {
            request.Headers.Remove("Authorization");
        }

        var response = await base.SendAsync(request, cancellationToken);

        var requestedPath = request.RequestUri?.AbsolutePath ?? "";
        if (response.StatusCode == HttpStatusCode.Unauthorized
            && hadToken
            && requestedPath.Equals("/auth/me", StringComparison.OrdinalIgnoreCase))
        {
            _authState.MarkUnauthorized();
        }


        return response;
    }
}


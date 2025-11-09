Infraestructura

front/Program.cs (lines 1-132) levanta el host y arma el HttpClient “backend”: resuelve la URL desde Backend:BaseUrl (o http://localhost:5000), normaliza 127.0.0.1 → localhost, y crea un SocketsHttpHandler que intenta conectar primero a loopback IPv4/IPv6 antes de caer en DNS. También registra CookieContainer, AuthState y AuthTokenHandler, de modo que todo tráfico hacia el backend reutiliza cookies + token en cabecera y querystring.
front/Services/AuthState.cs (lines 1-294) es el cerebro de autenticación. Guarda token/rol/correo en localStorage, replica el token en la cookie AUTH_TOKEN, expone eventos para que los layouts reaccionen y encapsula /auth/login, /auth/me y /auth/logout. Cuando el backend responde 401, marca la sesión como inválida y borra credenciales.
front/Services/AuthTokenHandler.cs (lines 1-43) es un delegating handler que agrega Authorization: Bearer y, para llamadas no-GET fuera de /auth, también “inyecta” auth_token como querystring (para endpoints que dependen de él). Si /auth/me devuelve 401, fuerza logout.
front/Services/RolePermissions.cs (lines 1-73) centraliza la matriz de permisos: admin ve todo; bi sólo /home y rutas de reportes; user sólo /home. El menú, el layout y los redireccionamientos usan estas helpers.
front/Services/DateSortHelper.cs (lines 1-58) ofrece parsing tolerante para columnas de fecha en los reportes; muchas tablas ordenan con este helper.
front/Components/Shared/SortableTh.razor (lines 1-24) encapsula el header “clickeable” de las tablas (muestra icono asc/desc y actualiza un SortState compartido).
Shell y navegación

front/Components/App.razor (lines 1-18) define el HTML host, carga estilos y delega todo a <Routes />.
front/Components/Routes.razor (lines 1-6) usa el router estándar de Blazor y define Layout.MainLayout como layout por omisión; FocusOnNavigate se posiciona en el h1 después de cada navegación.
front/Components/Layout/LoginLayout.razor (lines 1-7) es el contenedor minimalista para /login (card centrada).
front/Components/Layout/MainLayout.razor (lines 1-146) controla la sesión del lado UI: espera a AuthState.InitializeAsync, registra handlers para AuthenticationStateChanged y NavigationManager.LocationChanged, valida cada ruta con RolePermissions y fuerza redirección a /login si la sesión desaparece. El botón “Cerrar sesión” llama Auth.LogoutAsync y limpia estado.
front/Components/Layout/NavMenu.razor dibuja el sidebar. Tiene grupos expandibles (Reservas, Salas, Participantes, Sanciones, Reportes rápidos) y decide qué mostrar con CanAccess(route) que consulta RolePermissions. La URL activa queda resaltada y la estructura de submenús coincide con las páginas Razor de cada módulo.
Páginas clave / flujo de negocio
(todas usan el HttpClient “backend” ya configurado, consumen los endpoints homónimos del backend y reutilizan SortableTh para ordenar tablas)

front/Components/Pages/Login.razor muestra el formulario de acceso, delega en AuthState.LoginAsync y, si el usuario ya estaba autenticado, lo envía directo a /.
front/Components/Pages/Home.razor es el “portal” del usuario común: carga edificios y turnos, filtra por fecha/slot, muestra disponibilidad, crea reservas (POST /home/reservas), agrega/quita participantes y permite cancelar o darse de baja respetando reglas del backend (estado, anfitrión, restricciones de sala). También marca al usuario si está sancionado.
front/Components/Pages/ReservasABM.razor es la vista admin de reservas: filtros, paginación, ordenamiento y CRUD completo (crear, editar, cancelar, añadir/quitar participantes, actualizar asistencia). Sin permisos de admin, el menú no expone esta ruta.
front/Components/Pages/SalasABM.razor y SalasEdificios.razor cubren la gestión de salas y el listado de edificios disponibles.
front/Components/Pages/ParticipantesABM.razor permite buscar, crear, modificar y eliminar participantes (con información sobre sanciones activas y compatibilidad de sala).
front/Components/Pages/SancionesABM.razor maneja el alta/baja/edición de sanciones; SancionesHistorial.razor y SancionesRolTipo.razor son reportes para BI.
Reportes de reservas: ReservasCarreras.razor (reservas por carrera/facultad), ReservasRolTipo.razor (asistencias por rol/tipo), ReservasRatioUso.razor (reservas efectivas vs canceladas), TopTurnos.razor (turnos más demandados) y TopTurnosSalas.razor (turnos favoritos por sala).
Reportes de salas: SalasTop.razor (ranking), PromPartSala.razor (promedio de participantes) y SalasEdificios.razor (porcentaje de ocupación por edificio).
Reportes de participantes: ParticipantesTop.razor (asistentes frecuentes) y HistParticipantes.razor (historial detallado, con filtros por CI/nombre/fecha).
front/Components/Pages/SancionesRolTipo.razor, ParticipantesTop.razor, etc., siguen la misma plantilla: formulario de filtros → llamada con QueryHelpers.AddQueryString → tabla ordenable y botones para exportar/limpiar filtros.
front/Components/Pages/ReservasRatioUso.razor y otros dashboards manejan unit conversion/porcentajes y colorean filas según situación (por ejemplo, 100% uso vs baja).
front/Components/Pages/Error.razor es la página genérica de notificación usada por el middleware UseExceptionHandler.
Menú y accesos

El sidebar (NavMenu.razor) consulta RolePermissions para decidir qué secciones ver:
Admin ve todas las opciones (ABM + reportes).
BI ve Home y los reportes marcados en ReportRoutePrefixes.
User sólo ve Home.
El layout también evita que un usuario navegue escribiendo manualmente la URL; si no tiene permiso, lo devuelve a /.
AuthState mantiene sincronizado el token en cookie + localStorage, de modo que los reloads del navegador conservan la sesión sin pedir login, y si el backend invalida la cookie (por IP o tiempo), el siguiente /auth/me notifica al layout para redirigir a /login.
IP / conectividad

Program.cs (lines 17-110) se encarga de que el front hable con el backend aunque se acceda usando localhost, 127.0.0.1, IPv4 o IPv6. ResolveBackendBaseUri convierte 127.0.0.1 a localhost; ConnectWithLoopbackPreferenceAsync intenta conectarse primero a 127.0.0.1, luego : (line 1), y recién después usa resolución DNS. Esta lógica evita errores cuando el backend está publicado sólo en loopback IPv4 o IPv6.
Las cookies de autenticación se guardan contra esa base URI, así que el dominio debe coincidir (motivo por el cual se normaliza la IP).
Con esto tenés una vista completa del front: qué archivo hace qué, cómo se maneja el login, cómo se construye el menú, qué permisos gobiernan cada ruta y cómo se resuelve la comunicación con el backend usando IP/loopback amigable.
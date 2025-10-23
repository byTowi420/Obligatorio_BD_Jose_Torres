using FRONT_BD.Components;
using FRONT_BD.Services;

var builder = WebApplication.CreateBuilder(args);

// REGISTRA HttpClient al backend (NUEVO)
builder.Services.AddScoped<AuthState>();
builder.Services.AddTransient<AuthTokenHandler>();
builder.Services.AddHttpClient("backend", client =>
{
    client.BaseAddress = new System.Uri(
        builder.Configuration["Backend:BaseUrl"] ?? "http://127.0.0.1:5000"
    );
}).AddHttpMessageHandler<AuthTokenHandler>();

// Add services to the container.
builder.Services.AddRazorComponents()
    .AddInteractiveServerComponents();

var app = builder.Build();

// Configure the HTTP request pipeline.
if (!app.Environment.IsDevelopment())
{
    app.UseExceptionHandler("/Error", createScopeForErrors: true);
    app.UseHsts();
}

app.UseHttpsRedirection();
app.UseStaticFiles();
app.UseAntiforgery();

app.MapRazorComponents<App>()
    .AddInteractiveServerRenderMode();

app.Run();


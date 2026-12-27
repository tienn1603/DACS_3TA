using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.FileProviders;
using Microsoft.IdentityModel.Tokens;
using Microsoft.OpenApi.Models;
using System.Text;
using web_DACS.Data;
using web_DACS.Hubs;
using web_DACS.Models;
using web_DACS.Repositories.Implementations;
using web_DACS.Repositories.Interfaces;
using web_DACS.Services.Implementations;
using web_DACS.Services.Interfaces;

var builder = WebApplication.CreateBuilder(args);

var connectionString = builder.Configuration.GetConnectionString("DefaultConnection")
    ?? throw new InvalidOperationException("Connection string 'DefaultConnection' not found.");

builder.Services.AddDbContext<ApplicationDbContext>(options =>
    options.UseSqlServer(connectionString));

builder.Services.AddIdentity<ApplicationUser, IdentityRole>()
    .AddEntityFrameworkStores<ApplicationDbContext>()
    .AddDefaultTokenProviders();

var jwtSettings = builder.Configuration.GetSection("Jwt");
var jwtKey = jwtSettings["Key"] ?? throw new InvalidOperationException("JWT key is missing.");
var signingKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(jwtKey));

builder.Services.AddAuthentication(options =>
{
    options.DefaultAuthenticateScheme = JwtBearerDefaults.AuthenticationScheme;
    options.DefaultChallengeScheme = JwtBearerDefaults.AuthenticationScheme;
    options.DefaultScheme = JwtBearerDefaults.AuthenticationScheme;
})
.AddJwtBearer(options =>
{
    options.TokenValidationParameters = new TokenValidationParameters
    {
        ValidateIssuer = true,
        ValidateAudience = true,
        ValidateLifetime = true,
        ValidateIssuerSigningKey = true,
        ValidIssuer = jwtSettings["Issuer"],
        ValidAudience = jwtSettings["Audience"],
        IssuerSigningKey = signingKey,
        ClockSkew = TimeSpan.Zero
    };
});

// ── Repository Layer ──────────────────────────────────────────
builder.Services.AddScoped<IBanAnRepository, BanAnRepository>();
builder.Services.AddScoped<IDatBanRepository, DatBanRepository>();
builder.Services.AddScoped<IMonAnRepository, MonAnRepository>();
builder.Services.AddScoped<IChiTietDatMonRepository, ChiTietDatMonRepository>();
builder.Services.AddScoped<IDanhGiaRepository, DanhGiaRepository>();

// ── Background Services ───────────────────────────────────────
builder.Services.AddHostedService<BookingWorker>();

// ── Service Layer (N-Tier) ───────────────────────────────────
builder.Services.AddScoped<IMonAnService, MonAnService>();
builder.Services.AddScoped<IDatBanService, DatBanService>();
builder.Services.AddScoped<IBanAnService, BanAnService>();
builder.Services.AddScoped<IAccountService, AccountService>();
builder.Services.AddScoped<IRecommendationService, RecommendationService>();
builder.Services.AddScoped<ReviewSentimentService>();

var recBaseUrl = builder.Configuration["RecommendationApi:BaseUrl"] ?? "http://127.0.0.1:8000";
var recTimeout = builder.Configuration.GetValue<int?>("RecommendationApi:TimeoutSeconds") ?? 25;
builder.Services.AddHttpClient("RecommendationApi", client =>
{
      client.BaseAddress = new Uri(recBaseUrl);
      client.Timeout = TimeSpan.FromSeconds(recTimeout);
  });

var sentimentBaseUrl = builder.Configuration["ReviewSentimentApi:BaseUrl"] ?? "http://127.0.0.1:8001";
builder.Services.AddHttpClient("ReviewSentimentApi", client =>
{
    client.BaseAddress = new Uri(sentimentBaseUrl);
    client.Timeout = TimeSpan.FromSeconds(30);
});
builder.Services.AddControllers();
builder.Services.AddSignalR();
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen(options =>
{
    options.SwaggerDoc("v1", new OpenApiInfo
    {
        Title = "web_DACS API",
        Version = "v1"
    });

    var jwtSecurityScheme = new OpenApiSecurityScheme
    {
        BearerFormat = "JWT",
        Name = "Authorization",
        In = ParameterLocation.Header,
        Type = SecuritySchemeType.Http,
        Scheme = "bearer",
        Description = "Nhap JWT token theo dang: Bearer {token}",
        Reference = new OpenApiReference
        {
            Type = ReferenceType.SecurityScheme,
            Id = JwtBearerDefaults.AuthenticationScheme
        }
    };

    options.AddSecurityDefinition(JwtBearerDefaults.AuthenticationScheme, jwtSecurityScheme);
    options.AddSecurityRequirement(new OpenApiSecurityRequirement
    {
        { jwtSecurityScheme, Array.Empty<string>() }
    });
});

builder.Services.AddCors(options =>
{
    options.AddPolicy("AllowAll", policy =>
    {
        policy.SetIsOriginAllowed(_ => true)   // cho phép Live Server (127.0.0.1:5501) và localhost:5188
              .AllowAnyMethod()
              .AllowAnyHeader()
              .AllowCredentials();              // bắt buộc cho SignalR negotiate
    });
});

var app = builder.Build();
app.UseCors("AllowAll");
if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI();
}

// HTTPS redirection must come BEFORE static files so that /frontend/... URLs
// are not intercepted and redirected before the static file middleware runs.
//app.UseHttpsRedirection();

app.UseStaticFiles(new StaticFileOptions
{
    FileProvider = new PhysicalFileProvider(
        Path.Combine(builder.Environment.ContentRootPath, "frontend")),
    RequestPath = "/frontend",
    OnPrepareResponse = ctx =>
    {
        ctx.Context.Response.Headers["Cache-Control"] = "no-cache, no-store, must-revalidate";
        ctx.Context.Response.Headers["Pragma"] = "no-cache";
        ctx.Context.Response.Headers["Expires"] = "0";
    }
});



app.UseAuthentication();
app.UseAuthorization();

await DbInitializer.SeedRolesAndAdminAsync(app.Services);

app.MapGet("/", () => Results.Redirect("/swagger/index.html"));
app.MapControllers();
app.MapHub<TableHub>("/hubs/table");   // SignalR endpoint

app.Run();

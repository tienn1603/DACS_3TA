using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using web_DACS.Services.Implementations;
using web_DACS.Services.Interfaces;

namespace web_DACS.Controllers.Api;

[Route("api/[controller]")]
[ApiController]
[Authorize(Roles = "Admin")]
public class ModelController : ControllerBase
{
    private readonly IHttpClientFactory _httpFactory;
    private readonly ReviewSentimentService _sentimentService;

    public ModelController(IHttpClientFactory httpFactory, ReviewSentimentService sentimentService)
    {
        _httpFactory = httpFactory;
        _sentimentService = sentimentService;
    }

    [HttpGet("status")]
    public async Task<IActionResult> GetStatus([FromQuery] int topK = 6)
    {
        var (serviceOnline, device, bestEpoch) = await CheckSentimentServiceAsync();
        var items = await _sentimentService.GetTopDishesAsync(Math.Clamp(topK, 1, 20));
        var usingPhobert = serviceOnline && ModelStateStore.UsePhobert;

        return Ok(new
        {
            status = true,
            message = "Lấy trạng thái mô hình AI thành công.",
            data = new
            {
                modelName = "VoVanPhuc/sup-SimCSE-VietNamese-phobert-base",
                device,
                bestEpoch,
                serviceOnline,
                usePhobert = ModelStateStore.UsePhobert,
                usingPhobert,
                mode = usingPhobert ? "PhoBERT" : "Du phong so sao",
                metrics = ModelStateStore.TestMetrics,
                totalReviews = items.Count > 0 ? items.Sum(x => x.SoReview) : 0,
                items
            }
        });
    }

    [HttpPost("toggle")]
    public IActionResult Toggle()
    {
        ModelStateStore.UsePhobert = !ModelStateStore.UsePhobert;
        return Ok(new
        {
            status = true,
            message = ModelStateStore.UsePhobert
                ? "Đã bật chế độ gợi ý bằng PhoBERT."
                : "Đã chuyển sang chế độ dự phòng theo số sao.",
            data = new { usePhobert = ModelStateStore.UsePhobert }
        });
    }

    private async Task<(bool Online, string Device, int? BestEpoch)> CheckSentimentServiceAsync()
    {
        try
        {
            var client = _httpFactory.CreateClient("ReviewSentimentApi");
            using var resp = await client.GetAsync("/health");
            if (!resp.IsSuccessStatusCode) return (false, "offline", null);

            var payload = await resp.Content.ReadFromJsonAsync<HealthResponse>();
            var device = payload?.Device ?? "unknown";
            return (payload?.Status == "ok", device, payload?.BestEpoch);
        }
        catch
        {
            return (false, "offline", null);
        }
    }

    private class HealthResponse
    {
        public string? Status { get; set; }
        public string? Device { get; set; }
        public int? BestEpoch { get; set; }
    }
}

public static class ModelStateStore
{
    public static bool UsePhobert { get; set; } = true;

    public static readonly object TestMetrics = new
    {
        acc = 0.9488,
        auc = 0.9633,
        recall = 0.9729,
        ba = 0.9227,
        baVal = 0.9164
    };
}

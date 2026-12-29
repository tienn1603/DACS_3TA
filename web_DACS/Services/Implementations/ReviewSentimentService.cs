using Microsoft.EntityFrameworkCore;
using System.Net.Http.Json;
using web_DACS.Controllers.Api;
using web_DACS.Data;
using web_DACS.Services.Interfaces;

namespace web_DACS.Services.Implementations;

public class ReviewSentimentService
{
    private readonly ApplicationDbContext _context;
    private readonly IHttpClientFactory _httpFactory;
    private readonly ILogger<ReviewSentimentService> _logger;

    public ReviewSentimentService(
        ApplicationDbContext context,
        IHttpClientFactory httpFactory,
        ILogger<ReviewSentimentService> logger)
    {
        _context = context;
        _httpFactory = httpFactory;
        _logger = logger;
    }

    /// <summary>
    /// Chấm điểm uy tín món ăn từ review của khách bằng PhoBERT (PhoBERT -> P(tích cực) -> điểm món).
    /// Trả danh sách món có điểm cao nhất, kèm số review và điểm cảm xúc trung bình.
    /// </summary>
    public async Task<List<SentimentDishDto>> GetTopDishesAsync(int topK = 5)
    {
        topK = Math.Clamp(topK, 1, 20);

        var reviews = await _context.DanhGias
            .Where(d => !string.IsNullOrWhiteSpace(d.NoiDung))
            .Select(d => new { d.DatBanId, d.NoiDung, d.SoSao })
            .ToListAsync();

        if (reviews.Count == 0) return new List<SentimentDishDto>();

        // Lấy món ăn của các booking có đánh giá
        var bookingIds = reviews.Select(r => r.DatBanId).Distinct().ToList();
        var dishLinks = await _context.ChiTietDatMons
            .Where(ct => bookingIds.Contains(ct.DatBanId))
            .Select(ct => new { ct.DatBanId, ct.MonAnId })
            .ToListAsync();

        var byBooking = dishLinks
            .GroupBy(x => x.DatBanId)
            .ToDictionary(g => g.Key, g => g.Select(x => x.MonAnId).Distinct().ToList());

        var items = new List<ScoreRequestItem>();
        foreach (var r in reviews)
        {
            if (!byBooking.TryGetValue(r.DatBanId, out var ids)) continue;
            foreach (var id in ids)
                items.Add(new ScoreRequestItem { MonAnId = id, NoiDung = r.NoiDung!, SoSao = r.SoSao });
        }
        if (items.Count == 0) return new List<SentimentDishDto>();

        if (!ModelStateStore.UsePhobert)
            return await FallbackByStarAsync(items, topK);

        List<ScoreResultItem> scores;
        var client = _httpFactory.CreateClient("ReviewSentimentApi");
        try
        {
            var resp = await client.PostAsJsonAsync("/score-reviews", new ScoreRequest { Reviews = items });
            if (!resp.IsSuccessStatusCode)
            {
                var errBody = await resp.Content.ReadAsStringAsync();
                _logger.LogWarning("PhoBERT review service tra {Status}: {Body}", resp.StatusCode, errBody);
                return await FallbackByStarAsync(items, topK);
            }
            var payload = await resp.Content.ReadFromJsonAsync<ScoreResponse>();
            scores = payload?.Results ?? new List<ScoreResultItem>();
        }
        catch (Exception ex)
        {
            _logger.LogWarning(ex, "Khong goi duoc PhoBERT review service, dung fallback so sao.");
            return await FallbackByStarAsync(items, topK);
        }

        if (scores.Count == 0) return await FallbackByStarAsync(items, topK);

        var grouped = scores.GroupBy(s => s.MonAnId).Select(g => new
        {
            MonAnId = g.Key,
            Diem = g.Average(x => x.Diem),
            PTichCuc = g.Average(x => x.PTichCuc),
            SoReview = g.Count()
        }).OrderByDescending(x => x.Diem).Take(topK).ToList();

        var dishIds = grouped.Select(x => x.MonAnId).ToList();
        var dishes = await _context.MonAns.Where(m => dishIds.Contains(m.Id)).ToDictionaryAsync(m => m.Id);

        return grouped
            .Where(x => dishes.ContainsKey(x.MonAnId))
            .Select(x => new SentimentDishDto
            {
                Id = x.MonAnId,
                TenMon = dishes[x.MonAnId].TenMon,
                MoTa = dishes[x.MonAnId].MoTa,
                Gia = dishes[x.MonAnId].Gia,
                HinhAnh = dishes[x.MonAnId].HinhAnh,
                Loai = dishes[x.MonAnId].Loai,
                Diem = Math.Round(x.Diem, 4),
                PTichCuc = Math.Round(x.PTichCuc, 4),
                SoReview = x.SoReview,
                LyDo = $"Được {x.SoReview} lượt đánh giá tích cực ({x.PTichCuc:P0})"
            }).ToList();
    }

    private async Task<List<SentimentDishDto>> FallbackByStarAsync(List<ScoreRequestItem> items, int topK)
    {
        var grouped = items.GroupBy(x => x.MonAnId).Select(g => new
        {
            MonAnId = g.Key,
            Diem = g.Average(x => x.SoSao / 5.0),
            SoReview = g.Count()
        }).OrderByDescending(x => x.Diem).Take(topK).ToList();

        var dishes = await _context.MonAns
            .Where(m => grouped.Select(x => x.MonAnId).Contains(m.Id))
            .ToDictionaryAsync(m => m.Id);

        return grouped.Where(x => dishes.ContainsKey(x.MonAnId)).Select(x => new SentimentDishDto
        {
            Id = x.MonAnId,
            TenMon = dishes[x.MonAnId].TenMon,
            MoTa = dishes[x.MonAnId].MoTa,
            Gia = dishes[x.MonAnId].Gia,
            HinhAnh = dishes[x.MonAnId].HinhAnh,
            Loai = dishes[x.MonAnId].Loai,
            Diem = Math.Round(x.Diem, 4),
            PTichCuc = Math.Round(x.Diem, 4),
            SoReview = x.SoReview,
            LyDo = "Dự phòng theo số sao (PhoBERT chưa khả dụng)"
        }).ToList();
    }

    private class ScoreRequest { public List<ScoreRequestItem> Reviews { get; set; } = new(); }
    private class ScoreRequestItem { public int MonAnId { get; set; } public string NoiDung { get; set; } = ""; public int SoSao { get; set; } }
    private class ScoreResponse { public List<ScoreResultItem> Results { get; set; } = new(); }
    private class ScoreResultItem { public int MonAnId { get; set; } public double PTichCuc { get; set; } public double Diem { get; set; } }
}

public class SentimentDishDto
{
    public int Id { get; set; }
    public string TenMon { get; set; } = string.Empty;
    public string? MoTa { get; set; }
    public decimal Gia { get; set; }
    public string? HinhAnh { get; set; }
    public string? Loai { get; set; }
    public double Diem { get; set; }
    public double PTichCuc { get; set; }
    public int SoReview { get; set; }
    public string LyDo { get; set; } = string.Empty;
}

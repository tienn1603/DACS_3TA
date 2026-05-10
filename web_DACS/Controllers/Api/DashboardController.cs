using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using web_DACS.Models;
using web_DACS.Repositories.Interfaces;

namespace web_DACS.Controllers.Api;

public class BookingSummaryDto
{
    public int Id { get; set; }
    public string TenKhachHang { get; set; } = "";
    public string SoDienThoai { get; set; } = "";
    public DateTime NgayDat { get; set; }
    public DateTime GioDenDuyKien { get; set; }
    public int TrangThai { get; set; }
    public decimal? TongTien { get; set; }
    public string? BanSo { get; set; }
}

public class TopDishDto
{
    public int MonAnId { get; set; }
    public string TenMonAn { get; set; } = "";
    public int SoLanDat { get; set; }
    public decimal DoanhThu { get; set; }
}

public class RevenueDayDto
{
    public string Date { get; set; } = "";
    public string Label { get; set; } = "";
    public decimal Revenue { get; set; }
    public int Bookings { get; set; }
}

public class StatusCountDto
{
    public string Label { get; set; } = "";
    public int Value { get; set; }
    public string Color { get; set; } = "";
}

[Route("api/[controller]")]
[ApiController]
[Authorize(Roles = "Admin")]
public class DashboardController : ControllerBase
{
    private readonly IBanAnRepository _banAnRepo;
    private readonly IDatBanRepository _datBanRepo;
    private readonly IDanhGiaRepository _danhGiaRepo;
    private readonly IMonAnRepository _monAnRepo;

    public DashboardController(
        IBanAnRepository banAnRepo,
        IDatBanRepository datBanRepo,
        IDanhGiaRepository danhGiaRepo,
        IMonAnRepository monAnRepo)
    {
        _banAnRepo = banAnRepo;
        _datBanRepo = datBanRepo;
        _danhGiaRepo = danhGiaRepo;
        _monAnRepo = monAnRepo;
    }

    [HttpGet("stats")]
    public async Task<IActionResult> GetStats()
    {
        var tables = (await _banAnRepo.GetAllAsync()).ToList();
        var allBookings = (await _datBanRepo.GetAllAsync()).ToList();
        var danhGias = (await _danhGiaRepo.GetAllAsync()).ToList();
        var monAns = (await _monAnRepo.GetAllAsync()).ToList();

        var now = DateTime.Now;
        var today = now.Date;
        var weekStart = today.AddDays(-(int)today.DayOfWeek);
        var monthStart = new DateTime(today.Year, today.Month, 1);

        var tablesAvailable = tables.Count(t => t.TrangThai == 0);
        var tablesOccupied = tables.Count(t => t.TrangThai == 1);
        var tablesReserved = tables.Count(t => t.TrangThai == 2);

        var pendingBookings = allBookings.Count(b => b.TrangThai == 0);
        var completedBookings = allBookings.Count(b => b.TrangThai == 4);
        var cancelledBookings = allBookings.Count(b => b.TrangThai == -1);
        var confirmedBookings = allBookings.Count(b => b.TrangThai == 1);

        var bookingsToday = allBookings.Count(b => b.NgayDat.Date == today);
        var bookingsThisWeek = allBookings.Count(b => b.NgayDat.Date >= weekStart);
        var bookingsThisMonth = allBookings.Count(b => b.NgayDat.Date >= monthStart);

        var revenueToday = allBookings
            .Where(b => b.TrangThai == 4 && b.NgayDat.Date == today && b.TongTien.HasValue)
            .Sum(b => b.TongTien!.Value);
        var revenueThisMonth = allBookings
            .Where(b => b.TrangThai == 4 && b.NgayDat.Date >= monthStart && b.TongTien.HasValue)
            .Sum(b => b.TongTien!.Value);
        var revenueAllTime = allBookings
            .Where(b => b.TrangThai == 4 && b.TongTien.HasValue)
            .Sum(b => b.TongTien!.Value);

        var avgRating = danhGias.Any()
            ? Math.Round(danhGias.Average(d => d.SoSao), 1)
            : 0;

        return Ok(new
        {
            tables = new
            {
                total = tables.Count,
                available = tablesAvailable,
                occupied = tablesOccupied,
                reserved = tablesReserved
            },
            bookings = new
            {
                total = allBookings.Count,
                pending = pendingBookings,
                confirmed = confirmedBookings,
                completed = completedBookings,
                cancelled = cancelledBookings,
                today = bookingsToday,
                thisWeek = bookingsThisWeek,
                thisMonth = bookingsThisMonth
            },
            revenue = new
            {
                today = revenueToday,
                thisMonth = revenueThisMonth,
                allTime = revenueAllTime
            },
            food = new
            {
                total = monAns.Count(),
                avgRating,
                totalReviews = danhGias.Count
            }
        });
    }

    [HttpGet("revenue-by-day")]
    public async Task<IActionResult> GetRevenueByDay([FromQuery] int days = 7)
    {
        var allBookings = (await _datBanRepo.GetAllAsync())
            .Where(b => b.TrangThai == 4 && b.TongTien.HasValue)
            .ToList();

        var startDate = DateTime.Now.Date.AddDays(-(days - 1));
        var result = new List<RevenueDayDto>();

        for (var date = startDate; date <= DateTime.Now.Date; date = date.AddDays(1))
        {
            var dayRevenue = allBookings
                .Where(b => b.NgayDat.Date == date)
                .Sum(b => b.TongTien!.Value);

            var dayBookings = allBookings
                .Count(b => b.NgayDat.Date == date);

            result.Add(new RevenueDayDto
            {
                Date = date.ToString("yyyy-MM-dd"),
                Label = date.ToString("dd/MM"),
                Revenue = dayRevenue,
                Bookings = dayBookings
            });
        }

        return Ok(result);
    }

    [HttpGet("bookings-by-status")]
    public async Task<IActionResult> GetBookingsByStatus()
    {
        var allBookings = (await _datBanRepo.GetAllAsync()).ToList();

        var result = new List<StatusCountDto>
        {
            new() { Label = "Chờ xác nhận", Value = allBookings.Count(b => b.TrangThai == 0), Color = "#2aab8a" },
            new() { Label = "Đang dùng",    Value = allBookings.Count(b => b.TrangThai == 1), Color = "#2ecc8a" },
            new() { Label = "Đã xác nhận",  Value = allBookings.Count(b => b.TrangThai == 2), Color = "#f5a623" },
            new() { Label = "Hoàn thành",    Value = allBookings.Count(b => b.TrangThai == 4), Color = "#1a7a8a" },
            new() { Label = "Đã hủy",        Value = allBookings.Count(b => b.TrangThai == -1), Color = "#e05c5c" },
            new() { Label = "Hết hạn",       Value = allBookings.Count(b => b.TrangThai == 3), Color = "rgba(200,234,237,0.3)" },
        };

        return Ok(result);
    }

    [HttpGet("top-dishes")]
    public async Task<IActionResult> GetTopDishes([FromQuery] int top = 5)
    {
        var allBookings = await _datBanRepo.GetAllAsync();

        var dishStats = allBookings
            .SelectMany(b => b.ChiTietDatMons ?? Enumerable.Empty<ChiTietDatMon>())
            .GroupBy(ct => ct.MonAnId)
            .Select(g =>
            {
                var first = g.First();
                return new TopDishDto
                {
                    MonAnId = g.Key,
                    TenMonAn = first.MonAn?.TenMon ?? "?",
                    SoLanDat = g.Sum(ct => ct.SoLuong),
                    DoanhThu = g.Sum(ct => ct.SoLuong * (ct.MonAn?.Gia ?? 0))
                };
            })
            .OrderByDescending(x => x.SoLanDat)
            .Take(top)
            .ToList();

        return Ok(dishStats);
    }

    [HttpGet("recent-bookings")]
    public async Task<IActionResult> GetRecentBookings([FromQuery] int limit = 8)
    {
        var bookings = (await _datBanRepo.GetAllAsync())
            .OrderByDescending(b => b.NgayDat)
            .Take(limit)
            .Select(b => new BookingSummaryDto
            {
                Id = b.Id,
                TenKhachHang = b.TenKhachHang,
                SoDienThoai = b.SoDienThoai,
                NgayDat = b.NgayDat,
                GioDenDuyKien = b.GioDenDuyKien,
                TrangThai = b.TrangThai,
                TongTien = b.TongTien,
                BanSo = b.BanAn?.SoBan
            })
            .ToList();

        return Ok(bookings);
    }
}

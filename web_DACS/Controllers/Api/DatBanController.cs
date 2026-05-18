using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Mvc;
using System.Security.Claims;
using web_DACS.DTOs;
using web_DACS.Models;
using web_DACS.Services.Interfaces;

namespace web_DACS.Controllers.Api
{
    // ── Nested DTOs ────────────────────────────────────────────
    public class ChiTietDto
    {
        public int Id { get; set; }
        public int MonAnId { get; set; }
        public int SoLuong { get; set; }
        public string? TenMon { get; set; }
        public decimal? Gia { get; set; }
        public string? HinhAnh { get; set; }
    }

    public class DanhGiaDto
    {
        public int SoSao { get; set; }
        public string? NoiDung { get; set; }
    }

    // DTO cho API trả về lịch sử đặt bàn
    // (DatBan.BanAn bị [JsonIgnore] nên phải map tường minh)
    public class BookingHistoryDto
    {
        public int Id { get; set; }
        public string TenKhachHang { get; set; } = "";
        public string SoDienThoai { get; set; } = "";
        public DateTime NgayDat { get; set; }
        public DateTime GioDenDuyKien { get; set; }
        public int TrangThai { get; set; }
        public decimal? TongTien { get; set; }
        public int BanAnId { get; set; }
        public string? BanSo { get; set; }
        public List<ChiTietDto> ChiTietDatMons { get; set; } = new();
        public List<DanhGiaDto> DanhGias { get; set; } = new();
    }

    [Route("api/[controller]")]
    [ApiController]
    [Authorize(Roles = "Admin,User")]
    public class DatBanController : ControllerBase
    {
        private readonly IDatBanService _datBanService;
        private readonly UserManager<ApplicationUser> _userManager;

        public DatBanController(IDatBanService datBanService, UserManager<ApplicationUser> userManager)
        {
            _datBanService = datBanService;
            _userManager = userManager;
        }

        [HttpGet]
        [Authorize(Roles = "Admin")]
        public async Task<IActionResult> GetIndex()
        {
            var result = await _datBanService.GetAllAsync();
            if (!result.Status)
                return result;

            var raw = result.Data as IEnumerable<object>;
            var dtoList = (raw ?? Enumerable.Empty<object>())
                .OfType<DatBan>()
                .Select(b => new BookingHistoryDto
                {
                    Id = b.Id,
                    TenKhachHang = b.TenKhachHang,
                    SoDienThoai = b.SoDienThoai,
                    NgayDat = b.NgayDat,
                    GioDenDuyKien = b.GioDenDuyKien,
                    TrangThai = b.TrangThai,
                    TongTien = b.TongTien,
                    BanAnId = b.BanAnId,
                    BanSo = b.BanAn?.SoBan,
                    ChiTietDatMons = b.ChiTietDatMons?.Select(ct => new ChiTietDto
                    {
                        Id = ct.Id,
                        MonAnId = ct.MonAnId,
                        SoLuong = ct.SoLuong,
                        TenMon = ct.MonAn?.TenMon,
                        Gia = ct.MonAn?.Gia,
                        HinhAnh = ct.MonAn?.HinhAnh,
                    }).ToList() ?? new List<ChiTietDto>(),
                    DanhGias = b.DanhGias?.Select(dg => new DanhGiaDto
                    {
                        SoSao = dg.SoSao,
                        NoiDung = dg.NoiDung,
                    }).ToList() ?? new List<DanhGiaDto>(),
                })
                .ToList();

            return ApiResponse.Ok("Lấy danh sách thành công.", dtoList);
        }

        [HttpPost("Create")]
        [Authorize(Roles = "Admin,User")]
        public async Task<IActionResult> Create([FromBody] BookingRequest request)
        {
            var user = await _userManager.GetUserAsync(User);
            if (user == null) return Unauthorized(ApiResponse.Fail("Người dùng không hợp lệ."));

            var cartItems = request.CartItems?
                .Select(i => (i.Id, i.Qty < 1 ? 1 : i.Qty))
                .ToList() ?? new List<(int, int)>();

            var result = await _datBanService.CreateAsync(
                request.TenKhachHang,
                request.SoDienThoai,
                request.GioDenDuyKien,
                request.BanAnId,
                user.Id,
                user.IsBlocked,
                cartItems);

            if (!result.Status)
            {
                if (user.IsBlocked)
                    return StatusCode(403, result);
                return result;
            }

            return result;
        }

        [HttpPost("ConfirmPayment/{id}")]
        [Authorize(Roles = "Admin")]
        public async Task<IActionResult> ConfirmPayment(int id)
        {
            var result = await _datBanService.ConfirmPaymentAsync(id);
            if (!result.Status) return result;
            return result;
        }

        [HttpPost("ConfirmBooking/{id}")]
        [Authorize(Roles = "Admin")]
        public async Task<IActionResult> ConfirmBooking(int id)
        {
            var result = await _datBanService.ConfirmBookingAsync(id);
            if (!result.Status) return result;
            return result;
        }

        [HttpGet("my-history")]
        [Authorize(Roles = "Admin,User")]
        public async Task<IActionResult> GetMyHistory()
        {
            var userId = User.FindFirstValue(ClaimTypes.NameIdentifier);
            if (string.IsNullOrEmpty(userId))
                return Unauthorized(ApiResponse.Fail("UserId không hợp lệ."));

            var result = await _datBanService.GetMyHistoryAsync(userId);
            if (!result.Status)
                return result;

            // Map entity → DTO để tránh [JsonIgnore] trên BanAn
            var raw = result.Data as IEnumerable<object>;
            var dtoList = (raw ?? Enumerable.Empty<object>())
                .OfType<DatBan>()
                .Select(b => new BookingHistoryDto
                {
                    Id = b.Id,
                    TenKhachHang = b.TenKhachHang,
                    SoDienThoai = b.SoDienThoai,
                    NgayDat = b.NgayDat,
                    GioDenDuyKien = b.GioDenDuyKien,
                    TrangThai = b.TrangThai,
                    TongTien = b.TongTien,
                    BanAnId = b.BanAnId,
                    BanSo = b.BanAn?.SoBan,
                    ChiTietDatMons = b.ChiTietDatMons?.Select(ct => new ChiTietDto
                    {
                        Id = ct.Id,
                        MonAnId = ct.MonAnId,
                        SoLuong = ct.SoLuong,
                        TenMon = ct.MonAn?.TenMon,
                        Gia = ct.MonAn?.Gia,
                        HinhAnh = ct.MonAn?.HinhAnh,
                    }).ToList() ?? new List<ChiTietDto>(),
                    DanhGias = b.DanhGias?.Select(dg => new DanhGiaDto
                    {
                        SoSao = dg.SoSao,
                        NoiDung = dg.NoiDung,
                    }).ToList() ?? new List<DanhGiaDto>(),
                })
                .ToList();

            return ApiResponse.Ok("Lấy lịch sử thành công.", dtoList);
        }

        [HttpDelete("cancel/{id}")]
        [Authorize(Roles = "Admin,User")]
        public async Task<IActionResult> CancelBooking(int id)
        {
            var userId = User.FindFirstValue(ClaimTypes.NameIdentifier);
            if (string.IsNullOrEmpty(userId))
                return Unauthorized(ApiResponse.Fail("UserId không hợp lệ."));

            var result = await _datBanService.CancelPendingBookingAsync(id, userId);
            if (!result.Status) return result;
            return result; // Trả thẳng ApiResponse
        }

        [HttpPost("CreateDanhGia")]
        [Authorize(Roles = "Admin,User")]
        public async Task<IActionResult> CreateDanhGia([FromBody] DanhGiaRequest request)
        {
            var userId = User.FindFirstValue(ClaimTypes.NameIdentifier);
            if (string.IsNullOrEmpty(userId))
                return Unauthorized(ApiResponse.Fail("UserId không hợp lệ."));

            if (request.SoSao < 1 || request.SoSao > 5)
                return BadRequest(ApiResponse.Fail("Số sao phải từ 1 đến 5."));

            var result = await _datBanService.CreateDanhGiaAsync(
                request.DatBanId, userId, request.SoSao, request.NoiDung);
            return result;
        }

        [HttpDelete("cancel-by-admin/{id}")]
        [Authorize(Roles = "Admin")]
        public async Task<IActionResult> CancelByAdmin(int id)
        {
            var result = await _datBanService.CancelByAdminAsync(id);
            if (!result.Status) return result;
            return result;
        }

        [HttpPost("DatThemMon")]
        [Authorize(Roles = "Admin,User")]
        public async Task<IActionResult> DatThemMon([FromBody] DatThemMonRequest request)
        {
            var userId = User.FindFirstValue(ClaimTypes.NameIdentifier);
            if (string.IsNullOrEmpty(userId))
                return Unauthorized(ApiResponse.Fail("UserId không hợp lệ."));

            var isAdmin = User.IsInRole("Admin");

            var cartItems = request.CartItems?
                .Where(i => i.Qty > 0)
                .Select(i => (i.Id, i.Qty))
                .ToList() ?? new List<(int, int)>();

            var result = await _datBanService.DatThemMonAsync(request.DatBanId, userId, isAdmin, cartItems);
            return result;
        }
    }
}

using Microsoft.AspNetCore.SignalR;
using web_DACS.Hubs;
using web_DACS.Models;
using web_DACS.Repositories.Interfaces;
using web_DACS.Services.Interfaces;

namespace web_DACS.Services.Implementations
{
    public class DatBanService : IDatBanService
    {
        private readonly IDatBanRepository _datBanRepo;
        private readonly IMonAnRepository _monAnRepo;
        private readonly IBanAnRepository _banAnRepo;
        private readonly IDanhGiaRepository _danhGiaRepo;
        private readonly IHubContext<TableHub> _hub;

        public DatBanService(
            IDatBanRepository datBanRepo,
            IMonAnRepository monAnRepo,
            IBanAnRepository banAnRepo,
            IDanhGiaRepository danhGiaRepo,
            IHubContext<TableHub> hub)
        {
            _datBanRepo = datBanRepo;
            _monAnRepo = monAnRepo;
            _banAnRepo = banAnRepo;
            _danhGiaRepo = danhGiaRepo;
            _hub = hub;
        }

        public async Task<ApiResponse> GetByIdAsync(int datBanId)
        {
            var item = await _datBanRepo.GetByIdAsync(datBanId);
            if (item == null) return ApiResponse.Fail("Không tìm thấy đơn đặt bàn.");
            return ApiResponse.Ok("Lấy thông tin thành công.", item);
        }

        public async Task<ApiResponse> GetAllAsync()
        {
            var items = await _datBanRepo.GetAllAsync();
            return ApiResponse.Ok("Lấy danh sách đặt bàn thành công.", items);
        }

        public async Task<ApiResponse> GetMyHistoryAsync(string userId)
        {
            if (string.IsNullOrEmpty(userId))
                return ApiResponse.Fail("UserId không hợp lệ.");
            var items = await _datBanRepo.GetByUserIdAsync(userId);
            return ApiResponse.Ok("Lấy lịch sử thành công.", items);
        }

        public async Task<ApiResponse> CreateAsync(
     string tenKhachHang,
     string soDienThoai,
     DateTime gioDenDuyKien,
     int banAnId,
     string userId,
     bool isBlocked,
     List<(int MonAnId, int SoLuong)> cartItems)
        {
            if (isBlocked)
                return ApiResponse.Fail("Tài khoản của bạn hiện đang bị chặn.");

            // Không cho đặt bàn nếu giờ đến đã qua
            if (gioDenDuyKien < DateTime.Now)
                return ApiResponse.Fail("Giờ đến dự kiến không hợp lệ. Vui lòng chọn thời gian trong tương lai.");

            // Kiểm tra giới hạn đặt đơn
            if (await _datBanRepo.GetActiveBookingCountByUserAsync(userId) >= 2)
                return ApiResponse.Fail("Bạn đã có 2 đơn đặt bàn đang chờ, không thể đặt thêm.");

            var datBan = new DatBan
            {
                TenKhachHang = tenKhachHang,
                SoDienThoai = soDienThoai,
                GioDenDuyKien = gioDenDuyKien,
                BanAnId = banAnId,
                UserId = userId,
                NgayDat = DateTime.Now,
                TrangThai = 0 // Đang chờ (Pending)
            };

            try
            {
                // Gọi Repo để xử lý Transaction
                await _datBanRepo.CreateWithDetailsAsync(datBan, cartItems);

                // ── Realtime: thông báo bàn vừa được đặt (TrangThai = 2) ──
                await _hub.Clients.All.SendAsync("TableStatusChanged", new
                {
                    banAnId = banAnId,
                    trangThai = 2,          // Đã đặt
                    message = "Bàn này vừa được đặt bởi khách khác.",
                    bookingId = datBan.Id
                });

                return ApiResponse.Ok("Đặt bàn thành công! Bàn của bạn đã được giữ chỗ.", new { bookingId = datBan.Id });
            }
            catch (InvalidOperationException ex)
            {
                // Bắt lỗi logic "Bàn đã bị đặt" từ Repository
                return ApiResponse.Fail(ex.Message);
            }
            catch (Exception)
            {
                // Bắt các lỗi hệ thống khác
                return ApiResponse.Fail("Đã xảy ra lỗi trong quá trình xử lý đơn đặt bàn.");
            }
        }

        public async Task<ApiResponse> ConfirmPaymentAsync(int datBanId)
        {
            var success = await _datBanRepo.ConfirmPaymentAsync(datBanId);
            if (!success) return ApiResponse.Fail("Không tìm thấy đơn đặt bàn.");

            // Lấy thông tin banAnId để push realtime
            var donDat = await _datBanRepo.GetByIdAsync(datBanId);
            if (donDat != null)
            {
                await _hub.Clients.All.SendAsync("TableStatusChanged", new
                {
                    banAnId = donDat.BanAnId,
                    trangThai = 0,          // Trống (đã thanh toán, giải phóng bàn)
                    message = "Bàn đã được giải phóng.",
                    bookingId = datBanId
                });
            }

            return ApiResponse.Ok("Đã thanh toán và giải phóng bàn!");
        }

        public async Task<ApiResponse> CancelPendingBookingAsync(int datBanId, string userId)
        {
            if (string.IsNullOrEmpty(userId))
                return ApiResponse.Fail("UserId không hợp lệ.");

            // Lấy banAnId trước khi hủy để push realtime
            var donDat = await _datBanRepo.GetByIdAsync(datBanId);

            var success = await _datBanRepo.CancelPendingBookingAsync(datBanId, userId);
            if (!success)
                return ApiResponse.Fail("Không thể hủy đơn. Chỉ đơn Pending của chính bạn mới được hủy.");

            if (donDat != null)
            {
                await _hub.Clients.All.SendAsync("TableStatusChanged", new
                {
                    banAnId = donDat.BanAnId,
                    trangThai = 0,          // Trống (hủy → giải phóng bàn)
                    message = "Bàn đã được giải phóng do hủy đơn.",
                    bookingId = datBanId
                });
            }

            return ApiResponse.Ok("Hủy đơn thành công, bàn đã được cập nhật Available.");
        }

        public async Task<ApiResponse> GetActiveBookingsAsync()
        {
            var items = await _datBanRepo.GetActiveBookingsAsync();
            return ApiResponse.Ok("Lấy danh sách đơn active thành công.", items);
        }

        public async Task<ApiResponse> ProcessExpiredPendingBookingsAsync()
        {
            var now = DateTime.Now;
            var expiredBookings = await _datBanRepo.GetExpiredPendingBookingsAsync(now);

            int count = 0;
            foreach (var booking in expiredBookings)
            {
                if (string.IsNullOrEmpty(booking.UserId)) continue;
                var success = await _datBanRepo.CancelPendingBookingAsync(booking.Id, booking.UserId);
                if (success)
                {
                    count++;
                }
            }

            return ApiResponse.Ok($"Đã xử lý giải phóng {count} đơn quá hạn.");
        }

        public async Task<ApiResponse> ConfirmBookingAsync(int datBanId)
        {
            var success = await _datBanRepo.ConfirmBookingAsync(datBanId);
            if (!success) return ApiResponse.Fail("Không tìm thấy đơn chờ xác nhận.");

            // Lấy thông tin banAnId để push realtime
            var donDat = await _datBanRepo.GetByIdAsync(datBanId);
            if (donDat != null)
            {
                await _hub.Clients.All.SendAsync("TableStatusChanged", new
                {
                    banAnId = donDat.BanAnId,
                    trangThai = 1,          // Đang dùng (đã xác nhận)
                    message = "Bàn đã được xác nhận và đang sử dụng.",
                    bookingId = datBanId
                });
            }

            return ApiResponse.Ok("Đã xác nhận đặt bàn, bàn được chuyển sang trạng thái sử dụng.");
        }

        public async Task<ApiResponse> CreateDanhGiaAsync(int datBanId, string userId, int soSao, string? noiDung)
        {
            if (string.IsNullOrEmpty(userId))
                return ApiResponse.Fail("UserId không hợp lệ.");

            var datBan = await _datBanRepo.GetByIdAsync(datBanId);
            if (datBan == null)
                return ApiResponse.Fail("Không tìm thấy đơn đặt bàn.");

            if (datBan.UserId != userId)
                return ApiResponse.Fail("Bạn không có quyền đánh giá đơn này.");

            // Chỉ cho phép đánh giá đơn đã thanh toán (TrangThai = 4)
            if (datBan.TrangThai != 4)
                return ApiResponse.Fail("Chỉ có thể đánh giá đơn đã thanh toán.");

            if (await _danhGiaRepo.ExistsForDatBanAsync(datBanId))
                return ApiResponse.Fail("Bạn đã đánh giá đơn này rồi.");

            if (soSao < 1 || soSao > 5)
                return ApiResponse.Fail("Số sao phải từ 1 đến 5.");

            var danhGia = new DanhGia
            {
                DatBanId = datBanId,
                UserId = userId,
                SoSao = soSao,
                NoiDung = noiDung,
                NgayDanhGia = DateTime.UtcNow
            };

            await _danhGiaRepo.AddAsync(danhGia);
            await _danhGiaRepo.SaveChangesAsync();

            return ApiResponse.Ok("Cảm ơn bạn đã đánh giá!");
        }

        public async Task<ApiResponse> CancelByAdminAsync(int datBanId)
        {
            // Lấy banAnId trước khi hủy để push realtime
            var donDat = await _datBanRepo.GetByIdAsync(datBanId);

            var success = await _datBanRepo.CancelPendingBookingByAdminAsync(datBanId);
            if (!success)
                return ApiResponse.Fail("Không thể hủy đơn này. Chỉ đơn đang chờ/xác nhận mới có thể hủy.");

            if (donDat != null)
            {
                await _hub.Clients.All.SendAsync("TableStatusChanged", new
                {
                    banAnId = donDat.BanAnId,
                    trangThai = 0,          // Trống
                    message = "Bàn đã được giải phóng do admin hủy đơn.",
                    bookingId = datBanId
                });
            }

            return ApiResponse.Ok("Đã hủy đơn thành công, bàn đã được giải phóng.");
        }

        public async Task<ApiResponse> DatThemMonAsync(int datBanId, string userId, bool isAdmin, List<(int MonAnId, int SoLuong)> cartItems)
        {
            if (string.IsNullOrEmpty(userId))
                return ApiResponse.Fail("UserId không hợp lệ.");

            if (cartItems == null || cartItems.Count == 0)
                return ApiResponse.Fail("Danh sách món không hợp lệ.");

            var datBan = await _datBanRepo.GetByIdAsync(datBanId);
            if (datBan == null)
                return ApiResponse.Fail("Không tìm thấy đơn đặt bàn.");

            if (!isAdmin && datBan.UserId != userId)
                return ApiResponse.Fail("Bạn không có quyền thêm món vào đơn này.");

            // Chỉ cho phép thêm món khi đơn đang ở trạng thái Đã xác nhận / Đang dùng (TrangThai = 1)
            if (datBan.TrangThai == 0)
                return ApiResponse.Fail("Đơn đang chờ xác nhận, không thể thêm món ngay lúc này.");
            if (datBan.TrangThai == 4)
                return ApiResponse.Fail("Đơn đã thanh toán, không thể thêm món.");
            if (datBan.TrangThai == -1)
                return ApiResponse.Fail("Đơn đã bị hủy, không thể thêm món.");

            var (success, message) = await _datBanRepo.DatThemMonAsync(datBanId, cartItems);
            if (!success) return ApiResponse.Fail(message);
            return ApiResponse.Ok(message);
        }

    }
}

using Microsoft.EntityFrameworkCore;
using System.Net.Http.Json;
using System.Text.Json.Serialization;
using web_DACS.Data;
using web_DACS.Services.Interfaces;

namespace web_DACS.Services.Implementations
{
    public class RecommendationService : IRecommendationService
    {
        private readonly ApplicationDbContext _context;
        private readonly IHttpClientFactory _httpClientFactory;
        private readonly ILogger<RecommendationService> _logger;

        public RecommendationService(
            ApplicationDbContext context,
            IHttpClientFactory httpClientFactory,
            ILogger<RecommendationService> logger)
        {
            _context = context;
            _httpClientFactory = httpClientFactory;
            _logger = logger;
        }

        public async Task<ApiResponse> GetRecommendationsAsync(string? userId, List<int> selectedMonAnIds, int topK = 5)
        {
            topK = Math.Clamp(topK, 1, 20);
            var cleanSelectedIds = selectedMonAnIds?.Where(id => id > 0).Distinct().ToList() ?? new List<int>();

            List<FastApiRecItem>? apiItems = null;
            string source = "db_fallback";

            try
            {
                var client = _httpClientFactory.CreateClient("RecommendationApi");

                if (cleanSelectedIds.Count > 0)
                {
                    // Tình huống A: khách đang chọn món trong giỏ -> gợi ý item-to-item
                    var resp = await client.PostAsJsonAsync("/recommend/items", new
                    {
                        mon_an_ids = cleanSelectedIds,
                        top_k = topK
                    });

                    if (resp.IsSuccessStatusCode)
                    {
                        var payload = await resp.Content.ReadFromJsonAsync<FastApiItemsResponse>();
                        apiItems = payload?.Items;
                        source = "item_to_item";
                    }
                }
                else
                {
                    // Tình huống B: gợi ý theo khách đăng nhập (lịch sử thật) hoặc cold start
                    List<int>? historyIds = null;
                    if (!string.IsNullOrWhiteSpace(userId))
                    {
                        historyIds = await _context.ChiTietDatMons
                            .Where(ct => ct.DatBan != null
                                      && ct.DatBan.UserId == userId
                                      && ct.DatBan.TrangThai != -1)
                            .OrderByDescending(ct => ct.DatBan!.NgayDat)
                            .Select(ct => ct.MonAnId)
                            .Distinct()
                            .Take(50)
                            .ToListAsync();
                    }

                    var resp = await client.PostAsJsonAsync("/recommend/user", new
                    {
                        user_id = userId,
                        history_mon_an_ids = historyIds,
                        top_k = topK
                    });

                    if (resp.IsSuccessStatusCode)
                    {
                        var payload = await resp.Content.ReadFromJsonAsync<FastApiUserResponse>();
                        apiItems = payload?.Items;
                        source = payload?.Nguon ?? "cold_start";
                    }
                }
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Khong goi duoc FastAPI goi y mon an, chuyen sang fallback SQL Server.");
            }

            // Nếu FastAPI trả về kết quả hợp lệ -> join với bảng MonAns trong SQL Server
            if (apiItems != null && apiItems.Count > 0)
            {
                var recIds = apiItems.Select(x => x.MonAnId).ToList();
                var dishesById = await _context.MonAns
                    .Where(m => recIds.Contains(m.Id))
                    .ToDictionaryAsync(m => m.Id);

                var mapped = apiItems
                    .Where(r => dishesById.ContainsKey(r.MonAnId))
                    .Select(r =>
                    {
                        var dish = dishesById[r.MonAnId];
                        return new
                        {
                            id = dish.Id,
                            tenMon = dish.TenMon,
                            moTa = dish.MoTa,
                            gia = dish.Gia,
                            hinhAnh = dish.HinhAnh,
                            loai = dish.Loai,
                            score = r.Score,
                            lyDo = r.LyDo
                        };
                    })
                    .ToList();

                if (mapped.Count > 0)
                {
                    return ApiResponse.Ok("Lấy gợi ý món ăn thành công.", new
                    {
                        nguon = source,
                        items = mapped
                    });
                }
            }

            // Fallback an toàn: lấy món bán chạy nhất (hoặc đầu danh mục) trực tiếp từ DB
            return await GetDatabaseFallbackAsync(cleanSelectedIds, topK);
        }

        public async Task<ApiResponse> ChatRecommendAsync(
            string message,
            string? userId,
            List<int> cartMonAnIds,
            int topK = 6,
            List<ChatHistoryTurnDto>? chatHistory = null)
        {
            if (string.IsNullOrWhiteSpace(message))
                return ApiResponse.Fail("Vui lòng nhập nội dung cần tư vấn.");

            topK = Math.Clamp(topK, 1, 15);
            var cleanCartIds = cartMonAnIds?.Where(id => id > 0).Distinct().ToList() ?? new List<int>();

            List<int>? historyIds = null;
            if (!string.IsNullOrWhiteSpace(userId))
            {
                historyIds = await _context.ChiTietDatMons
                    .Where(ct => ct.DatBan != null
                              && ct.DatBan.UserId == userId
                              && ct.DatBan.TrangThai != -1)
                    .OrderByDescending(ct => ct.DatBan!.NgayDat)
                    .Select(ct => ct.MonAnId)
                    .Distinct()
                    .Take(50)
                    .ToListAsync();
            }

            var cleanChatHistory = (chatHistory ?? new List<ChatHistoryTurnDto>())
                .TakeLast(6)
                .Select(t => new
                {
                    role = (t.Role == "assistant" ? "assistant" : "user"),
                    content = t.Content ?? string.Empty,
                    mon_an_ids = t.MonAnIds?.Where(id => id > 0).ToList() ?? new List<int>()
                })
                .ToList();

            try
            {
                var client = _httpClientFactory.CreateClient("RecommendationApi");
                var resp = await client.PostAsJsonAsync("/chat/recommend", new
                {
                    message = message.Trim(),
                    user_id = userId,
                    history_mon_an_ids = historyIds,
                    cart_mon_an_ids = cleanCartIds,
                    chat_history = cleanChatHistory,
                    top_k = topK
                });

                if (resp.IsSuccessStatusCode)
                {
                    var payload = await resp.Content.ReadFromJsonAsync<FastApiChatResponse>();
                    if (payload != null)
                    {
                        if (payload.Items.Count == 0 && !string.IsNullOrWhiteSpace(payload.Reply))
                        {
                            return ApiResponse.Ok("Tư vấn thành công.", new
                            {
                                reply = payload.Reply,
                                tongTien = 0m,
                                soNguoi = payload.SoNguoi,
                                trongNganSach = payload.TrongNganSach,
                                items = Array.Empty<object>()
                            });
                        }

                        if (payload.Items.Count > 0)
                        {
                            var recIds = payload.Items.Select(x => x.MonAnId).ToList();
                            var dishesById = await _context.MonAns
                                .Where(m => recIds.Contains(m.Id))
                                .ToDictionaryAsync(m => m.Id);

                            var mapped = payload.Items
                                .Where(r => dishesById.ContainsKey(r.MonAnId))
                                .Select(r =>
                                {
                                    var dish = dishesById[r.MonAnId];
                                    var qty = Math.Max(1, r.SoLuong);
                                    return new
                                    {
                                        id = dish.Id,
                                        tenMon = dish.TenMon,
                                        moTa = dish.MoTa,
                                        gia = dish.Gia,
                                        soLuong = qty,
                                        thanhTien = dish.Gia * qty,
                                        hinhAnh = dish.HinhAnh,
                                        loai = dish.Loai,
                                        score = r.Score,
                                        lyDo = r.LyDo
                                    };
                                })
                                .ToList();

                            var totalCalculated = mapped.Sum(x => x.thanhTien);

                            return ApiResponse.Ok("Tư vấn món ăn thành công.", new
                            {
                                reply = payload.Reply,
                                tongTien = totalCalculated,
                                soNguoi = payload.SoNguoi,
                                trongNganSach = payload.TrongNganSach,
                                items = mapped
                            });
                        }
                    }
                }
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Khong goi duoc FastAPI /chat/recommend, chuyen sang fallback SQL Server.");
            }

            // Fallback DB theo từ khóa nếu FastAPI tắt
            var keyword = message.Trim().ToLower();
            var matchedDishes = await _context.MonAns
                .Where(m => !cleanCartIds.Contains(m.Id)
                         && ((m.TenMon != null && m.TenMon.ToLower().Contains(keyword))
                          || (m.MoTa != null && m.MoTa.ToLower().Contains(keyword))))
                .Take(topK)
                .ToListAsync();

            if (matchedDishes.Count == 0)
            {
                matchedDishes = await _context.MonAns
                    .Where(m => !cleanCartIds.Contains(m.Id))
                    .OrderBy(m => m.Id)
                    .Take(topK)
                    .ToListAsync();
            }

            return ApiResponse.Ok("Tư vấn dự phòng từ thực đơn nhà hàng.", new
            {
                reply = "Dịch vụ AI đang tạm nghỉ, mình gửi bạn các món nổi bật từ thực đơn của quán:",
                items = matchedDishes.Select(d => new
                {
                    id = d.Id,
                    tenMon = d.TenMon,
                    moTa = d.MoTa,
                    gia = d.Gia,
                    hinhAnh = d.HinhAnh,
                    loai = d.Loai,
                    score = 0.0,
                    lyDo = "Gợi ý từ thực đơn 3TA"
                }).ToList()
            });
        }

        private async Task<ApiResponse> GetDatabaseFallbackAsync(List<int> excludeIds, int topK)
        {
            var popularIds = await _context.ChiTietDatMons
                .Where(ct => !excludeIds.Contains(ct.MonAnId))
                .GroupBy(ct => ct.MonAnId)
                .OrderByDescending(g => g.Sum(x => x.SoLuong))
                .Select(g => g.Key)
                .Take(topK)
                .ToListAsync();

            var dishes = await _context.MonAns
                .Where(m => popularIds.Contains(m.Id))
                .ToListAsync();

            if (dishes.Count < topK)
            {
                var existingIds = excludeIds.Concat(dishes.Select(d => d.Id)).ToList();
                var extra = await _context.MonAns
                    .Where(m => !existingIds.Contains(m.Id))
                    .OrderBy(m => m.Id)
                    .Take(topK - dishes.Count)
                    .ToListAsync();
                dishes.AddRange(extra);
            }

            var items = dishes.Select(d => new
            {
                id = d.Id,
                tenMon = d.TenMon,
                moTa = d.MoTa,
                gia = d.Gia,
                hinhAnh = d.HinhAnh,
                loai = d.Loai,
                score = 0.0,
                lyDo = "Món được nhiều thực khách yêu thích"
            }).ToList();

            return ApiResponse.Ok("Lấy gợi ý dự phòng từ dữ liệu nhà hàng.", new
            {
                nguon = "db_fallback",
                items
            });
        }

        private sealed class FastApiRecItem
        {
            [JsonPropertyName("mon_an_id")]
            public int MonAnId { get; set; }

            [JsonPropertyName("ten_mon")]
            public string TenMon { get; set; } = string.Empty;

            [JsonPropertyName("score")]
            public double Score { get; set; }

            [JsonPropertyName("ly_do")]
            public string LyDo { get; set; } = string.Empty;

            [JsonPropertyName("so_luong")]
            public int SoLuong { get; set; } = 1;
        }

        private sealed class FastApiItemsResponse
        {
            [JsonPropertyName("items")]
            public List<FastApiRecItem> Items { get; set; } = new();
        }

        private sealed class FastApiUserResponse
        {
            [JsonPropertyName("nguon")]
            public string Nguon { get; set; } = "cold_start";

            [JsonPropertyName("items")]
            public List<FastApiRecItem> Items { get; set; } = new();
        }

        private sealed class FastApiChatResponse
        {
            [JsonPropertyName("reply")]
            public string Reply { get; set; } = string.Empty;

            [JsonPropertyName("tong_tien")]
            public decimal TongTien { get; set; }

            [JsonPropertyName("so_nguoi")]
            public int? SoNguoi { get; set; }

            [JsonPropertyName("trong_ngan_sach")]
            public bool TrongNganSach { get; set; } = true;

            [JsonPropertyName("items")]
            public List<FastApiRecItem> Items { get; set; } = new();
        }
    }
}

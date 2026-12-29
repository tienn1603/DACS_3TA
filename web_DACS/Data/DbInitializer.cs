using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;
using web_DACS.Models;

namespace web_DACS.Data
{
    public static class DbInitializer
    {
        public static async Task SeedRolesAndAdminAsync(IServiceProvider serviceProvider)
        {
            using var scope = serviceProvider.CreateScope();

            var dbContext = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
            await dbContext.Database.MigrateAsync();

            var roleManager = scope.ServiceProvider.GetRequiredService<RoleManager<IdentityRole>>();
            var userManager = scope.ServiceProvider.GetRequiredService<UserManager<ApplicationUser>>();

            string[] roles = ["Admin", "User"];

            foreach (var role in roles)
            {
                if (!await roleManager.RoleExistsAsync(role))
                {
                    await roleManager.CreateAsync(new IdentityRole(role));
                }
            }

            const string adminEmail = "admin@gmail.com";
            const string adminPassword = "Admin@123";
            const string adminUsername = "admin";

            var adminUser = await userManager.FindByEmailAsync(adminEmail);
            if (adminUser == null)
            {
                adminUser = new ApplicationUser
                {
                    UserName = adminUsername,
                    Email = adminEmail,
                    FullName = "System Administrator",
                    EmailConfirmed = true
                };

                var createResult = await userManager.CreateAsync(adminUser, adminPassword);
                if (!createResult.Succeeded)
                {
                    var errors = string.Join("; ", createResult.Errors.Select(e => e.Description));
                    throw new InvalidOperationException($"Cannot create default admin user: {errors}");
                }
            }

            if (!await userManager.IsInRoleAsync(adminUser, "Admin"))
            {
                await userManager.AddToRoleAsync(adminUser, "Admin");
            }

            await SeedBanAnAsync(dbContext);
            await SeedMonAnAsync(dbContext);
            await SeedDemoReviewsAsync(dbContext, userManager, adminUser);
        }

        // Du lieu danh gia MO PHONG de demo luong goi y theo cam xuc PhoBERT.
        // Khong tham gia huấn luyện: tap train la VSA - Food Reviews (Kaggle).
        private static async Task SeedDemoReviewsAsync(
            ApplicationDbContext dbContext, UserManager<ApplicationUser> userManager, ApplicationUser user)
        {
            // Chi bo qua neu da co review CO NOI DUNG va Lien Ket voi mon an (co the dung de cham diem).
            var hasLinkedReview = await (
                from d in dbContext.DanhGias
                join c in dbContext.ChiTietDatMons on d.DatBanId equals c.DatBanId
                where !string.IsNullOrWhiteSpace(d.NoiDung)
                select d.Id
            ).AnyAsync();
            if (hasLinkedReview) return;

            var dishes = await dbContext.MonAns.OrderBy(m => m.Id).ToListAsync();
            if (dishes.Count == 0) return;

            var tables = await dbContext.BanAns.OrderBy(b => b.Id).ToListAsync();
            if (tables.Count == 0) return;

            // Cap (ten mon, noi dung review, so sao) - chi de demo, khong dung de train
            var samples = new (string TenMon, string NoiDung, int SoSao)[]
            {
                ("Tôm Hùm Nướng Phô Mai", "Tôm hùm tươi, phô mai béo ngậy, món này tuyệt vời nhất!", 5),
                ("Tôm Hùm Nướng Phô Mai", "Rất ngon, đáng tiền, nhất định sẽ gọi lại lần sau.", 5),
                ("Tôm Hùm Nướng Phô Mai", "Hải sản tươi và chế biến rất đậm đà, phục vụ chu đáo.", 5),
                ("Cua Rang Me", "Cua thịt chắc, sốt me chua ngọt vừa khẩu vị, cực kỳ hấp dẫn.", 5),
                ("Cua Rang Me", "Ngon nhưng hơi mặn một chút, vẫn đáng thử.", 4),
                ("Bào Ngư Nướng Mỡ Hành", "Bào ngư giòn ngọt, mỡ hành thơm lừng, rất xuất sắc.", 5),
                ("Bào Ngư Nướng Mỡ Hành", "Món đắt nhưng chất lượng xứng đáng, sẽ quay lại.", 5),
                ("Lẩu Hải Sản Thập Cẩm", "Nồi lẩu đầy ắp hải sản tươi, nước dùng chua cay rất ngon.", 5),
                ("Lẩu Hải Sản Thập Cẩm", "Ngon, không khí ấm cúng, gia đình mình rất thích.", 5),
                ("Hàu Nướng Phô Mai", "Hàu béo ngậy phủ phô mai tan chảy, ăn rất mê.", 5),
                ("Coca Cola", "Nước ngọt ướp lạnh sảng khoái, hợp với món nướng.", 4),
                ("Coca Cola", "Đồ uống bình thường, giá hơi cao so với ngoài quán.", 2),
                ("Bia Heineken", "Bia lạnh, rất hợp với hải sản nướng.", 4),
                ("Nước Cam Ép Tươi", "Cam ép tươi mát, không đường, rất đặc biệt.", 5),
                ("Gỏi Xoài Khô Cá Sặc", "Xoài chua ngọt hòa quyện, khô cá giòn rụm, món khai vị tuyệt.", 5),
                ("Mực Nướng Sa Tế", "Mực dai giòn, sa tế cay nồng đúng vị, nhưng hơi khô.", 3),
                ("Cơm Chiên Hải Sản", "Cơm chiên hạt tơi, tôm mực nhiều, nói chung ổn.", 4),
                ("Bánh Flan Caramel", "Flan mềm mịn, caramel không đắng, tráng miệng rất ngon.", 5),
            };

            var dishByName = dishes.Where(d => d.TenMon != null).ToDictionary(d => d.TenMon!, d => d.Id);
            int tableIdx = 0;
            foreach (var (tenMon, noiDung, soSao) in samples)
            {
                if (!dishByName.TryGetValue(tenMon, out var monAnId)) continue;
                var ban = tables[tableIdx % tables.Count];
                var datBan = new DatBan
                {
                    BanAnId = ban.Id,
                    UserId = user.Id,
                    TenKhachHang = user.FullName ?? "Khách demo",
                    SoDienThoai = "0900000000",
                    NgayDat = DateTime.UtcNow.AddDays(-5 + tableIdx % 5),
                    GioDenDuyKien = DateTime.UtcNow.AddDays(-5 + tableIdx % 5),
                    TrangThai = 3, // Da hoan thanh
                    TongTien = 0
                };
                dbContext.DatBans.Add(datBan);
                await dbContext.SaveChangesAsync();

                dbContext.ChiTietDatMons.Add(new ChiTietDatMon
                {
                    BanAnId = ban.Id,
                    MonAnId = monAnId,
                    SoLuong = 1,
                    DatBanId = datBan.Id
                });
                dbContext.DanhGias.Add(new DanhGia
                {
                    DatBanId = datBan.Id,
                    UserId = user.Id,
                    SoSao = soSao,
                    NoiDung = noiDung,
                    NgayDanhGia = DateTime.UtcNow.AddDays(-4 + tableIdx % 4)
                });
                tableIdx++;
            }
            await dbContext.SaveChangesAsync();
        }

        private static async Task SeedBanAnAsync(ApplicationDbContext dbContext)
        {
            var existingSoBans = (await dbContext.BanAns
                .Select(b => b.SoBan)
                .ToListAsync()).ToHashSet();

            var defaultTables = new List<BanAn>
            {
                new() { SoBan = "Bàn 01", SoChoNgoi = 2, TrangThai = 0 },
                new() { SoBan = "Bàn 02", SoChoNgoi = 2, TrangThai = 0 },
                new() { SoBan = "Bàn 03", SoChoNgoi = 4, TrangThai = 0 },
                new() { SoBan = "Bàn 04", SoChoNgoi = 4, TrangThai = 0 },
                new() { SoBan = "Bàn 05", SoChoNgoi = 4, TrangThai = 0 },
                new() { SoBan = "Bàn 06", SoChoNgoi = 4, TrangThai = 0 },
                new() { SoBan = "Bàn 07", SoChoNgoi = 6, TrangThai = 0 },
                new() { SoBan = "Bàn 08", SoChoNgoi = 6, TrangThai = 0 },
                new() { SoBan = "Bàn 09", SoChoNgoi = 8, TrangThai = 0 },
                new() { SoBan = "Bàn 10", SoChoNgoi = 10, TrangThai = 0 },
            };

            var toAdd = defaultTables.Where(t => !existingSoBans.Contains(t.SoBan)).ToList();
            if (toAdd.Count > 0)
            {
                await dbContext.BanAns.AddRangeAsync(toAdd);
                await dbContext.SaveChangesAsync();
            }
        }

        private static async Task SeedMonAnAsync(ApplicationDbContext dbContext)
        {
            var existingNames = (await dbContext.MonAns
                .Select(m => m.TenMon)
                .ToListAsync()).ToHashSet();

            var defaultDishes = new List<MonAn>
            {
                new() { TenMon = "Tôm Hùm Nướng Phô Mai", Gia = 450000, Loai = "Food", HinhAnh = "tomphomai.jpg", MoTa = "Tôm hùm tươi sống nướng cùng lớp phô mai Mozzarella tan chảy." },
                new() { TenMon = "Cua Rang Me", Gia = 350000, Loai = "Food", HinhAnh = "cua.jpg", MoTa = "Cua thịt chắc ngọt quyện cùng sốt me chua cay đậm đà." },
                new() { TenMon = "Coca Cola", Gia = 15000, Loai = "Drink", HinhAnh = "coca.jpg", MoTa = "Nước giải khát có ga mát lạnh." },
                new() { TenMon = "Bào Ngư Nướng Mỡ Hành", Gia = 520000, Loai = "Food", HinhAnh = "baongu.jpg", MoTa = "Bào ngư tươi giòn ngọt nướng thơm lừng với mỡ hành và đậu phộng." },
                new() { TenMon = "Hàu Nướng Phô Mai", Gia = 180000, Loai = "Food", HinhAnh = "hau.jpg", MoTa = "Hàu sữa béo ngậy phủ phô mai nướng vàng ruộm hấp dẫn." },
                new() { TenMon = "Lẩu Hải Sản Thập Cẩm", Gia = 480000, Loai = "Food", HinhAnh = "lau.jpg", MoTa = "Nồi lẩu hải sản chua cay đầy ắp tôm, mực, nghêu và rau tươi." },
                new() { TenMon = "Mực Nướng Sa Tế", Gia = 220000, Loai = "Food", HinhAnh = "muc.jpg", MoTa = "Mực ống tươi ướp sa tế cay nồng nướng trên than hồng." },
                new() { TenMon = "Ốc Hương Rang Muối Ớt", Gia = 260000, Loai = "Food", HinhAnh = "oc.jpg", MoTa = "Ốc hương giòn ngọt rang muối ớt cay mặn kích thích vị giác." },
                new() { TenMon = "Sashimi Hải Sản Tươi", Gia = 390000, Loai = "Food", HinhAnh = "sashimi.jpg", MoTa = "Đĩa sashimi cá hồi, cá ngừ và hải sản tươi sống chuẩn vị Nhật." },
                new() { TenMon = "Nước Suối Aquafina", Gia = 12000, Loai = "Drink", HinhAnh = "aquafina.jpg", MoTa = "Nước tinh khiết đóng chai 500ml." },
                new() { TenMon = "Nước Cam Ép Tươi", Gia = 45000, Loai = "Drink", HinhAnh = "nuoccam.jpg", MoTa = "Cam tươi vắt nguyên chất giàu vitamin C." },
                new() { TenMon = "Bia Heineken", Gia = 30000, Loai = "Drink", HinhAnh = "ken.jpg", MoTa = "Bia Heineken ướp lạnh sảng khoái." },
                new() { TenMon = "Bia Tiger", Gia = 25000, Loai = "Drink", HinhAnh = "tiger.jpg", MoTa = "Bia Tiger lon ướp lạnh." },
                new() { TenMon = "Tôm Sú Hấp Nước Dừa", Gia = 280000, Loai = "Food", HinhAnh = "tomsuhapdua.jpg", MoTa = "Tôm sú tươi hấp cùng nước dừa xiêm ngọt thanh tự nhiên." },
                new() { TenMon = "Ghẹ Hấp Bia", Gia = 360000, Loai = "Food", HinhAnh = "ghehapbia.jpg", MoTa = "Ghẹ biển thịt chắc hấp bia sả thơm lừng." },
                new() { TenMon = "Nghêu Hấp Sả", Gia = 95000, Loai = "Food", HinhAnh = "ngheuhapsa.jpg", MoTa = "Nghêu tươi hấp sả ớt nóng hổi vị thanh ngọt." },
                new() { TenMon = "Sò Điệp Nướng Mỡ Hành", Gia = 160000, Loai = "Food", HinhAnh = "sodiep.jpg", MoTa = "Sò điệp tươi nướng mỡ hành đậu phộng béo thơm." },
                new() { TenMon = "Cá Mú Hấp Xì Dầu", Gia = 420000, Loai = "Food", HinhAnh = "camuhap.jpg", MoTa = "Cá mú biển tươi hấp xì dầu gừng hành chuẩn vị." },
                new() { TenMon = "Bạch Tuộc Nướng Muối Ớt", Gia = 195000, Loai = "Food", HinhAnh = "bachtuoc.jpg", MoTa = "Bạch tuộc giòn sần sật ướp muối ớt nướng than hoa." },
                new() { TenMon = "Lẩu Thái Tomyum Hải Sản", Gia = 460000, Loai = "Food", HinhAnh = "lauthai.jpg", MoTa = "Nồi lẩu Thái chua cay nồng nàn hương sả chanh và hải sản." },
                new() { TenMon = "Cơm Chiên Hải Sản", Gia = 135000, Loai = "Food", HinhAnh = "comchien.jpg", MoTa = "Cơm chiên hạt tơi cùng tôm mực trứng và rau củ." },
                new() { TenMon = "Miến Xào Cua", Gia = 210000, Loai = "Food", HinhAnh = "mienxaocua.jpg", MoTa = "Miến xào mềm dai thấm vị thịt cua ngọt đậm đà." },
                new() { TenMon = "Gỏi Xoài Khô Cá Sặc", Gia = 115000, Loai = "Food", HinhAnh = "goixoai.jpg", MoTa = "Gỏi xoài xanh chua ngọt trộn khô cá sặc giòn rụm." },
                new() { TenMon = "Salad Cá Ngừ Dầu Giấm", Gia = 125000, Loai = "Food", HinhAnh = "saladcangu.jpg", MoTa = "Salad rau xanh tươi mát kết hợp cá ngừ sốt dầu giấm." },
                new() { TenMon = "Khoai Tây Chiên Bơ Tỏi", Gia = 65000, Loai = "Food", HinhAnh = "khoaitay.jpg", MoTa = "Khoai tây chiên giòn rụm lắc bơ tỏi thơm ngậy." },
                new() { TenMon = "Bánh Mì Bơ Tỏi", Gia = 45000, Loai = "Food", HinhAnh = "banhmibotoi.jpg", MoTa = "Bánh mì nướng giòn phết bơ tỏi dùng kèm món sốt." },
                new() { TenMon = "Bánh Flan Caramel", Gia = 45000, Loai = "Food", HinhAnh = "banhflan.jpg", MoTa = "Bánh flan trứng sữa mềm mịn phủ lớp sốt caramel vàng óng thơm lừng." },
                new() { TenMon = "Panna Cotta Chanh Dây", Gia = 60000, Loai = "Food", HinhAnh = "pannacotta.jpg", MoTa = "Bánh kem sữa Ý mềm mịn phủ sốt chanh dây chua ngọt." },
                new() { TenMon = "Trái Cây Tươi Theo Mùa", Gia = 85000, Loai = "Food", HinhAnh = "traicay.jpg", MoTa = "Đĩa trái cây tươi mát tráng miệng sau bữa ăn." },
                new() { TenMon = "Trà Đào Cam Sả", Gia = 45000, Loai = "Drink", HinhAnh = "tradao.jpg", MoTa = "Trà đen ủ lạnh kết hợp đào miếng cam vàng và sả thơm." },
                new() { TenMon = "Trà Vải Hoa Hồng", Gia = 48000, Loai = "Drink", HinhAnh = "travai.jpg", MoTa = "Trà ô long thanh mát cùng vải ngâm và hương hoa hồng." },
                new() { TenMon = "Nước Ép Dưa Hấu", Gia = 40000, Loai = "Drink", HinhAnh = "nuocduahau.jpg", MoTa = "Nước ép dưa hấu tươi đỏ mọng mát lạnh giải khát." },
                new() { TenMon = "Pepsi", Gia = 15000, Loai = "Drink", HinhAnh = "pepsi.jpg", MoTa = "Nước giải khát có ga Pepsi lon ướp lạnh sảng khoái." },
            };

            var existingDishes = await dbContext.MonAns.ToListAsync();
            bool hasImageUpdates = false;
            var defaultByName = defaultDishes.ToDictionary(d => d.TenMon!, d => d.HinhAnh);
            foreach (var dish in existingDishes)
            {
                if (string.IsNullOrWhiteSpace(dish.HinhAnh)
                    && dish.TenMon != null
                    && defaultByName.TryGetValue(dish.TenMon, out var defaultImg)
                    && !string.IsNullOrWhiteSpace(defaultImg))
                {
                    dish.HinhAnh = defaultImg;
                    hasImageUpdates = true;
                }
            }
            if (hasImageUpdates)
            {
                await dbContext.SaveChangesAsync();
            }

            var toAdd = defaultDishes.Where(d => !existingNames.Contains(d.TenMon)).ToList();
            if (toAdd.Count > 0)
            {
                await dbContext.MonAns.AddRangeAsync(toAdd);
                await dbContext.SaveChangesAsync();
            }
        }
    }
}

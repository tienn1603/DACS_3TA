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
        }

        private static async Task SeedBanAnAsync(ApplicationDbContext dbContext)
        {
            var existingSoBans = await dbContext.BanAns
                .Select(b => b.SoBan)
                .ToHashSetAsync();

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
            var existingNames = await dbContext.MonAns
                .Select(m => m.TenMon)
                .ToHashSetAsync();

            var defaultDishes = new List<MonAn>
            {
                new() { TenMon = "Tôm Hùm Nướng Phô Mai", Gia = 450000, Loai = "Food", HinhAnh = "tomphomai.jpg", MoTa = "Tôm hùm tươi sống nướng cùng lớp phô mai Mozzarella tan chảy." },
                new() { TenMon = "Cua Rang Me", Gia = 350000, Loai = "Food", HinhAnh = "cua.jpg", MoTa = "Cua thịt chắc ngọt quyện cùng sốt me chua cay đậm đà." },
                new() { TenMon = "Bào Ngư Nướng Mỡ Hành", Gia = 520000, Loai = "Food", HinhAnh = "baongu.jpg", MoTa = "Bào ngư tươi giòn ngọt nướng thơm lừng với mỡ hành và đậu phộng." },
                new() { TenMon = "Hàu Nướng Phô Mai", Gia = 180000, Loai = "Food", HinhAnh = "hau.jpg", MoTa = "Hàu sữa béo ngậy phủ phô mai nướng vàng ruộm hấp dẫn." },
                new() { TenMon = "Lẩu Hải Sản Thập Cẩm", Gia = 480000, Loai = "Food", HinhAnh = "lau.jpg", MoTa = "Nồi lẩu hải sản chua cay đầy ắp tôm, mực, nghêu và rau tươi." },
                new() { TenMon = "Mực Nướng Sa Tế", Gia = 220000, Loai = "Food", HinhAnh = "muc.jpg", MoTa = "Mực ống tươi ướp sa tế cay nồng nướng trên than hồng." },
                new() { TenMon = "Ốc Hương Rang Muối Ớt", Gia = 260000, Loai = "Food", HinhAnh = "oc.jpg", MoTa = "Ốc hương giòn ngọt rang muối ớt cay mặn kích thích vị giác." },
                new() { TenMon = "Sashimi Hải Sản Tươi", Gia = 390000, Loai = "Food", HinhAnh = "sashimi.jpg", MoTa = "Đĩa sashimi cá hồi, cá ngừ và hải sản tươi sống chuẩn vị Nhật." },
                new() { TenMon = "Coca Cola", Gia = 15000, Loai = "Drink", HinhAnh = "coca.jpg", MoTa = "Nước giải khát có ga mát lạnh." },
                new() { TenMon = "Nước Suối Aquafina", Gia = 12000, Loai = "Drink", HinhAnh = "aquafina.jpg", MoTa = "Nước tinh khiết đóng chai 500ml." },
                new() { TenMon = "Nước Cam Ép Tươi", Gia = 45000, Loai = "Drink", HinhAnh = "nuoccam.jpg", MoTa = "Cam tươi vắt nguyên chất giàu vitamin C." },
                new() { TenMon = "Bia Heineken", Gia = 30000, Loai = "Drink", HinhAnh = "ken.jpg", MoTa = "Bia Heineken ướp lạnh sảng khoái." },
                new() { TenMon = "Bia Tiger", Gia = 25000, Loai = "Drink", HinhAnh = "tiger.jpg", MoTa = "Bia Tiger lon ướp lạnh." },
            };

            var toAdd = defaultDishes.Where(d => !existingNames.Contains(d.TenMon)).ToList();
            if (toAdd.Count > 0)
            {
                await dbContext.MonAns.AddRangeAsync(toAdd);
                await dbContext.SaveChangesAsync();
            }
        }
    }
}

using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace web_DACS.Data.Migrations
{
    /// <inheritdoc />
    public partial class AddTongTienToDatBan : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.AddColumn<decimal>(
                name: "TongTien",
                table: "DatBans",
                type: "decimal(18,2)",
                nullable: true);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropColumn(
                name: "TongTien",
                table: "DatBans");
        }
    }
}

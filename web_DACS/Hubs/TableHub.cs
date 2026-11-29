using Microsoft.AspNetCore.SignalR;

namespace web_DACS.Hubs
{
    /// <summary>
    /// SignalR Hub xử lý realtime cập nhật trạng thái bàn ăn.
    /// Client kết nối và lắng nghe sự kiện "TableStatusChanged".
    /// </summary>
    public class TableHub : Hub
    {
        // Không cần phương thức phía server vì server chỉ push → client
        // Client gọi hub này qua IHubContext<TableHub> inject vào service
    }
}

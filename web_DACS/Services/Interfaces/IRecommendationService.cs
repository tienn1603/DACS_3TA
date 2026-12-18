namespace web_DACS.Services.Interfaces
{
    public class ChatHistoryTurnDto
    {
        public string Role { get; set; } = "user";
        public string Content { get; set; } = string.Empty;
        public List<int>? MonAnIds { get; set; }
    }

    public interface IRecommendationService
    {
        /// <summary>
        /// Lấy danh sách món ăn gợi ý (gọi FastAPI, có fallback về SQL Server nếu FastAPI lỗi/tắt).
        /// </summary>
        Task<ApiResponse> GetRecommendationsAsync(string? userId, List<int> selectedMonAnIds, int topK = 5);

        /// <summary>
        /// Chatbot gợi ý món ăn theo câu nhắn tiếng Việt & ngữ cảnh hội thoại (gọi FastAPI /chat/recommend, có fallback DB).
        /// </summary>
        Task<ApiResponse> ChatRecommendAsync(
            string message,
            string? userId,
            List<int> cartMonAnIds,
            int topK = 6,
            List<ChatHistoryTurnDto>? chatHistory = null);
    }
}

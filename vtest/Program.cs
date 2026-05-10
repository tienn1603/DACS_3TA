using System.Security.Cryptography;
using System.Text;

var secret = "KBSFXL0TLY4HU7D3BUBHPWRT6LA1AT8T";
var txnRef = "5920260509145608703";
var createDate = "20260509145608";
var expireDate = "20260509165608";

var hashData = $"vnp_Amount=75000000&vnp_Command=pay&vnp_CreateDate={createDate}&vnp_CurrCode=VND&vnp_ExpireDate={expireDate}&vnp_IpAddr=127.0.0.1&vnp_Locale=vn&vnp_OrderInfo=Thanh toan dat ban 59&vnp_OrderType=other&vnp_ReturnUrl=http://localhost:5188/api/VNPay/Return&vnp_TmnCode=PL1PNO4H&vnp_TxnRef={txnRef}&vnp_Version=2.1.0";

Console.WriteLine("=== HashData ===");
Console.WriteLine(hashData);
Console.WriteLine();
Console.WriteLine($"HashData length: {hashData.Length}");
Console.WriteLine();

Console.WriteLine("=== HMACSHA512 ===");
using (var hmac = new HMACSHA512(Encoding.UTF8.GetBytes(secret)))
{
    var hash = hmac.ComputeHash(Encoding.UTF8.GetBytes(hashData));
    Console.WriteLine(Convert.ToHexString(hash).ToLowerInvariant());
}

Console.WriteLine();
Console.WriteLine("=== Kiem tra tung ky tu trong hashData ===");
for (int i = 0; i < hashData.Length; i++)
{
    if (hashData[i] < 32 || hashData[i] > 126)
    {
        Console.WriteLine($"  Vi tri {i}: byte={(int)hashData[i]}");
    }
}
Console.WriteLine("  (neu khong co output nao thi moi ky tu deu la ASCII thong thuong)");

Console.WriteLine();
Console.WriteLine("=== So sanh voi server ===");
Console.WriteLine("Server tao ra:   f3d3f0dcd465a9774f87a1768d1940e073805d9cc3b2fad034317e174fb9a67dc004ab9ad4f390b59c85b877dc3dce0e1a056cb43f163d301b068d68feb72f54");

using System.IO;
using SampleSolution.CoreLib;

namespace SampleSolution.AppService;

public sealed class OrderProcessor
{
    private readonly OrderRepository _repo;

    public OrderProcessor(OrderRepository repo)
    {
        _repo = repo;
    }

    public string GetCustomerCodeUnsafe(int orderId)
    {
        var order = _repo.FindOrderById(orderId);
        return order.CustomerCode;
    }

    public string GetCustomerCodeSafe(int orderId)
    {
        var order = _repo.FindOrderById(orderId);
        if (order is null)
        {
            return string.Empty;
        }
        return order.CustomerCode;
    }

    public void ExportReceiptUnsafe(string outputPath, string text)
    {
        var writer = new StreamWriter(outputPath);
        writer.WriteLine(text);
    }
}

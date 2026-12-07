using System.Collections.Generic;

namespace SampleSolution.CoreLib;

public sealed class OrderRecord
{
    public int Id { get; init; }
    public string CustomerCode { get; init; } = string.Empty;
}

public sealed class OrderRepository
{
    private readonly Dictionary<int, OrderRecord> _orders = new();

    public void Save(OrderRecord order)
    {
        _orders[order.Id] = order;
    }

    public OrderRecord? FindOrderById(int id)
    {
        return _orders.TryGetValue(id, out var found) ? found : null;
    }
}

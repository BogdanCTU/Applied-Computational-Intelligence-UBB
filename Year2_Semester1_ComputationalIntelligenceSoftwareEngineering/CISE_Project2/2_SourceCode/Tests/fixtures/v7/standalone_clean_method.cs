public async Task<int> ProcessFileSafeAsync(string? path)
{
    if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
    {
        return 0;
    }
    using var reader = new StreamReader(path);
    var first = await reader.ReadLineAsync();
    return first?.Length ?? 0;
}

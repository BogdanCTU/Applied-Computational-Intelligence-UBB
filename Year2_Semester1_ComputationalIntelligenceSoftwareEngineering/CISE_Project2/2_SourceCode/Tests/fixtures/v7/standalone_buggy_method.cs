public async Task<int> ProcessFileLeakyAsync(string path)
{
    var reader = new StreamReader(path);
    var first = await reader.ReadLineAsync();
    return first.Length;
}

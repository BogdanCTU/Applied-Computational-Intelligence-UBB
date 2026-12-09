#nullable enable
using System;
using System.IO;

namespace CoreLib;

public sealed class ManagedHandle : IDisposable
{
    private readonly MemoryStream _buffer = new();
    public bool Disposed { get; private set; }

    public int ReadLength() => (int)_buffer.Length;

    public void Dispose()
    {
        if (!Disposed)
        {
            _buffer.Dispose();
            Disposed = true;
        }
    }
}

public static class ResourceFactory
{
    public static ManagedHandle OpenHandle() => new ManagedHandle();
}

public static class CleanupHelper
{
    public static void DisposeHandle(ManagedHandle handle)
    {
        handle.Dispose();
    }
}

public class BaseRepository
{
    protected string? _cachedToken;
}

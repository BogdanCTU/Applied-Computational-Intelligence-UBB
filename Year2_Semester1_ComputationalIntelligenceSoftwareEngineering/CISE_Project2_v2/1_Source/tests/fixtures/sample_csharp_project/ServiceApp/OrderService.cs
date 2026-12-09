#nullable enable
using System;
using System.IO;
using CoreLib;

namespace ServiceApp;

public class OrderService : BaseRepository
{
    public int BuggyFactoryLeak()
    {
        var handle = ResourceFactory.OpenHandle();
        return handle.ReadLength();
    }

    public int CleanHelperDisposed()
    {
        var handle = ResourceFactory.OpenHandle();
        int len = handle.ReadLength();
        CleanupHelper.DisposeHandle(handle);
        return len;
    }

    public int TargetNullableParam(string? payload)
    {
        if (payload == null) throw new ArgumentNullException(nameof(payload));
        return payload.Length;
    }

    public void CallerPassesNull()
    {
        TargetNullableParam(null);
    }

    public int BuggyNullableFieldRead()
    {
        return _cachedToken.Length;
    }
}

public class BuggyFieldLeak
{
    private MemoryStream? _stream;

    public void Initialize()
    {
        _stream = new MemoryStream();
    }
}

public sealed class CleanDisposableHolder : IDisposable
{
    private MemoryStream? _stream;

    public void Initialize()
    {
        _stream = new MemoryStream();
    }

    public void Dispose()
    {
        _stream?.Dispose();
    }
}

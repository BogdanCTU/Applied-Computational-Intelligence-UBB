using System;
using System.IO;

namespace Fixtures.V7.Classes
{
    public sealed class SafeFileCache : IDisposable
    {
        private readonly StreamWriter _writer = new StreamWriter("cache.log");
        private string _cachedHeader = string.Empty;

        public SafeFileCache(string initialHeader)
        {
            _cachedHeader = initialHeader ?? string.Empty;
        }

        public void AppendLine(string line)
        {
            _writer.WriteLine(line);
        }

        public int HeaderLength()
        {
            return _cachedHeader.Length;
        }

        public void Dispose()
        {
            _writer.Dispose();
        }
    }
}

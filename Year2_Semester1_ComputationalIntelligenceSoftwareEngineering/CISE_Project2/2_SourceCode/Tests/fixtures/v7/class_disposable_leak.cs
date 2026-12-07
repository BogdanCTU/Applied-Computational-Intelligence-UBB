using System.IO;

namespace Fixtures.V7.Classes
{
    public class LeakyFileCache
    {
        private readonly StreamWriter _writer = new StreamWriter("cache.log");
        private string? _cachedHeader;

        public void AppendLine(string line)
        {
            _writer.WriteLine(line);
        }

        public int HeaderLength()
        {
            return _cachedHeader.Length;
        }
    }
}

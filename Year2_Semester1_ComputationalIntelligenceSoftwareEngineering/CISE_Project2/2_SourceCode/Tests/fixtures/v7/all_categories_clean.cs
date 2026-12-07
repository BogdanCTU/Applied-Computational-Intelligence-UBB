using System;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;

namespace Fixtures.V7.Categories
{
    public class AllCategoriesClean
    {
        public int NullDerefSafe(object? raw)
        {
            if (raw is not string str)
            {
                return 0;
            }
            return str.Length;
        }

        public string ResourceLeakSafe(string path)
        {
            using var sr = new StreamReader(path);
            return sr.ReadToEnd();
        }

        public int BoundarySafe(int[] items)
        {
            int sum = 0;
            for (int i = 0; i < items.Length; i++)
            {
                sum += items[i];
            }
            return sum;
        }

        public async Task<int> AsyncConcurrencySafe(Task<int> work)
        {
            await Task.Yield();
            return await work.ConfigureAwait(false);
        }

        public void ExceptionHandlingSafe(string input)
        {
            try
            {
                int.Parse(input);
            }
            catch (FormatException)
            {
                throw;
            }
        }

        public string LogicDefectSafe(string text)
        {
            return text.Replace("a", "b");
        }
    }
}

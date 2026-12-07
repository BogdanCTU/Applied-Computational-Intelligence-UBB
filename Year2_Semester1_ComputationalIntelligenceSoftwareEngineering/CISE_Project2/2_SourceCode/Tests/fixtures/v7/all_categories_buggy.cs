using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;

namespace Fixtures.V7.Categories
{
    public class AllCategoriesBuggy
    {
        public int NullDerefBug(object raw)
        {
            var str = raw as string;
            return str.Length;
        }

        public string ResourceLeakBug(string path)
        {
            var sr = new StreamReader(path);
            return sr.ReadToEnd();
        }

        public int BoundaryBug(int[] items)
        {
            int sum = 0;
            for (int i = 0; i <= items.Length; i++)
            {
                sum += items[i];
            }
            return sum;
        }

        public async Task<int> AsyncConcurrencyBug(Task<int> work)
        {
            await Task.Yield();
            return work.Result;
        }

        public void ExceptionHandlingBug(string input)
        {
            try
            {
                int.Parse(input);
            }
            catch (Exception ex)
            {
                throw ex;
            }
        }

        public string LogicDefectBug(string text)
        {
            text.Replace("a", "b");
            return text;
        }
    }
}

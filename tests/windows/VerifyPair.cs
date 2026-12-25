// Read the resources from the compiled wizard without running it or opening any disk.
using System;
using System.IO;
using System.Reflection;
using System.Text;

namespace Blasto.Setup
{
    static class VerifyPair
    {
        static int Main(string[] args)
        {
            try
            {
                Refused.Check(args.Length == 1, "Expected the local setup file.");
                string path = Path.GetFullPath(args[0]);
                Assembly wizard = Assembly.ReflectionOnlyLoadFrom(path);
                Refused.Check(wizard.GetName().Name == "BlastoSetup", "Unexpected assembly.");
                using (Stream mark = wizard.GetManifestResourceStream("blasto.mark"))
                    Refused.Check(mark != null && mark.Length > 0, "Missing branding.");
                string line;
                using (Stream record = wizard.GetManifestResourceStream("blasto.media"))
                {
                    Refused.Check(record != null && record.Length < 128, "Missing media identity.");
                    using (var reader = new StreamReader(record, Encoding.ASCII, false))
                        line = reader.ReadToEnd();
                }
                var media = new Media(Path.GetDirectoryName(path), line);
                using (media.Open()) Console.Write(line);
                return 0;
            }
            catch (Exception error)
            {
                Console.Error.WriteLine(error.Message);
                return 1;
            }
        }
    }
}

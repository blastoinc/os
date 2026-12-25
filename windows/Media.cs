using System;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace Blasto.Setup
{
    // Only a paired build has an embedded manifest. This is a local consistency
    // check for developers. Anyone who replaces the EXE can replace the digest.
    sealed class Media
    {
        internal readonly string Arch, Edition;
        internal readonly string PathName, Digest;
        internal Media(string directory, string line)
        {
            Match m = Regex.Match(line, @"\Ablasto-dual-v1 (amd64|arm64) (core|desktop) ([0-9a-f]{64})\n?\z");
            Refused.Check(m.Success, "This setup file has no compatible Blasto installation image.");
            Arch = m.Groups[1].Value;
            Edition = m.Groups[2].Value;
            Digest = m.Groups[3].Value;
            PathName = Path.Combine(directory, "blasto-" + Edition + "-" + Arch + ".iso");
        }

        internal static Media Paired()
        {
            Assembly app = typeof(Media).Assembly;
            using (Stream stream = app.GetManifestResourceStream("blasto.media"))
            {
                Refused.Check(stream != null, "Read-only build. Use the setup program from a complete dual-boot kit.");
                using (var reader = new StreamReader(stream, Encoding.ASCII))
                    return new Media(Path.GetDirectoryName(app.Location), reader.ReadToEnd());
            }
        }

        internal FileStream Open()
        {
            var input = File.Open(PathName, FileMode.Open, FileAccess.Read, FileShare.Read);
            try
            {
                using (SHA256 sha = SHA256.Create())
                {
                    string actual = BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
                    Refused.Check(actual == Digest && input.Length > 0, "The ISO changed. Extract a fresh matching kit.");
                }
                return input;
            }
            catch { input.Dispose(); throw; }
        }
    }
}

// Check requests and provider responses on synthetic data. Never open the Windows API here.
using System;
using System.IO;
using System.Security.Cryptography;
using Blasto.Vm;

static class ExportProbe
{
    static void Exercise(int scenario)
    {
        const string name = "blasto-core-amd64.vhdx";
        string path = @"C:\VMs\" + name;
        byte[] sample = { 0xaa, 0x00, 0x55 };
        string digest;
        using (var sha = SHA256.Create())
            digest = BitConverter.ToString(sha.ComputeHash(sample)).Replace("-", "").ToLowerInvariant();
        ulong expected = 24UL << 30, actual = expected;
        uint block = 2097152, sector = 512, subtype = 3, loaded = 0;
        switch (scenario)
        {
            case 0: break;
            case 1: path = @"D:\Local VMs\blasto-desktop-amd64.vhdx"; digest = digest.ToUpperInvariant(); break;
            case 2: path = @"\\server\VMs\" + name; break;
            case 3: path = @"\\.\PhysicalDrive0"; break;
            case 4: path = @"C:" + name; break;
            case 5: path = @"C:\VMs\..\" + name; break;
            case 6: path = @"C:\VMs \" + name; break;
            case 7: path = @"C:\VMs.\" + name; break;
            case 8: path = @"C:\VMs\\" + name; break;
            case 9: path = @"C:\VMs/" + name; break;
            case 10: path += ":stream"; break;
            case 11: path = path.Replace("amd64", "arm64"); break;
            case 12: path = path.Replace("core", "custom"); break;
            case 13: digest = digest.Substring(1); break;
            case 14: digest += "\n"; break;
            case 15: digest = new string('g', 64); break;
            case 16: sample[1]++; break;
            case 17: expected = actual = 0; break;
            case 18: expected = actual = 511; break;
            case 19: expected = actual = 512; break;
            case 20: expected = actual = 64UL << 40; break;
            case 21: expected = actual = (64UL << 40) + 512; break;
            case 22: actual -= 512; break;
            case 23: actual += 512; break;
            case 24: block = 1 << 20; break;
            case 25: sector = 4096; break;
            case 26: subtype = 2; break;
            case 27: subtype = 4; break;
            case 28: loaded = 1; break;
            case 29: path = @"C:\VMs:stream\" + name; break;
            default: throw new ArgumentOutOfRangeException();
        }
        ExportDisk.Request(path, digest, expected);
        using (var data = new MemoryStream(sample, false))
            ExportDisk.VerifyHash(data, digest);
        ExportDisk.Geometry(expected, actual, block, sector, subtype, loaded);
    }

    static void Main(string[] args)
    {
        try
        {
            Exercise(int.Parse(args[0]));
            Console.WriteLine(1);
        }
        catch (InvalidDataException)
        {
            Console.WriteLine(0);
        }
    }
}

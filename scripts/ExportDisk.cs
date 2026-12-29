// Inspect a powered-off Blasto export. Never attach a virtual disk or open a parent.
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using Microsoft.Win32.SafeHandles;

namespace Blasto.Vm
{
    public static class ExportDisk
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Storage
        {
            public uint Device;
            public Guid Vendor;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct Options
        {
            public uint Version;
            public uint RWDepth;
        }

        // virtdisk.h, GET_VIRTUAL_DISK_INFO. Use only Size, ProviderSubtype and IsLoaded.
        [StructLayout(LayoutKind.Explicit, Size = 32)]
        struct Info
        {
            [FieldOffset(0)] public uint Version;
            [FieldOffset(8)] public ulong VirtualSize;
            [FieldOffset(8)] public uint Value;
            [FieldOffset(24)] public uint BlockSize;
            [FieldOffset(28)] public uint SectorSize;
        }

        [DllImport("virtdisk.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        static extern int OpenVirtualDisk(ref Storage type, string path, uint access,
            uint flags, ref Options options, out SafeFileHandle handle);

        [DllImport("virtdisk.dll", ExactSpelling = true)]
        [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
        static extern int GetVirtualDiskInformation(SafeFileHandle handle, ref uint length,
            ref Info info, IntPtr used);

        static Info Read(SafeFileHandle disk, uint version)
        {
            uint size = (uint)Marshal.SizeOf(typeof(Info));
            var info = new Info { Version = version };
            int error = GetVirtualDiskInformation(disk, ref size, ref info, IntPtr.Zero);
            if (error != 0) throw new Win32Exception(error);
            return info;
        }

        internal static void Request(string path, string digest, ulong bytes)
        {
            if (path == null || !Regex.IsMatch(path, @"\A[A-Za-z]:\\") ||
                path.IndexOfAny(new char[] { '/', ':', '\0' }, 2) >= 0)
                throw new InvalidDataException("Use a full local Windows path.");
            string[] parts = path.Substring(3).Split('\\');
            foreach (string part in parts)
                if (part.Length == 0 || part.EndsWith(".") || part.EndsWith(" "))
                    throw new InvalidDataException("Use a direct path without aliases.");
            string name = parts[parts.Length - 1];
            if (name != "blasto-core-amd64.vhdx" && name != "blasto-desktop-amd64.vhdx")
                throw new InvalidDataException("Keep the original x86-64 VHDX export name.");
            if (digest == null || !Regex.IsMatch(digest, @"\A[A-Fa-f0-9]{64}\z"))
                throw new InvalidDataException("Supply the SHA-256 from the builder.");
            if (bytes == 0 || bytes % 512 != 0 || bytes > (64UL << 40))
                throw new InvalidDataException("Supply the exported virtual size in bytes.");
        }

        internal static void VerifyHash(Stream stream, string digest)
        {
            using (var sha = SHA256.Create())
            {
                string actual = BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "");
                if (!String.Equals(actual, digest, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("VHDX checksum mismatch.");
            }
        }

        internal static void Geometry(ulong expected, ulong actual, uint block, uint sector,
                                      uint subtype, uint loaded)
        {
            if (loaded != 0) throw new InvalidDataException("The virtual disk is attached.");
            if (subtype != 3 || block != 2097152 || sector != 512)
                throw new InvalidDataException("Expected a dynamic export with 2 MiB blocks and 512-byte sectors.");
            if (actual != expected) throw new InvalidDataException("VHDX virtual size mismatch.");
        }

        public static void Check(string path, string digest, ulong bytes)
        {
            Request(path, digest, bytes);
            if (Environment.OSVersion.Platform != PlatformID.Win32NT || !Environment.Is64BitProcess)
                throw new PlatformNotSupportedException("Use 64-bit Windows PowerShell.");
            if (Path.GetFullPath(path) != path || new DriveInfo(path.Substring(0, 3)).DriveType != DriveType.Fixed)
                throw new InvalidDataException("Copy the export to a fixed local drive.");
            string prefix = path.Substring(0, 3);
            foreach (string part in path.Substring(3).Split('\\'))
            {
                prefix = Path.Combine(prefix, part);
                if ((File.GetAttributes(prefix) & FileAttributes.ReparsePoint) != 0)
                    throw new InvalidDataException("Copy the export outside links and junctions.");
            }

            using (var file = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                VerifyHash(file, digest);
                var type = new Storage {
                    Device = 3, // VIRTUAL_STORAGE_TYPE_DEVICE_VHDX
                    Vendor = new Guid("ec984aec-a0f9-47e9-901f-71415a66345b")
                };
                var options = new Options { Version = 1, RWDepth = 0 };
                const uint getInfo = 0x00080000, noParents = 1;
                SafeFileHandle disk;
                int error = OpenVirtualDisk(ref type, path, getInfo, noParents, ref options, out disk);
                if (error != 0) throw new Win32Exception(error);
                using (disk)
                {
                    var size = Read(disk, 1);
                    Geometry(bytes, size.VirtualSize, size.BlockSize, size.SectorSize,
                             Read(disk, 7).Value, Read(disk, 13).Value);
                }
            }
        }
    }
}

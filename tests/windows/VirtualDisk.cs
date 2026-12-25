// Compiled exclusively into the test binary. Accept exactly one matching
// file-backed VHDX, never a system disk, and no requests for arbitrary writes.
using System;
using System.Linq;
using System.Management;

namespace Blasto.Setup
{
    sealed partial class WindowsStorage
    {
        sealed class VirtualDisk : IStorage
        {
            readonly Guid guid;
            internal VirtualDisk(Guid id) { guid = id; }

            ManagementObject SelectFile()
            {
                var all = Query(Storage, "SELECT * FROM MSFT_Disk WHERE BusType=15 AND IsBoot=FALSE AND IsSystem=FALSE");
                return all.Single(d => Id(d, "Guid") == guid && Field<ulong>(d, "Size") == 96 * Disk.GiB);
            }

            public Disk Read()
            {
                using (var disk = SelectFile()) return Inspect(disk, "amd64", false);
            }

            public void Create(Disk expected, Guid type, ulong start, ulong length)
            {
                using (var disk = SelectFile()) CreateOn(disk, expected, type, start, length, false);
            }
        }

        static void Main(string[] args)
        {
            var provider = new VirtualDisk(Guid.Parse(args.Single()));
            Disk before = provider.Read();
            Reservation plan = before.Plan(32);
            if (plan.Start != 50 * Disk.GiB) throw new InvalidOperationException("Wrong VHD space.");
            Disk after = plan.Commit(provider, true, plan.Phrase);
            if (!after.Ready || after.Code != provider.Read().Code || after.Parts.Length != 6)
                throw new InvalidOperationException("VHD readback failed.");
            Console.WriteLine("Windows Storage created and re-read both reservations, preserving the existing partitions.");
        }
    }
}

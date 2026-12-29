// Compiled exclusively into the test binary. Accept exactly one matching
// file-backed VHDX, never a system disk, and no requests for arbitrary writes.
using System;
using System.IO;
using System.Linq;
using System.Management;

namespace Blasto.Setup
{
    sealed partial class WindowsStorage
    {
        sealed class VirtualDisk : IStorage
        {
            readonly Guid guid;
            readonly string targetCpu;
            internal VirtualDisk(Guid id, string arch) { guid = id; targetCpu = arch; }

            ManagementObject SelectFile()
            {
                var all = Query(Storage, "SELECT * FROM MSFT_Disk WHERE BusType=15 AND IsBoot=FALSE AND IsSystem=FALSE");
                return all.Single(d => Id(d, "Guid") == guid && Field<ulong>(d, "Size") == 96 * Disk.GiB);
            }

            internal void CheckLetter()
            {
                using (var disk = SelectFile())
                using (var p = Query(Storage,
                    "SELECT * FROM MSFT_Partition WHERE DiskNumber=" + Field<uint>(disk, "Number"))
                    .Single(d => Id(d, "GptType") == Partition.Data))
                {
                    char letter = Field<char>(p, "DriveLetter");
                    if (letter < 'D' || letter > 'Z')
                        throw new InvalidOperationException("Expected a test drive letter.");
                }
            }

            public Disk Read()
            {
                using (var disk = SelectFile()) return Inspect(disk, targetCpu, false);
            }

            public void Create(Disk expected, Guid type, ulong start, ulong length)
            {
                using (var disk = SelectFile()) CreateOn(disk, expected, type, start, length, false);
            }
        }

        static void Main(string[] args)
        {
            ushort process;
            string arch = NativeCpu(out process);
            if (arch == null || process != 0 || !Environment.Is64BitProcess)
                throw new InvalidOperationException("Expected a native 64-bit Windows test process.");
            if (args.Length == 1 && args[0] == "architecture")
            {
                Console.WriteLine(arch);
                return;
            }
            if (args.Length == 1 && args[0] == "guest")
            {
                if (!RecognizedGuest("Microsoft Corporation", "Virtual Machine") ||
                    RecognizedGuest("Microsoft Corporation", "Surface Pro") ||
                    RecognizedGuest(null, "Virtual Machine") ||
                    RecognizedGuest("Example Computer", "Virtual Machine") ||
                    RecognizedGuest("VMware, Inc.", "VMware20,1\n"))
                    throw new InvalidOperationException("Unexpected Windows VM policy result.");
                Console.WriteLine(ReadGuest() ? "recognized" : "unrecognized");
                return;
            }
            if (args.Length != 4 || args[2] != arch || (args[1] != "before" && args[1] != "reserve") ||
                (args[3] != "aligned" && args[3] != "shared"))
                throw new InvalidOperationException("Expected the test disk, stage, native CPU and placement.");
            var provider = new VirtualDisk(Guid.Parse(args[0]), arch);
            provider.CheckLetter();
            Disk before = provider.Read();
            ulong offset = args[3] == "shared" ? Disk.MiB : 0UL;
            if (before.Find(Partition.Data).Start != Disk.GiB + offset)
                throw new InvalidOperationException("Wrong NTFS offset.");
            Reservation plan = before.Plan(32);
            if (args[1] == "before")
            {
                if (plan.Fits || before.Find(Partition.Data).Size != 91 * Disk.GiB)
                    throw new InvalidOperationException("Expected a full VHDX.");
                try
                {
                    plan.Commit(provider, true, plan.Phrase);
                    throw new InvalidOperationException("Reserved space on a full VHDX.");
                }
                catch (Refused)
                {
                    if (provider.Read().Record != before.Record)
                        throw new InvalidOperationException("Changed the disk after refusal.");
                }
                Console.WriteLine("Setup refused the full VHDX and kept its original layout.");
                return;
            }
            if (!plan.Fits || plan.Start != 58 * Disk.GiB + offset || before.Find(Partition.Data).Size != 57 * Disk.GiB)
                throw new InvalidOperationException("Wrong VHDX space.");
            Disk after = plan.Commit(provider, true, plan.Phrase);
            if (!after.Ready || after.Code != provider.Read().Code || after.Parts.Length != 6)
                throw new InvalidOperationException("VHD readback failed.");
            using (var file = new FileStream(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "handoff-" + args[3] + ".txt"),
                                              FileMode.CreateNew, FileAccess.Write))
            using (var writer = new StreamWriter(file, System.Text.Encoding.ASCII))
                writer.WriteLine(after.Code);
            Console.WriteLine("Windows Storage created and re-read both reservations, preserving the existing partitions.");
        }
    }
}

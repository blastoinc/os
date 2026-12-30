// Offline provider for measuring the same code that the Windows UI calls.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;

namespace Blasto.Setup
{
    sealed class Probe : IStorage
    {
        const ulong GiB = Disk.GiB, MiB = Disk.MiB;
        readonly int scenario;
        readonly string cpu;
        internal readonly List<Partition> parts;
        ulong capacity = 256 * GiB;
        int attempts;

        static Guid Key(int i)
        {
            return new Guid("55555555-0000-4000-b000-" + i.ToString("D12"));
        }

        internal Probe(string arch, int test)
        {
            cpu = arch;
            scenario = test;
            ulong gap = test == 3 ? 32 * GiB : test == 4 ? 32 * GiB - 512 : test == 5 ? 24 * GiB : 0;
            ulong start = test == 6 ? 80 * GiB : GiB;
            ulong end = start + 48 * GiB;
            parts = new List<Partition> {
                new Partition(Partition.Efi, Key(1), MiB, 260 * MiB),
                new Partition(Partition.Msr, Key(2), 261 * MiB, 16 * MiB),
                new Partition(Partition.Data, Key(3), start, end - start),
                new Partition(Partition.Recovery, Key(4), end + gap, GiB)
            };
            if (test >= 3 && test <= 6) capacity = end + gap + (test == 5 ? 24UL : 2UL) * GiB;
            switch (test)
            {
                case 60:
                case 61:
                case 62:
                case 63:
                    // A small trailing recovery partition can begin within the final MiB.
                    // Use a sector-aligned capacity to distinguish the exact fit from it.
                    ulong targetEnd = end + (test == 63 ? 33UL : 32UL) * GiB;
                    capacity = targetEnd + MiB - (test == 61 ? 0UL : 512UL);
                    if (test != 63) parts.RemoveAt(3);
                    if (test != 62)
                        parts.Add(new Partition(Partition.Recovery, Key(5), targetEnd, MiB / 4));
                    break;
                case 13: parts.Add(new Partition(Partition.Recovery, Key(5), start, GiB)); break;
                case 14: parts.Add(new Partition(Partition.Recovery, Key(3), 100 * GiB, GiB)); break;
                case 15: parts.Add(new Partition(Key(9), Key(5), 100 * GiB, GiB)); break;
                case 16: parts.Add(new Partition(Partition.Data, Key(5), 100 * GiB, GiB)); break;
                case 17: parts.RemoveAt(0); break;
                case 18: parts.RemoveAt(1); break;
                case 19: parts.Add(new Partition(Partition.Recovery, Key(5), 100 * GiB, ulong.MaxValue)); break;
                case 28: parts.Add(new Partition(Partition.Boot, Key(5), 100 * GiB, Disk.BootBytes)); break;
                case 29: parts.Add(new Partition(Partition.Root, Key(6), 100 * GiB, 32 * GiB - Disk.BootBytes)); break;
                case 46:
                case 47:
                    ulong sector = test == 46 ? 34UL : 33UL;
                    parts[0] = new Partition(Partition.Efi, Key(1), 48 * MiB, 256 * MiB);
                    parts[1] = new Partition(Partition.Msr, Key(2), sector * 512, 16 * MiB - sector * 512);
                    break;
                case 31: parts.Add(new Partition(Partition.Recovery, Key(5), 84 * GiB, GiB)); break;
            }
        }

        Disk Snapshot(bool fresh)
        {
            return new Disk(scenario == 21 ? "x86" : cpu, fresh && scenario == 12 ? "other" : "disk",
                fresh && scenario == 11 ? 3U : 0U, scenario == 20 ? Guid.Empty : Key(0), capacity, parts);
        }

        public Disk Read() { return Snapshot(true); }

        public void Create(Disk expected, Guid type, ulong start, ulong size)
        {
            attempts++;
            if (!expected.SameDevice(Read()) || expected.Record != Read().Record) throw new Exception("stale write");
            if (scenario == 24 || (attempts == 2 && scenario == 25)) throw new Refused("failed create");
            if (scenario == 22 || (scenario == 26 && attempts == 2)) start += MiB;
            if (scenario == 23) parts[2] = new Partition(Partition.Data, Key(3), GiB, 47 * GiB);
            parts.Add(new Partition(type, Key(10 + attempts), start, size));
        }

        int CheckMedia(string directory)
        {
            byte[] data = scenario == 37 ? new byte[0] : new byte[] { 42, 9, 8 };
            string hash;
            using (SHA256 sha = SHA256.Create())
                hash = BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "").ToLowerInvariant();
            var media = new Media(directory, "blasto-dual-v1 " + (scenario == 36 ? "x86" : cpu) +
                (scenario == 34 ? " ../other " : " desktop ") + hash);
            string file = Path.Combine(directory, "blasto-desktop-" + cpu + ".iso");
            if (scenario != 35)
                File.WriteAllBytes(file, scenario == 33 ? new byte[] { 42, 9, 7 } : data);
            try { using (media.Open()) return 5; }
            catch (FileNotFoundException) { if (scenario == 35) return 0; throw; }
        }

        int Measure(string directory)
        {
            try
            {
                if (scenario >= 100)
                {
                    string[,] guests = {
                        { "Microsoft Corporation", "Virtual Machine" },
                        { "VMware, Inc.", "VMware Virtual Platform" },
                        { "VMware, Inc.", "VMware20,1" },
                        { "  VMware, Inc.   ", "VMware7,1 " },
                        { "Parallels International GmbH", "Parallels Virtual Platform" },
                        { "Parallels International GmbH", "Parallels ARM Virtual Machine" },
                        { "Parallels Software International Inc.", "Parallels Virtual Platform" },
                        { "Oracle Corporation", "VirtualBox" },
                        { "innotek GmbH", "VirtualBox" },
                        { "QEMU", "Standard PC (Q35 + ICH9, 2009)" },
                        { "QEMU", "Standard PC (i440FX + PIIX, 1996)" },
                        { "QEMU", "QEMU Virtual Machine" },
                        { "QEMU", "KVM Virtual Machine" },
                        { "Example Computer", "Notebook" },
                        { "Microsoft Corporation", "Surface Pro" },
                        { "Example Computer", "Virtual Machine" },
                        { "VMware, Inc.", "Virtual Machine" },
                        { null, "VirtualBox" },
                        { "QEMU", null },
                        { "  ", "Virtual Machine" },
                        { "VMware, Inc.", "" },
                        { "Virtual", "Virtual Machine" },
                        { "QEMU", "Standard PC" },
                        { "Parallels International GmbH", "Parallels Virtual Platform PC" },
                        { "Microsoft Corporation Plus", "Virtual Machine" },
                        { "VMware, Inc.", "VMware20" },
                        { "VMware, Inc.", "VMware20,1\n" },
                        { "VMware, Inc.", "VMware9999,1" },
                        { "VMware, Inc.", "VMware２0,1" },
                        { "Oracle Corporation", "VirtualBox\u0000other" },
                    };
                    int row = scenario - 100;
                    new WindowsStorage.Conditions {
                        VirtualGuest = WindowsStorage.RecognizedGuest(guests[row, 0], guests[row, 1]),
                        Native = cpu, CleanNTFS = true, Admin = true, SupportedWindows = true,
                        FullShutdown = true, SecureBootOff = true, Uefi = true, Decrypted = true
                    }.Require(cpu);
                    return 6;
                }
                if (scenario >= 51 && scenario <= 56)
                {
                    ushort[] machines = { 0x8664, 0xaa64, 0x014c, 0x01c4, 0, 0xffff };
                    int index = scenario - 51;
                    if (index < 2 && cpu == "arm64") index = 1 - index;
                    Refused.Check(WindowsStorage.Architecture(machines[index]) == cpu, "wrong machine");
                    return 6;
                }
                if (scenario >= 48 && scenario <= 50)
                {
                    object status = scenario == 48 ? new ushort[] { 0xd010 } :
                        scenario == 49 ? new ushort[] { 0xd010, 0xd011 } : null;
                    Refused.Check(WindowsStorage.Online(status), "offline");
                    return 6;
                }
                if ((scenario >= 38 && scenario <= 45) || scenario == 59)
                {
                    new WindowsStorage.Conditions {
                        Decrypted = scenario != 38, FullShutdown = scenario != 39, Uefi = scenario != 40,
                        SecureBootOff = scenario != 41, Native = scenario == 42 ? (cpu == "amd64" ? "arm64" : "amd64") : cpu,
                        CleanNTFS = scenario != 43, Admin = scenario != 44, SupportedWindows = true,
                        VirtualGuest = scenario != 59
                    }.Require(cpu);
                    return 6;
                }
                if (scenario >= 32 && scenario <= 37) return CheckMedia(directory);
                Disk original = Snapshot(false);
                Reservation plan = original.Plan(scenario == 1 ? 16 : scenario == 2 ? 128 : scenario == 7 ? 17 : 32);
                if (scenario == 10) parts[2] = new Partition(Partition.Data, Key(8), GiB, 48 * GiB);
                string phrase = scenario == 9 ? "RESERVE" : scenario == 30 ? original.Plan(64).Phrase : plan.Phrase;
                Disk final = plan.Commit(this, scenario != 8, phrase);
                if (attempts != 2 || !final.Ready || final.Boot.Start != plan.Start ||
                    final.Root.End != plan.Start + plan.Bytes) throw new Exception("bad readback");
                Console.WriteLine(final.Record);
                Console.WriteLine(final.Code);
                if (scenario == 27)
                {
                    attempts = 0;
                    if (Read().Code != final.Code || attempts != 0) throw new Exception("bad reuse");
                    return 4;
                }
                return 2;
            }
            catch (Refused) { return attempts == 0 ? 0 : attempts == 1 ? 1 : 3; }
        }

        static void Main(string[] args)
        {
            var probe = new Probe(args[0], int.Parse(args[1]));
            Console.WriteLine(probe.Measure(args[2]));
        }
    }
}

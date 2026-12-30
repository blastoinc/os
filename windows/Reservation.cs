// This file is shared by the Windows UI, the VHD test and the offline policy tests.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

namespace Blasto.Setup
{
    sealed class Refused : Exception
    {
        internal Refused(string message) : base(message) {}
        internal static void Check(bool ok, string message)
        {
            if (!ok) throw new Refused(message);
        }
    }

    sealed class Partition
    {
        internal static readonly Guid Efi = new Guid("c12a7328-f81f-11d2-ba4b-00a0c93ec93b");
        internal static readonly Guid Msr = new Guid("e3c9e316-0b5c-4db8-817d-f92df00215ae");
        internal static readonly Guid Data = new Guid("ebd0a0a2-b9e5-4433-87c0-68b6b72699c7");
        internal static readonly Guid Recovery = new Guid("de94bba4-06d1-4d40-a16a-bfd50179d6ac");
        internal static readonly Guid Boot = new Guid("d8225ec9-1512-4826-9104-05a9376faf34");
        internal static readonly Guid Root = new Guid("622e59a7-8331-4eea-97a4-c3cdb76e9bf5");
        internal readonly Guid Type, Id;
        internal readonly ulong Start, Size;
        internal ulong End { get { return checked(Start + Size); } }

        internal Partition(Guid type, Guid id, ulong start, ulong size)
        {
            Type = type;
            Id = id;
            Start = start;
            Size = size;
        }

        internal string Record
        {
            get { return string.Format(CultureInfo.InvariantCulture, "{0:D}:{1:D}:{2}:{3}", Type, Id, Start, Size); }
        }
    }

    sealed class Disk
    {
        internal const ulong MiB = 1048576, GiB = 1024 * MiB, BootBytes = 128 * MiB;
        internal static readonly int[] Choices = { 16, 32, 64, 128 };
        internal readonly string Cpu, Device;
        internal readonly uint Number;
        internal readonly Guid Id;
        internal readonly ulong Size;
        internal readonly Partition[] Parts;

        internal Disk(string cpu, string device, uint number, Guid id, ulong size, IEnumerable<Partition> parts)
        {
            Cpu = cpu;
            Device = device;
            Number = number;
            Id = id;
            Size = size;
            Parts = parts.OrderBy(p => p.Start).ToArray();
            Validate();
        }

        internal Partition Find(Guid type) { return Parts.SingleOrDefault(p => p.Type == type); }
        internal Partition Boot { get { return Find(Partition.Boot); } }
        internal Partition Root { get { return Find(Partition.Root); } }
        internal bool Ready { get { return Root != null; } }

        void Validate()
        {
            Refused.Check((Cpu == "amd64" || Cpu == "arm64") && !string.IsNullOrWhiteSpace(Device) &&
                Id != Guid.Empty && Size >= 32 * GiB && Size % 512 == 0, "Unknown system disk or CPU.");
            var seen = new HashSet<Guid> { Id, Guid.Empty };
            // Windows may put its MSR at the first usable GPT sector.
            ulong cursor = 34 * 512;
            foreach (Partition p in Parts)
            {
                Refused.Check(seen.Add(p.Id) && p.Start >= cursor && p.Start < Size - 33UL * 512 &&
                    p.Start % 512 == 0 && p.Size > 0 && p.Size % 512 == 0 && p.Size <= Size - 33UL * 512 - p.Start,
                    "A partition overlaps another, has an invalid ID or extends outside the disk.");
                cursor = p.End;
            }
            var types = Parts.Select(p => p.Type).ToList();
            foreach (Guid kind in new[] { Partition.Efi, Partition.Msr, Partition.Data })
                Refused.Check(types.Remove(kind), "Expected a Windows EFI, reserved and C: partition on one GPT disk.");
            types.Remove(Partition.Recovery);
            types.Remove(Partition.Recovery);
            types.Remove(Partition.Boot);
            types.Remove(Partition.Root);
            Refused.Check(types.Count == 0, "Additional or unfamiliar partitions need a manual review.");
            Partition data = Find(Partition.Data);
            Refused.Check(Find(Partition.Efi).Size >= 64 * MiB && Find(Partition.Efi).End <= data.Start &&
                Find(Partition.Msr).End <= data.Start, "Unsupported Windows partition order.");
            if (Boot != null)
                Refused.Check(Boot.Start >= data.End && Boot.Start % MiB == 0 && Boot.Size == BootBytes,
                    "The Blasto boot space has an unexpected position or size.");
            if (Ready)
                Refused.Check(Boot != null && Root.Start == Boot.End &&
                    Choices.Any(g => Root.Size == (ulong)g * GiB - BootBytes),
                    "The Blasto partitions do not form one matching pair.");
        }

        internal string Record
        {
            get
            {
                return string.Format(CultureInfo.InvariantCulture, "blasto-dual-v1|{0}|{1:D}|{2}|{3}",
                    Cpu, Id, Size, string.Join("|", Parts.Select(p => p.Record).ToArray()));
            }
        }

        internal bool SameDevice(Disk other)
        {
            return other != null && Device == other.Device && Id == other.Id && Cpu == other.Cpu &&
                Number == other.Number && Size == other.Size;
        }

        static string Hash(string text)
        {
            using (SHA256 sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(Encoding.ASCII.GetBytes(text))).Replace("-", "");
        }

        internal string Code
        {
            get
            {
                Refused.Check(Ready, "Complete both partitions before using the installation code.");
                string digest = Hash(Record);
                return string.Join("-", Enumerable.Range(0, 4).Select(i => digest.Substring(i * 4, 4)).ToArray());
            }
        }

        internal Reservation Plan(int gib)
        {
            Refused.Check(Boot == null && Root == null, "Blasto space already exists. Do not retry partition creation.");
            Refused.Check(Choices.Contains(gib), "Choose a supported installation size.");
            ulong previous = Find(Partition.Data).End;
            ulong best = 0, start = 0;
            foreach (Partition next in Parts.Where(p => p.Start >= previous).ToArray().Concat(new Partition[] { null }))
            {
                ulong low = checked((previous + MiB - 1) / MiB * MiB);
                // Keep the final MiB clear even when a recovery partition starts there.
                ulong high = next == null ? Size - MiB : Math.Min(Size - MiB, next.Start);
                if (high > low && high - low > best) { start = low; best = high - low; }
                if (next != null) previous = next.End;
            }
            ulong bytes = (ulong)gib * GiB;
            string challenge = Hash(Record + "|" + start.ToString(CultureInfo.InvariantCulture) +
                "|" + bytes.ToString(CultureInfo.InvariantCulture)).Substring(0, 8);
            return new Reservation(this, start, bytes, best, "RESERVE " + challenge);
        }
    }

    interface IStorage
    {
        Disk Read();
        void Create(Disk expected, Guid type, ulong start, ulong size);
    }

    sealed class Reservation
    {
        internal readonly Disk Original;
        internal readonly ulong Start, Bytes, Largest;
        internal readonly string Phrase;
        internal bool Fits { get { return Largest >= Bytes; } }

        internal Reservation(Disk disk, ulong start, ulong bytes, ulong largest, string phrase)
        {
            Original = disk;
            Start = start;
            Bytes = bytes;
            Largest = largest;
            Phrase = phrase;
        }

        static Disk Add(IStorage driver, Disk before, Guid type, ulong start, ulong bytes)
        {
            driver.Create(before, type, start, bytes);
            Disk after = driver.Read();
            Partition added = after.Find(type);
            Refused.Check(before.SameDevice(after) && added != null && added.Start == start && added.Size == bytes &&
                after.Parts.Length == before.Parts.Length + 1 &&
                before.Parts.All(old => after.Parts.Any(p => old.Record == p.Record)),
                "Windows reported an unexpected partition layout. Stop and review Disk Management.");
            return after;
        }

        internal Disk Commit(IStorage driver, bool accepted, string phrase)
        {
            Refused.Check(Fits && accepted && phrase == Phrase, "No space was reserved. Check the size and confirmation.");
            Disk current = driver.Read();
            Refused.Check(Original.SameDevice(current) && Original.Record == current.Record,
                "The layout changed since review. Scan the disk again.");
            Disk first = Add(driver, current, Partition.Boot, Start, Disk.BootBytes);
            return Add(driver, first, Partition.Root, Start + Disk.BootBytes, Bytes - Disk.BootBytes);
        }
    }
}

using Microsoft.Win32;
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Management;
using System.Runtime.InteropServices;
using System.Security.Principal;

namespace Blasto.Setup
{
    sealed partial class WindowsStorage : IStorage
    {
        const string Storage = @"root\Microsoft\Windows\Storage";
        const string Encryption = @"root\CIMV2\Security\MicrosoftVolumeEncryption";
        readonly string cpu;

        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool GetFirmwareType(out uint firmware);

        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool IsWow64Process2(IntPtr process, out ushort processMachine, out ushort nativeMachine);

        internal WindowsStorage(string mediaCpu)
        {
            cpu = mediaCpu;
        }

        // Fail on null WMI fields. Convert.ToBoolean(null) would treat unknown
        // encryption or an unavailable read-only status as a safe observation.
        static T Field<T>(ManagementBaseObject row, string key)
        {
            object value = row[key];
            Refused.Check(value is T, "Windows did not report " + key + " as " + typeof(T).Name +
                " (received " + (value == null ? "none" : value.GetType().Name) + "). No further changes.");
            return (T)value;
        }

        static Guid Id(ManagementObject row, string key)
        {
            return Guid.Parse(Field<string>(row, key));
        }

        static ManagementObject[] Query(string scope, string wql)
        {
            using (var searcher = new ManagementObjectSearcher(scope, wql))
            using (var matches = searcher.Get())
                return matches.Cast<ManagementObject>().ToArray();
        }

        static ManagementObject One(string scope, string wql)
        {
            ManagementObject[] all = Query(scope, wql);
            Refused.Check(all.Length == 1, "Could not identify one standard Windows system. Stop here.");
            return all[0];
        }

        static int Setting(string path, string key, int missing)
        {
            object value = Registry.GetValue(@"HKEY_LOCAL_MACHINE\" + path, key, null);
            return value is int ? (int)value : missing;
        }

        // A hypervisor may be active on an ordinary PC. Match both guest
        // strings and leave all independent storage checks in place.
        internal static bool RecognizedGuest(string maker, string model)
        {
            if (maker == null || model == null) return false;
            model = model.Trim(' ');
            switch (maker.Trim(' '))
            {
                case "Microsoft Corporation":
                    return model == "Virtual Machine";
                case "VMware, Inc.":
                    return model == "VMware Virtual Platform" ||
                        System.Text.RegularExpressions.Regex.IsMatch(model, @"\AVMware[1-9][0-9]?,[0-9]{1,2}\z");
                case "Parallels International GmbH":
                case "Parallels Software International Inc.":
                    return model == "Parallels Virtual Platform" || model == "Parallels ARM Virtual Machine";
                case "Oracle Corporation":
                case "innotek GmbH":
                    return model == "VirtualBox";
                case "QEMU":
                    return model == "QEMU Virtual Machine" || model == "KVM Virtual Machine" ||
                        model == "Standard PC (Q35 + ICH9, 2009)" || model == "Standard PC (i440FX + PIIX, 1996)";
                default:
                    return false;
            }
        }

        static bool ReadGuest()
        {
            using (var row = One(@"root\CIMV2", "SELECT Manufacturer,Model FROM Win32_ComputerSystem"))
                return RecognizedGuest(row["Manufacturer"] as string, row["Model"] as string);
        }

        internal sealed class Conditions
        {
            internal bool Admin, VirtualGuest, Uefi, SecureBootOff, FullShutdown, SupportedWindows, CleanNTFS, Decrypted;
            internal string Native;
            internal void Require(string mediaCpu)
            {
                Refused.Check(Admin, "Run as administrator in 64-bit Windows.");
                Refused.Check(VirtualGuest, "Use a recognized disposable Windows VM. Keep physical disks detached.");
                Refused.Check(Uefi, "UEFI firmware is required.");
                Refused.Check(Native == mediaCpu && (Native == "amd64" || Native == "arm64"),
                    "Use the Blasto kit that matches your Windows CPU.");
                Refused.Check(SecureBootOff,
                    "Secure Boot is on or unavailable. Use a test VM prepared for unsigned media.");
                Refused.Check(FullShutdown, "Windows Fast Startup must be off for a full shutdown.");
                Refused.Check(SupportedWindows, "Use a current Windows 10 or 11 system on C:.");
                Refused.Check(CleanNTFS, "C: must be a healthy, fixed NTFS volume.");
                Refused.Check(Decrypted, "BitLocker or device encryption is active. Use a fully decrypted test VM. Suspension is insufficient.");
            }
        }

        internal static string Architecture(ushort machine)
        {
            return machine == 0x8664 ? "amd64" : machine == 0xaa64 ? "arm64" : null;
        }

        static string NativeCpu(out ushort process)
        {
            ushort machine;
            using (Process self = Process.GetCurrentProcess())
                return IsWow64Process2(self.Handle, out process, out machine) ? Architecture(machine) : null;
        }

        void CheckWindows()
        {
            var host = new Conditions();
            host.Admin = Environment.OSVersion.Platform == PlatformID.Win32NT && Environment.Is64BitProcess &&
                new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
            if (!host.Admin) host.Require(cpu);
            host.VirtualGuest = ReadGuest();
            if (!host.VirtualGuest) host.Require(cpu);
            uint firmware;
            ushort process;
            host.Native = NativeCpu(out process);
            host.Uefi = GetFirmwareType(out firmware) && firmware == 2;
            host.SecureBootOff = Setting(@"SYSTEM\CurrentControlSet\Control\SecureBoot\State", "UEFISecureBootEnabled", -1) == 0;
            host.FullShutdown = Setting(@"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled", -1) == 0 &&
                Setting(@"SOFTWARE\Policies\Microsoft\Windows\System", "HiberbootEnabled", 0) == 0;
            using (var system = One(@"root\CIMV2", "SELECT * FROM Win32_OperatingSystem"))
                host.SupportedWindows = Field<string>(system, "SystemDrive") == "C:" &&
                    Field<uint>(system, "ProductType") == 1 && int.Parse(Field<string>(system, "BuildNumber"),
                    CultureInfo.InvariantCulture) >= 19041;
            using (var volume = One(@"root\CIMV2", "SELECT * FROM Win32_Volume WHERE DriveLetter='C:'"))
                host.CleanNTFS = Field<string>(volume, "FileSystem") == "NTFS" &&
                    Field<uint>(volume, "DriveType") == 3 && !Field<bool>(volume, "DirtyBitSet");
            using (var enc = One(Encryption, "SELECT * FROM Win32_EncryptableVolume WHERE DriveLetter='C:'"))
            using (ManagementBaseObject result = enc.InvokeMethod("GetConversionStatus", null, null))
                host.Decrypted = Field<uint>(result, "ReturnValue") == 0 && Field<uint>(result, "ConversionStatus") == 0 &&
                    Field<uint>(result, "EncryptionPercentage") == 0;
            host.Require(cpu);
        }

        internal static bool Online(object status)
        {
            ushort[] values = status is ushort ? new[] { (ushort)status } : status as ushort[];
            return values != null && values.Length != 0 && values.All(v => v == 0xd010 || v == 2);
        }

        static Disk Inspect(ManagementObject device, string arch, bool system)
        {
            ushort bus = Field<ushort>(device, "BusType");
            Refused.Check(Field<ushort>(device, "PartitionStyle") == 2 &&
                Field<ushort>(device, "HealthStatus") == 0 && Online(device["OperationalStatus"]) &&
                !Field<bool>(device, "IsOffline") && !Field<bool>(device, "IsReadOnly") &&
                !Field<bool>(device, "IsClustered") && Field<uint>(device, "LogicalSectorSize") == 512 &&
                Field<bool>(device, "IsBoot") == system && Field<bool>(device, "IsSystem") == system &&
                (system ? new ushort[] { 1, 10, 11, 14, 17 }.Contains(bus) : bus == 15),
                "Use an online, healthy, single UEFI/GPT Windows disk with 512-byte logical sectors.");
            uint number = Field<uint>(device, "Number");
            ManagementObject[] rows = Query(Storage, "SELECT * FROM MSFT_Partition WHERE DiskNumber=" +
                number.ToString(CultureInfo.InvariantCulture));
            Refused.Check(rows.Length == Field<uint>(device, "NumberOfPartitions"),
                "Windows did not enumerate the complete partition table.");
            var parts = new List<Partition>();
            foreach (var row in rows)
            using (row)
            {
                Guid type = Id(row, "GptType");
                Refused.Check(Field<uint>(row, "DiskNumber") == number &&
                    Field<bool>(row, "IsBoot") == (system && type == Partition.Data) &&
                    Field<bool>(row, "IsSystem") == (system && type == Partition.Efi) &&
                    (!system || type != Partition.Data || Field<char>(row, "DriveLetter") == 'C') &&
                    (type != Partition.Data || !Field<bool>(row, "IsShadowCopy")) && !Field<bool>(row, "IsOffline"),
                    "The EFI and Windows partitions must be on the same online disk.");
                parts.Add(new Partition(type, Id(row, "Guid"), Field<ulong>(row, "Offset"), Field<ulong>(row, "Size")));
            }
            return new Disk(arch, Field<string>(device, "ObjectId"), number, Id(device, "Guid"),
                Field<ulong>(device, "Size"), parts);
        }

        ManagementObject Select()
        {
            CheckWindows();
            return One(Storage, "SELECT * FROM MSFT_Disk WHERE IsBoot=TRUE OR IsSystem=TRUE");
        }

        public Disk Read()
        {
            using (var device = Select()) return Inspect(device, cpu, true);
        }

        static void CreateOn(ManagementObject device, Disk expected, Guid type, ulong start, ulong size, bool system)
        {
            Disk current = Inspect(device, expected.Cpu, system);
            Refused.Check(expected.SameDevice(current) && expected.Record == current.Record,
                "The selected Windows disk changed. No further writes.");
            Refused.Check(!current.Ready && start % Disk.MiB == 0 && start >= current.Find(Partition.Data).End &&
                start < current.Size - Disk.MiB && size <= current.Size - Disk.MiB - start &&
                current.Parts.All(p => p.End <= start || p.Start >= start + size) &&
                (type == Partition.Boot && current.Boot == null && size == Disk.BootBytes ||
                 type == Partition.Root && current.Boot != null && start == current.Boot.End &&
                 Disk.Choices.Any(n => size == (ulong)n * Disk.GiB - Disk.BootBytes)),
                "Only the reviewed free space may be reserved.");
            // Invoke the previously inspected Storage provider object. Never invoke
            // diskpart, open a physical drive for writes or accept a disk number.
            using (var request = device.GetMethodParameters("CreatePartition"))
            {
                request["Offset"] = start;
                request["Size"] = size;
                request["GptType"] = type.ToString("B");
                request["AssignDriveLetter"] = false;
                using (ManagementBaseObject result = device.InvokeMethod("CreatePartition", request, null))
                    Refused.Check(Field<uint>(result, "ReturnValue") == 0,
                        "Windows could not create the partition. Review the layout before doing anything else.");
            }
        }

        public void Create(Disk expected, Guid type, ulong start, ulong size)
        {
            using (var device = Select()) CreateOn(device, expected, type, start, size, true);
        }
    }
}

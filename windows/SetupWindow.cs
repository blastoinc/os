using System;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Blasto.Setup
{
    sealed class SetupWindow : Form
    {
        readonly Color Ink = Color.FromArgb(18, 38, 63);
        readonly Color Blue = Color.FromArgb(12, 76, 168);
        readonly TableLayoutPanel body = new TableLayoutPanel();
        readonly ComboBox size = new ComboBox();
        readonly Label detail = new Label(), instruction = new Label(), status = new Label();
        readonly CheckBox accept = new CheckBox();
        readonly TextBox phrase = new TextBox();
        readonly Button scan = new Button(), apply = new Button(), close = new Button();
        readonly PictureBox logo = new PictureBox();
        IStorage driver;
        Media media;
        Reservation plan;
        bool busy;

        [STAThread]
        static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupWindow());
        }

        internal SetupWindow()
        {
            Text = "Blasto OS   /   Windows dual boot";
            Font = new Font("Segoe UI", 10.5F);
            BackColor = Color.White;
            ForeColor = Ink;
            StartPosition = FormStartPosition.CenterScreen;
            AutoScaleMode = AutoScaleMode.Font;
            ClientSize = new Size(720, 630);
            MinimumSize = new Size(500, 400);
            MinimizeBox = true;
            body.Dock = DockStyle.Fill;
            body.AutoScroll = true;
            body.ColumnCount = 1;
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            body.Padding = new Padding(22, 16, 22, 20);
            Controls.Add(body);

            var header = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Fill };
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("blasto.mark"))
            using (Image image = Image.FromStream(s)) logo.Image = new Bitmap(image);
            logo.Size = new Size(48, 48);
            logo.SizeMode = PictureBoxSizeMode.Zoom;
            header.Controls.Add(logo);
            header.Controls.Add(new Label { Text = "Install alongside Windows", Font = new Font(Font.FontFamily, 19, FontStyle.Bold),
                AutoSize = true, Margin = new Padding(10, 9, 0, 0) });
            Add(header);
            var warning = new Label { BackColor = Color.FromArgb(255, 237, 229), ForeColor = Color.FromArgb(134, 40, 8),
                Padding = new Padding(14, 12, 14, 12), Font = new Font(Font.FontFamily, 12, FontStyle.Bold),
                Text = "UNSIGNED DEVELOPMENT BUILD\r\nUse a disposable VM with a verified backup. Partition changes can cause data loss or leave Windows unable to start." };
            Add(warning);
            Add(new Label { Text = "1     Check the Windows disk     /     2     Reserve space     /     3     Boot the Blasto ISO",
                ForeColor = Blue, Font = new Font(Font, FontStyle.Bold) });
            var selector = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true };
            selector.Controls.Add(new Label { Text = "Space for Blasto", AutoSize = true, Margin = new Padding(0, 7, 8, 0) });
            size.DropDownStyle = ComboBoxStyle.DropDownList;
            size.AccessibleName = "Space for Blasto";
            foreach (int gib in Disk.Choices) size.Items.Add(gib.ToString(CultureInfo.InvariantCulture) + " GiB");
            size.SelectedIndex = 1;
            selector.Controls.Add(size);
            scan.Text = "Check disk";
            scan.AutoSize = true;
            selector.Controls.Add(scan);
            Add(selector);
            detail.BackColor = Color.FromArgb(242, 246, 251);
            detail.Padding = new Padding(12);
            detail.Text = "Keep the matching ISO beside this app. Run as administrator. Checking the disk makes no changes.";
            Add(detail);
            Add(instruction);
            accept.Text = "I verified my backup, have bootable Blasto media and accept the risks of this unsigned build.";
            Add(accept);
            phrase.AccessibleName = "Confirmation or installation code";
            phrase.Font = new Font(Font.FontFamily, 13, FontStyle.Bold);
            Add(phrase);
            status.ForeColor = Blue;
            Add(status);
            var footer = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Fill, MinimumSize = new Size(0, 62) };
            close.Text = "Close";
            apply.Text = "Reserve space";
            foreach (Button b in new[] { apply, close })
            {
                b.AutoSize = true;
                b.MinimumSize = new Size(106, 39);
                b.Padding = new Padding(10, 5, 10, 5);
                footer.Controls.Add(b);
            }
            apply.FlatStyle = FlatStyle.Flat;
            apply.ForeColor = Color.White;
            Add(footer);
            CancelButton = close;
            close.Click += (s, e) => Close();
            FormClosing += (s, e) => { if (busy) e.Cancel = true; };
            FormClosed += (s, e) => logo.Image.Dispose();
            size.SelectedIndexChanged += (s, e) => { ResetReview(); detail.Text = "Check the disk again for this size."; };
            accept.CheckedChanged += (s, e) => UpdateConsent();
            phrase.TextChanged += (s, e) => UpdateConsent();
            scan.Click += async (s, e) => await CheckDisk();
            apply.Click += async (s, e) => await Reserve();
            ResetReview();
        }

        void Add(Control control)
        {
            control.AutoSize = true;
            control.Dock = DockStyle.Fill;
            control.Margin = new Padding(3, 5, 3, 5);
            body.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            body.Controls.Add(control, 0, body.RowCount++);
        }

        void UpdateConsent()
        {
            apply.Enabled = !busy && plan != null && plan.Fits && accept.Checked && phrase.Text == plan.Phrase;
            apply.BackColor = apply.Enabled ? Blue : Color.FromArgb(224, 230, 239);
        }

        void Busy(bool active)
        {
            busy = active;
            scan.Enabled = size.Enabled = close.Enabled = !active;
            UseWaitCursor = active;
            UpdateConsent();
        }

        void ResetReview()
        {
            plan = null;
            phrase.Clear();
            phrase.ReadOnly = false;
            accept.Checked = false;
            instruction.Text = status.Text = "";
            accept.Visible = phrase.Visible = apply.Visible = false;
            UpdateConsent();
        }

        internal void Review(Disk disk, string edition)
        {
            ResetReview();
            string summary = string.Format(CultureInfo.InvariantCulture, "Disk {0}   /   {1:F1} GiB   /   {2}   /   {3}\r\n",
                disk.Number, (double)disk.Size / Disk.GiB, disk.Cpu, edition);
            if (disk.Ready)
            {
                detail.Text = summary + "Blasto partitions found. Copy this installation code before restarting.";
                phrase.ReadOnly = true;
                phrase.Text = disk.Code;
                phrase.Visible = true;
                instruction.Text = "Fully shut down Windows. Boot the matching ISO in UEFI mode and choose Install alongside Windows. Use this code only for this disk.";
                status.Text = "Do not format these partitions in Windows. You can reopen this app to retrieve the code.";
                return;
            }
            if (disk.Boot != null)
            {
                detail.Text = summary + "Setup stopped partway through. A boot partition already exists. Keep it unchanged and review Disk Management.";
                return;
            }
            int gib = Disk.Choices[size.SelectedIndex];
            plan = disk.Plan(gib);
            if (!plan.Fits)
            {
                detail.Text = summary + string.Format(CultureInfo.InvariantCulture,
                    "The largest gap after C: fits {0:N0} whole MiB. A {1} GiB install needs {2:N0} MiB in one gap.",
                    plan.Largest / Disk.MiB, gib, plan.Bytes / Disk.MiB);
                instruction.Text = "After a verified backup, open Windows Disk Management. Choose Shrink Volume on C: only if Windows offers enough space. " +
                    "For a fresh gap allow " + (gib * 1024 + 2) + " MB. Leave the space unallocated and check again. Never delete a partition to make room.";
                return;
            }
            detail.Text = summary + string.Format(CultureInfo.InvariantCulture,
                "Use {0} GiB of unallocated space starting at {1} MiB. Create 128 MiB for Blasto boot files and {2} MiB for the system. Windows, recovery and the existing EFI partition stay in place.",
                gib, plan.Start / Disk.MiB, gib * 1024 - 128);
            instruction.Text = "Type " + plan.Phrase + " to confirm this layout. Creating partitions cannot be cancelled once started.";
            accept.Visible = phrase.Visible = apply.Visible = true;
        }

        static string Reason(Exception e)
        {
            if (e is Refused) return e.Message;
            if (e is UnauthorizedAccessException) return "Administrator access is required.";
            if (e is FileNotFoundException) return "Keep the original matching ISO beside this setup file.";
            return "Windows could not verify the image or storage state. Check permissions, firmware and device encryption.";
        }

        async Task CheckDisk()
        {
            ResetReview();
            Busy(true);
            detail.Text = "Checking the local ISO and Windows disk. No changes yet.";
            try
            {
                media = Media.Paired();
                driver = new WindowsStorage(media.Arch);
                Disk result = await Task.Run(() => { using (media.Open()) return driver.Read(); });
                Review(result, media.Edition);
            }
            catch (Exception e) { detail.Text = Reason(e); }
            finally { Busy(false); }
        }

        async Task Reserve()
        {
            if (!apply.Enabled || busy) return;
            Reservation reviewed = plan;
            string typed = phrase.Text;
            bool agreed = accept.Checked;
            ResetReview();
            Busy(true);
            status.Text = "Rechecking media and disk. Keep this VM running until setup finishes.";
            try
            {
                Disk result = await Task.Run(() => { using (media.Open()) return reviewed.Commit(driver, agreed, typed); });
                Review(result, media.Edition);
            }
            catch (Exception e)
            {
                detail.Text = Reason(e);
                status.Text = "A partial reservation may remain. Check the disk before retrying. Do not format or delete partitions.";
            }
            finally { Busy(false); }
        }
    }
}

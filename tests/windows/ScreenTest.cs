// Render only in-memory data and exercise the confirmation state. No WMI calls.
using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace Blasto.Setup
{
    static class ScreenTest
    {
        static void Assert(bool ok)
        {
            if (!ok) throw new InvalidOperationException("Unexpected review state");
        }

        static void Capture(Form form, string folder, string name)
        {
            Application.DoEvents();
            form.Refresh();
            Application.DoEvents();
            using (var bmp = new Bitmap(form.ClientSize.Width, form.ClientSize.Height))
            using (var canvas = Graphics.FromImage(bmp))
            {
                canvas.CopyFromScreen(form.PointToScreen(Point.Empty), Point.Empty, form.ClientSize);
                bmp.Save(Path.Combine(folder, name + ".png"), System.Drawing.Imaging.ImageFormat.Png);
            }
        }

        [STAThread]
        static void Main(string[] args)
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (var form = new SetupWindow())
            {
                form.Show();
                var body = form.Controls.OfType<TableLayoutPanel>().Single();
                var select = body.Controls.OfType<FlowLayoutPanel>().SelectMany(p =>
                    p.Controls.OfType<ComboBox>()).Single();
                var button = body.Controls.OfType<FlowLayoutPanel>().SelectMany(p =>
                    p.Controls.OfType<Button>()).Single(b => b.Text == "Reserve space");
                var box = body.Controls.OfType<CheckBox>().Single();
                var typed = body.Controls.OfType<TextBox>().Single();
                var device = new Probe("amd64", 0);
                var plan = device.Read().Plan(32);
                Assert(!button.Visible);
                form.Review(device.Read(), "desktop");
                Capture(form, args[0], "windows-reserve");
                Assert(!button.Enabled && !box.Checked && typed.Text == "");
                Assert(button.Height >= 32 && button.Parent.ClientRectangle.Contains(button.Bounds));
                Assert(body.ClientRectangle.Contains(button.Parent.Bounds));
                typed.Text = plan.Phrase;
                Assert(!button.Enabled);
                box.Checked = true;
                Assert(button.Enabled);
                typed.Text += " ";
                Assert(!button.Enabled);
                select.SelectedIndex = 0;
                Assert(!button.Enabled && !box.Checked && !typed.Visible && typed.Text == "");
                select.SelectedIndex = 1;
                form.Review(new Probe("amd64", 5).Read(), "desktop");
                Assert(!button.Visible);
                Capture(form, args[0], "windows-shrink");
                form.Review(new Probe("amd64", 60).Read(), "desktop");
                Assert(!button.Visible && !typed.Visible && !box.Visible);
                Assert(body.Controls.OfType<Label>().Any(label =>
                    label.Text.Contains("32,767 whole MiB") && label.Text.Contains("32,768 MiB in one gap")));
                Capture(form, args[0], "windows-one-sector-short");
                form.Review(plan.Commit(device, true, plan.Phrase), "desktop");
                Assert(!button.Visible && typed.ReadOnly && typed.Text == device.Read().Code);
                Capture(form, args[0], "windows-code");
                form.Review(new Probe("amd64", 28).Read(), "desktop");
                Assert(!typed.Visible && !button.Visible && typed.Text == "");
                form.Close();
            }
            Console.WriteLine("Windows review, confirmation, size change, insufficient space, code and interruption passed.");
        }
    }
}

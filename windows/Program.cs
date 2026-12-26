using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

namespace OkPicker
{
    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            if (args.Contains("--check")) { Check.Run(); return; }
            // one copy per Windows session: starting it again shows the panel of the one that is running
            // (and one more for each folder of test data)
            var testData = Environment.GetEnvironmentVariable("OKPICKER_DATA");
            var suffix = testData == null ? "" : "-test-" + testData.GetHashCode().ToString("x");
            using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, "OkPickerForCsp-show" + suffix, out var first))
            {
                if (!first) { show.Set(); return; }
                Application.EnableVisualStyles();
                Application.Run(new Host(show, args.Contains("--background")));
                Settings.Finish();
            }
        }
    }

    /// <summary>Waits for Clip Studio Paint, opens the panel with it and closes the panel with it.</summary>
    sealed class Host : ApplicationContext
    {
        readonly EventWaitHandle show;
        readonly Settings settings = Settings.Load();
        readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer { Interval = 500 };
        readonly NotifyIcon tray;
        readonly Dictionary<uint, bool> isCsp = new Dictionary<uint, bool>();
        Panel panel;

        public Host(EventWaitHandle show, bool background)
        {
            this.show = show;
            var menu = new ContextMenuStrip();
            menu.Items.Add("Show OK Picker", null, (s, e) => Reveal());
            menu.Items.Add("Quit", null, (s, e) => ExitThread());
            menu.Opening += (s, e) => { menu.Items[0].Enabled = panel != null; };
            tray = new NotifyIcon
            {
                Icon = new Icon(Assembly.GetExecutingAssembly().GetManifestResourceStream("icon.ico"), SystemInformation.SmallIconSize),
                Text = "OK Picker",
                ContextMenuStrip = menu
            };
            tray.MouseClick += (s, e) => { if (e.Button == MouseButtons.Left) Reveal(); };
            tick.Tick += (s, e) => Tick();
            tick.Start();
            Tick();
            if (panel == null && !background)
            {
                tray.Visible = true;
                tray.ShowBalloonTip(4000, "OK Picker", "Opens with Clip Studio Paint.", ToolTipIcon.None);
            }
        }

        void Reveal()
        {
            if (panel == null) return;
            settings.Hidden = false;
            settings.Save();
            panel.Reveal();
        }

        void Tick()
        {
            if (panel != null && !panel.Alive) { panel.Dispose(); panel = null; tray.Visible = false; }
            if (show.WaitOne(0)) Reveal();
            if (panel != null) { panel.Tick(); return; }
            var csp = FindCsp();
            if (csp == IntPtr.Zero || Native.IsIconic(csp)) return; // minimised it has no place to put a panel
            tray.Visible = true;
            panel = new Panel(csp, settings);
            panel.Start();
        }

        /// <summary>Clip Studio Paint's main window: the titled, unowned one of its process.</summary>
        IntPtr FindCsp()
        {
            foreach (var h in Native.TopLevel())
            {
                if (!Native.IsWindowVisible(h) || Native.GetWindow(h, Native.GW_OWNER) != IntPtr.Zero) continue;
                var pid = Native.Pid(h);
                if (!isCsp.TryGetValue(pid, out var yes))
                    isCsp[pid] = yes = Native.ExeName(pid).Equals("CLIPStudioPaint", StringComparison.OrdinalIgnoreCase);
                if (yes && Native.Text(h).Contains("CLIP STUDIO PAINT")) return h;
            }
            if (isCsp.Count > 500) isCsp.Clear(); // process ids get reused
            return IntPtr.Zero;
        }

        protected override void ExitThreadCore()
        {
            tick.Stop();
            tray.Visible = false;
            panel?.Dispose();
            base.ExitThreadCore();
        }
    }

    /// <summary>
    /// "OK Picker.exe" --check [picture of Clip Studio.png]: the protocol's fixed points and the palette finder,
    /// without Clip Studio.
    /// </summary>
    static class Check
    {
        public static void Run()
        {
            var secret = string.Concat(Wire.Xor(System.Text.Encoding.UTF8.GetBytes("10.0.0.2,10.0.0.3\t32035\tpass word\tG#1:2022.12"), Wire.QrKey)
                .Select(b => b.ToString("x2")));
            var url = "https://companion.clip-studio.com/rc/en-us?s=" + secret;
            var p = Pairing.FromUrl(url);
            That(p != null && p.Port == 32035 && p.QrPassword == "pass word" && p.Generation == "G#1:2022.12", "pairing url");
            That(Pairing.FromUrl("https://example.com/?s=00") == null, "foreign url");
            var qr = new ZXing.BarcodeWriter
            {
                Format = ZXing.BarcodeFormat.QR_CODE,
                Options = new ZXing.Common.EncodingOptions { Width = 300, Height = 300 }
            }.Write(url);
            using (var big = new Bitmap(800, 600, System.Drawing.Imaging.PixelFormat.Format32bppRgb))
            {
                using (var g = Graphics.FromImage(big)) { g.Clear(Color.FromArgb(83, 83, 83)); g.DrawImage(qr, 240, 130); }
                That(QrWatch.Decode(big)?.QrPassword == "pass word", "qr image");
            }
            var f = Wire.Read(new System.IO.MemoryStream(Wire.Encode(Wire.Command, "SetCurrentColor", 7, "{\"a\":\"=1\"}")));
            That(f.Type == Wire.Command && f.Command == "SetCurrentColor" && f.Serial == 7
                && f.Detail == "{\"a\":\"=1\"}",
                "frame round trip");
            That(Wire.AuthHex("a") == "d7", "auth scramble");
            That(CspClient.Hls(210, .5, 1).SequenceEqual(new[] { 0, 128, 255 })
                && CspClient.Hsv(120, 1, 1).SequenceEqual(new[] { 0, 255, 0 }),
                "sub colour");
            if (Environment.GetEnvironmentVariable("OKPICKER_DATA") != null) Saving();
            foreach (var f2 in Environment.GetCommandLineArgs().Where(x => x.EndsWith(".png")))
                using (var b = new Bitmap(f2))
                {
                    var time = System.Diagnostics.Stopwatch.StartNew();
                    var all = Palettes.Find(b);
                    Console.WriteLine($"{all.Count} palettes in {time.ElapsedMilliseconds} ms");
                    foreach (var x in all)
                        Console.WriteLine($"  {x.Bounds} strip {x.Strip} #{x.StripColor:x6} body #{x.BodyColor:x6} line #{x.LineColor:x6} id {x.Id}");
                }
            Environment.Exit(failed);
        }

        /// <summary>A virus scanner can hold a file for half a second: whoever saves must not wait for the disk.</summary>
        static void Saving()
        {
            const int times = 100;
            var settings = new Settings();
            var time = System.Diagnostics.Stopwatch.StartNew();
            for (var i = 1; i <= times; i++)
            {
                settings.X = i;
                settings.Save();
            }
            var asked = time.Elapsed.TotalMilliseconds;
            settings.X = 0; // no longer a part of what was saved
            Settings.Finish();
            var written = time.Elapsed.TotalMilliseconds;
            That(asked < written / 2, $"saving holds nobody up: {asked:0} ms of {written:0}");
            That(Settings.Load().X == times, "the last one is on the disk");
        }

        static int failed;
        static void That(bool ok, string what)
        {
            if (!ok) failed++;
            Console.WriteLine((ok ? "ok    " : "FAIL  ") + what);
        }
    }
}

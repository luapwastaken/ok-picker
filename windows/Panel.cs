using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace OkPicker
{
    /// <summary>
    /// The palette. It floats, or takes the place of one of Clip Studio's docked palettes: dropped on one, it covers it
    /// exactly and follows it when the column is resized, collapsed or hidden. Clip Studio's main window owns it, so Windows keeps it above Clip Studio, minimises it along, leaves
    /// it out of Alt+Tab and the taskbar, and closes it with Clip Studio. It never takes the keyboard except while one of
    /// its fields is being typed in.
    /// </summary>
    sealed class Panel : Form
    {
        const int MinW = 180, MinH = 160;
        static readonly Color Ground = Color.FromArgb(83, 83, 83);

        readonly IntPtr csp;
        readonly uint cspPid;
        readonly Settings settings;
        readonly WebView2 web = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Ground };
        readonly JavaScriptSerializer json = new JavaScriptSerializer();
        CspClient client;
        CspColor? last;
        string status = "connecting", statusDetail;
        bool ready, typing, minimized, destroyed;
        int fitCss, titleCss = 18;
        bool lookingForCode;

        // docking
        readonly Timer follow = new Timer { Interval = 120 };
        readonly Native.WinEventProc onMove;
        readonly IntPtr moveHook;
        Palette home;            // the palette it covers; null while that one is not on screen
        List<Palette> palettes;  // as of the last look
        bool looking, skinned;
        int lookAgain, misses;
        Rectangle canvas, frame; // Clip Studio's canvas and window when the palettes were last looked for
        Ghost ghost;

        public Panel(IntPtr csp, Settings settings)
        {
            this.csp = csp;
            this.settings = settings;
            cspPid = Native.Pid(csp);
            Text = "OK Picker";
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            BackColor = Ground;
            Bounds = FirstBounds();
            Controls.Add(web);
            ActiveControl = web;
            follow.Tick += (s, e) => Follow();
            follow.Start();
            // Clip Studio's window being dragged: go along at once, not at the next tick
            onMove = (hook, ev, h, obj, child, thread, time) => { if (h == csp && obj == 0 && home != null) Later(MoveAlong); };
            moveHook = Native.SetWinEventHook(Native.EVENT_OBJECT_LOCATIONCHANGE, Native.EVENT_OBJECT_LOCATIONCHANGE, IntPtr.Zero, onMove, cspPid, Native.GetWindowThreadProcessId(csp, out _), 0);
        }

        protected override bool ShowWithoutActivation => true;
        protected override CreateParams CreateParams
        {
            get
            {
                var p = base.CreateParams;
                p.ExStyle |= Native.WS_EX_TOOLWINDOW | Native.WS_EX_NOACTIVATE;
                return p;
            }
        }

        double Dpi => DeviceDpi / 96.0;
        int Px(double css) => (int)Math.Round(css * Dpi);

        /// <summary>False once Clip Studio's window is gone: Windows destroys this one with it.</summary>
        public bool Alive => !destroyed && Native.IsWindow(csp);

        protected override void OnHandleDestroyed(EventArgs e) { destroyed = true; base.OnHandleDestroyed(e); }

        protected override void Dispose(bool all)
        {
            if (all)
            {
                client?.Close();
                follow.Dispose();
                ghost?.Dispose();
                Native.UnhookWinEvent(moveHook);
            }
            base.Dispose(all);
        }

        // ── start ──

        public async void Start()
        {
            var h = Handle;
            Native.SetWindowLongPtr(h, Native.GWLP_HWNDPARENT, csp);
            Connect(settings.SavedPairing());
            try
            {
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Settings.Folder, "WebView"));
                await web.EnsureCoreWebView2Async(env);
            }
            catch (Exception e)
            {
                if (destroyed || IsDisposed) return;
                MessageBox.Show("OK Picker could not start its panel.\n\n" + e.Message + "\n\nIt needs the Microsoft Edge WebView2 runtime, which is part of Windows 11.", "OK Picker");
                return;
            }
            if (destroyed || IsDisposed) return;
            var core = web.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.IsPinchZoomEnabled = false;
            core.Settings.IsSwipeNavigationEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.WebMessageReceived += (s, e) =>
            {
                if (json.DeserializeObject(e.WebMessageAsJson) is object[] m && m.Length > 0) OnPage(m[0] as string, m);
            };
            core.SetVirtualHostNameToFolderMapping("okpicker.local", Path.Combine(Path.GetDirectoryName(Application.ExecutablePath), "panel"), CoreWebView2HostResourceAccessKind.DenyCors);
            core.Navigate("https://okpicker.local/index.html");
        }

        /// <summary>Every half second from the host.</summary>
        public void Tick()
        {
            if (client != null) client.IdlePollMs = !Visible ? 2000 : Native.Pid(Native.GetForegroundWindow()) == cspPid || typing ? 100 : 1000;
            if (status == "unpaired" && !lookingForCode) LookForCode();
            ShowOrHide(); // along with Clip Studio when it is minimised
        }

        /// <summary>Asked for from the tray. If the palette it covers is not on screen, it floats instead.</summary>
        public void Reveal()
        {
            if (settings.Docked && home == null) Undock();
            ShowOrHide();
        }

        void ShowOrHide()
        {
            var on = ready && !settings.Hidden && !Native.IsIconic(csp) && (!settings.Docked || home != null);
            if (on == Visible) return;
            Visible = on;
        }

        // ── Clip Studio ──

        void Connect(Pairing p)
        {
            client?.Close();
            client = null;
            last = null;
            if (p == null) { SetStatus("unpaired", null); return; }
            SetStatus("connecting", null);
            var c = client = new CspClient(p);
            c.Status += (s, d) => Later(() =>
            {
                if (client != c) return;
                if (s == "unpaired") { settings.SavePairing(null); Connect(null); }
                else SetStatus(s, d);
            });
            c.Color += x => Later(() => { if (client == c) { last = x; SendColor(x); } });
            c.Paired += x => Later(() => { if (client == c) settings.SavePairing(x); });
            c.Start();
        }

        void Later(Action a) { try { if (IsHandleCreated) BeginInvoke(a); } catch (InvalidOperationException) { } }

        /// <summary>While nothing is paired, the QR code is read off Clip Studio's own window as soon as it opens.</summary>
        async void LookForCode()
        {
            lookingForCode = true;
            var p = await Task.Run(() => { try { return QrWatch.Find(cspPid, csp); } catch (Exception) { return null; } });
            lookingForCode = false;
            if (p != null && status == "unpaired" && !destroyed) Connect(p);
        }

        void SetStatus(string s, string detail)
        {
            status = s;
            statusDetail = detail;
            Page("onStatus", new { state = s, detail });
        }

        void SendColor(CspColor c)
        {
            Page("onSubColor", new { r = c.SubR, g = c.SubG, b = c.SubB });
            Page("onCspColor", new { r = c.R, g = c.G, b = c.B, index = c.Index, transparent = c.Transparent, canSet = c.CanSet });
        }

        // ── the page ──

        void Page(string fn, object arg)
        {
            if (ready) web.CoreWebView2.PostWebMessageAsJson(json.Serialize(new[] { fn, arg }));
        }

        void OnPage(string fn, object[] a)
        {
            double N(int i) => Convert.ToDouble(a[i]);
            switch (fn)
            {
                case "ready":
                    ready = true;
                    Page("onStatus", new { state = status, detail = statusDetail });
                    if (last != null) SendColor(last.Value);
                    Page("onDock", settings.Docked);
                    Page("onAuto", Settings.OpenWithClipStudio);
                    if (home != null || palettes?.Count > 0) Skin(home ?? palettes[0]);
                    ShowOrHide();
                    break;
                case "setColor": client?.SetColor((int)N(1), (int)N(2), (int)N(3)); break;
                case "eyedropper": client?.HoldAlt((bool)a[1]); break;
                case "copy": try { Clipboard.SetText((string)a[1]); } catch (Exception) { } break;
                case "paste": try { Page("onPaste", Clipboard.GetText()); } catch (Exception) { } break;
                case "save": SaveFile((string)a[1], (string)a[3]); break;
                case "auto": Settings.OpenWithClipStudio = (bool)a[1]; break;
                case "typing": SetTyping((bool)a[1]); break;
                case "frame": Frame((string)a[1]); break;
                case "drag": Drag((string)a[1], (string)a[2], N(3), N(4)); break;
            }
        }

        /// <summary>A field needs the keyboard, so the panel takes it for that long and then hands it back to the canvas.</summary>
        void SetTyping(bool on)
        {
            if (typing == on) return;
            typing = on;
            var ex = (long)Native.GetWindowLongPtr(Handle, Native.GWL_EXSTYLE);
            Native.SetWindowLongPtr(Handle, Native.GWL_EXSTYLE, (IntPtr)(on ? ex & ~Native.WS_EX_NOACTIVATE : ex | Native.WS_EX_NOACTIVATE));
            if (on) Activate(Handle); // the form passes the focus on to the page, which keeps its focused field
            else if (Native.GetActiveWindow() == Handle) Activate(csp);
        }

        /// <summary>
        /// Makes this window or Clip Studio's the active one. Owner and owned windows share an input queue, so
        /// SetActiveWindow reaches either when Windows declines SetForegroundWindow.
        /// </summary>
        static void Activate(IntPtr h)
        {
            Native.SetForegroundWindow(h);
            if (Native.GetActiveWindow() != h) Native.SetActiveWindow(h);
        }

        void SaveFile(string name, string base64)
        {
            var ext = Path.GetExtension(name).TrimStart('.');
            using (var d = new SaveFileDialog { FileName = name, DefaultExt = ext, Filter = $"{ext.ToUpperInvariant()} (*.{ext})|*.{ext}" })
                if (d.ShowDialog(this) == DialogResult.OK)
                    try { File.WriteAllBytes(d.FileName, Convert.FromBase64String(base64)); }
                    catch (Exception e) when (e is IOException || e is UnauthorizedAccessException) { MessageBox.Show(this, "Not saved.\n\n" + e.Message, "OK Picker"); }
            Activate(csp);
        }

        void Frame(string action)
        {
            var i = action.IndexOf(':');
            var arg = i < 0 ? "" : action.Substring(i + 1);
            switch (i < 0 ? action : action.Substring(0, i))
            {
                case "close":
                    settings.Hidden = true;
                    settings.Save();
                    ShowOrHide();
                    break;
                case "minimize": minimized = true; titleCss = int.Parse(arg); Fit(); break;
                case "restore": minimized = false; Fit(); break;
                case "compact": settings.Compact = arg == "on"; settings.Save(); Fit(); break;
                case "fit": fitCss = int.Parse(arg); Fit(); break;
            }
        }

        // ── place and size ──

        /// <summary>First run: over the canvas, near the right edge, where Clip Studio's own colour palettes are.</summary>
        Rectangle FirstBounds()
        {
            var w = settings.Compact ? settings.CompactW : settings.W;
            if (settings.X != int.MinValue) return OnScreen(new Rectangle(settings.X, settings.Y, w, settings.H));
            var c = Native.Bounds(csp);
            return OnScreen(new Rectangle(c.Right - w - 340, c.Top + 120, w, settings.H));
        }

        static Rectangle OnScreen(Rectangle r)
        {
            var s = Screen.FromRectangle(r).WorkingArea;
            r.X = Math.Max(s.Left, Math.Min(r.X, s.Right - 60));
            r.Y = Math.Max(s.Top, Math.Min(r.Y, s.Bottom - 40));
            return r;
        }

        /// <summary>The size the mode asks for: by hand in Full, the contents' height in Compact, the title bar when minimised.</summary>
        void Fit()
        {
            if (settings.Docked) { if (home != null) Bounds = home.Bounds; return; }
            var w = settings.Compact ? settings.CompactW : settings.W;
            var h = minimized ? Px(titleCss) : settings.Compact && fitCss > 0 ? Math.Min(Px(fitCss), Math.Max(Px(MinH), Screen.FromRectangle(Bounds).WorkingArea.Bottom - Top)) : settings.H;
            Bounds = new Rectangle(Left, Top, w, h);
        }

        Rectangle from;
        double fromX, fromY;

        /// <summary>The page reports the pointer in screen coordinates, so a pen, a finger and a mouse all work the same.</summary>
        void Drag(string edge, string phase, double x, double y)
        {
            x *= Dpi;
            y *= Dpi;
            if (phase == "start")
            {
                from = Bounds;
                fromX = x;
                fromY = y;
                if (edge == "title") Look();
                return;
            }
            int dx = (int)(x - fromX), dy = (int)(y - fromY);
            if (settings.Docked)
            {
                if (edge != "title" || Math.Abs(dx) + Math.Abs(dy) < Px(10)) return;
                Undock();
                from = new Rectangle((int)Math.Max(from.X, x - Width + Px(20)) - dx, from.Y, Width, Height); // the title stays under the pointer
            }
            var r = from;
            if (edge == "title")
            {
                r.Offset(dx, dy);
                var over = palettes?.Find(p => p.Bounds.Contains((int)x, (int)y));
                if (phase == "end")
                {
                    ghost?.Hide();
                    if (over != null) { DockOn(over); return; }
                }
                else (ghost ?? (ghost = new Ghost(csp))).Over(over?.Bounds ?? Rectangle.Empty);
            }
            else
            {
                if (edge.EndsWith("right")) r.Width = Math.Max(Px(MinW), r.Width + dx);
                if (edge.EndsWith("left")) { var w = Math.Max(Px(MinW), r.Width - dx); r.X = r.Right - w; r.Width = w; }
                if (edge.StartsWith("bottom") && !settings.Compact) r.Height = Math.Max(Px(MinH), r.Height + dy);
                if (edge == "top" && !settings.Compact) { var h = Math.Max(Px(MinH), r.Height - dy); r.Y = r.Bottom - h; r.Height = h; }
            }
            Bounds = r;
            if (phase != "end") return;
            settings.X = Left;
            settings.Y = Top;
            if (settings.Compact) settings.CompactW = Width; else { settings.W = Width; if (!minimized) settings.H = Height; }
            settings.Save();
        }

        // ── docking ──

        void DockOn(Palette p)
        {
            settings.Docked = true;
            Settle(p);
            Page("onDock", true);
        }

        void Undock()
        {
            settings.Docked = minimized = false;
            home = null;
            settings.Save();
            Page("onDock", false);
            Fit();
        }

        /// <summary>Takes the palette's place, and remembers where it is for the next start.</summary>
        void Settle(Palette p)
        {
            home = p;
            var c = Native.Bounds(csp);
            settings.DockRight = p.Bounds.X > c.X + c.Width / 2;
            settings.DockX = settings.DockRight ? c.Right - p.Bounds.X : p.Bounds.X - c.X;
            settings.DockY = p.Bounds.Y - c.Y;
            settings.DockId = p.Id;
            settings.Save();
            Bounds = p.Bounds;
            Skin(p);
            ShowOrHide();
        }

        void MoveAlong()
        {
            if (home == null || Native.IsIconic(csp)) return;
            var c = Native.Bounds(csp);
            if (c.Size != frame.Size) return; // resized, not moved: Follow looks again
            home.Bounds.Offset(c.X - frame.X, c.Y - frame.Y);
            frame = c;
            Bounds = home.Bounds;
        }

        /// <summary>Several times a second: is the palette it covers still there? Only when not, look at the whole window again.</summary>
        void Follow()
        {
            if (destroyed || looking || !Native.IsWindow(csp) || Native.IsIconic(csp)) return;
            if (settings.Docked && home != null)
            {
                MoveAlong();
                if (!Palettes.StillThere(csp, home)) Look();
                return;
            }
            // floating it needs one look, for the theme; waiting for its palette it looks when the canvas changes size
            // (columns opening and closing do that), and now and then
            if (!settings.Docked && skinned) return;
            if (--lookAgain <= 0 || Canvas() != canvas || Native.Bounds(csp) != frame) Look();
        }

        Rectangle Canvas()
        {
            var biggest = Rectangle.Empty;
            foreach (var h in Native.Descendants(csp))
            {
                var r = Native.Bounds(h);
                if (Native.IsWindowVisible(h) && r.Width * r.Height > biggest.Width * biggest.Height) biggest = r;
            }
            return biggest;
        }

        /// <summary>Reads Clip Studio's palettes off its window, on a worker thread: both programs share an input queue, so this one must never block.</summary>
        async void Look()
        {
            if (looking) return;
            looking = true;
            lookAgain = 20;
            canvas = Canvas();
            frame = Native.Bounds(csp);
            var all = await Task.Run(() => { try { return Palettes.Find(csp); } catch (Exception) { return new List<Palette>(); } });
            looking = false;
            if (destroyed || IsDisposed) return;
            palettes = all;
            if (!settings.Docked)
            {
                if (all.Count > 0) Skin(all[0]);
                return;
            }
            var p = Known(all);
            if (p != null) { misses = 0; Settle(p); return; }
            // one miss can be Clip Studio halfway through redrawing; the second is a palette that is really gone
            if (++misses > 1) { home = null; ShowOrHide(); }
            lookAgain = Math.Min(20, 2 * misses);
        }

        /// <summary>The palette it was docked on: the same first tab, or else the one in the same place.</summary>
        Palette Known(List<Palette> all)
        {
            var c = Native.Bounds(csp);
            var x = settings.DockRight ? c.Right - settings.DockX : c.X + settings.DockX;
            var y = c.Y + settings.DockY;
            int Far(Palette p) => Math.Abs(p.Bounds.X - x) + Math.Abs(p.Bounds.Y - y);
            all.Sort((a, b) => Far(a).CompareTo(Far(b)));
            return all.Find(p => p.Id == settings.DockId) ?? all.Find(p => Far(p) < Px(48));
        }

        /// <summary>Clip Studio's own colours and strip height, so the panel matches any theme and interface size.</summary>
        void Skin(Palette p)
        {
            skinned = ready;
            titleCss = (int)Math.Round((p.Strip + 1) / Dpi);
            Page("onSkin", new { strip = "#" + p.StripColor.ToString("x6"), body = "#" + p.BodyColor.ToString("x6"), line = "#" + p.LineColor.ToString("x6"), title = titleCss });
        }

        /// <summary>Marks the palette a drop would cover.</summary>
        sealed class Ghost : Form
        {
            public Ghost(IntPtr csp)
            {
                FormBorderStyle = FormBorderStyle.None;
                StartPosition = FormStartPosition.Manual;
                BackColor = Color.FromArgb(120, 150, 215);
                Opacity = .4;
                Native.SetWindowLongPtr(Handle, Native.GWLP_HWNDPARENT, csp);
            }
            protected override bool ShowWithoutActivation => true;
            protected override CreateParams CreateParams
            {
                get
                {
                    var p = base.CreateParams;
                    p.ExStyle |= Native.WS_EX_TOOLWINDOW | Native.WS_EX_NOACTIVATE | 0x20 /* WS_EX_TRANSPARENT: clicks go through */;
                    return p;
                }
            }
            public void Over(Rectangle r)
            {
                if (r.IsEmpty) { Hide(); return; }
                Bounds = r;
                if (!Visible) Show();
            }
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x21 /* WM_MOUSEACTIVATE */ && !typing) { m.Result = (IntPtr)3 /* MA_NOACTIVATE */; return; }
            base.WndProc(ref m);
            // The browser inside takes the focus on every press, whatever WM_MOUSEACTIVATE says. Hand it straight back,
            // so Clip Studio's shortcuts keep working, even while a colour is being dragged here.
            if (m.Msg != 0x06 /* WM_ACTIVATE */) return;
            if (((long)m.WParam & 0xFFFF) != 0) Later(() => { if (!typing) Activate(csp); });
            else if (typing) Later(() => { if (Native.GetActiveWindow() != Handle) Page("onLeft", null); });
        }
    }
}

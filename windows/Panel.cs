using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace OkPicker
{
    /// <summary>
    /// The palette. It floats, or takes the place of one of Clip Studio's docked palettes: dropped on one, it covers it
    /// exactly and follows it when the column is resized, collapsed or hidden. Clip Studio's main window owns it, so
    /// Windows keeps it above Clip Studio, minimises it along, leaves it out of Alt+Tab and the taskbar, and closes it
    /// with Clip Studio. It never takes the keyboard except while one of its fields is being typed in.
    /// </summary>
    sealed partial class Panel : Form
    {
        const int MinW = 180, MinH = 160;
        static readonly Color Ground = Color.FromArgb(83, 83, 83);

        readonly IntPtr csp;
        readonly uint cspPid;
        readonly Settings settings;
        // a picture or a link dropped on the panel would open in its place
        readonly WebView2 web = new WebView2
        {
            Dock = DockStyle.Fill,
            DefaultBackgroundColor = Ground,
            AllowExternalDrop = false
        };
        readonly JavaScriptSerializer json = new JavaScriptSerializer();
        CspClient client;
        CspColor? last;
        string status = "connecting";
        bool ready, typing, pressing, minimized, destroyed;
        /// <summary>Gives the page time to say that a press or a field is why the panel became active.</summary>
        readonly Timer handBack = new Timer { Interval = 200 };
        /// <summary>Runs while Alt is held for the eyedropper: the page cannot see a pick of the colour there already is.</summary>
        readonly Timer watchPick = new Timer { Interval = 30 };
        bool picking;
        /// <summary>Active for a whole tick. A press has only just begun when it is active for the first time.</summary>
        bool activeLastTick;
        IntPtr activeBefore;
        int fitCss, titleCss = 18;
        bool lookingForCode;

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
            handBack.Tick += (s, e) => { handBack.Stop(); HandBack(); };
            watchPick.Tick += (s, e) => WatchPick();
            // Clip Studio's window being dragged: go along at once, not at the next tick
            onMove = (hook, ev, h, obj, child, thread, time) => { if (h == csp && obj == 0 && home != null) Later(MoveAlong); };
            moveHook = Native.SetWinEventHook(
                Native.EVENT_OBJECT_LOCATIONCHANGE, Native.EVENT_OBJECT_LOCATIONCHANGE,
                IntPtr.Zero, onMove, cspPid, Native.GetWindowThreadProcessId(csp, out _), 0);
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

        /// <summary>Of the screen it is on. (WinForms' own DeviceDpi is that of the main screen.)</summary>
        double Dpi => settings.Dpi / 96.0;
        int Px(double css) => (int)Math.Round(css * Dpi);

        /// <summary>
        /// False once Clip Studio's window is gone (Windows destroys this one with it) or the browser inside has died. The
        /// host makes a new panel then, as soon as there is a Clip Studio.
        /// </summary>
        public bool Alive => !destroyed && Native.IsWindow(csp);

        protected override void OnHandleDestroyed(EventArgs e) { destroyed = true; base.OnHandleDestroyed(e); }

        protected override void Dispose(bool all)
        {
            if (all)
            {
                client?.Close();
                follow.Dispose();
                handBack.Dispose();
                watchPick.Dispose();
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
            Rescale(Native.GetDpiForWindow(h));
            Bounds = FirstBounds();
            Connect(settings.SavedPairing());
            try { await StartBrowser(); }
            catch (Exception e)
            {
                if (destroyed || IsDisposed) return;
                var advice = e is WebView2RuntimeNotFoundException
                    ? "It needs the Microsoft Edge WebView2 runtime, which is part of Windows 11."
                    : "Quit it from its icon next to the clock and start it again.";
                MessageBox.Show("OK Picker could not start its panel.\n\n" + e.Message + "\n\n" + advice, "OK Picker");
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
            core.ProcessFailed += (s, e) =>
            {
                if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited
                    || e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) destroyed = true;
            };
            core.SetVirtualHostNameToFolderMapping(
                "okpicker.local",
                Path.Combine(Path.GetDirectoryName(Application.ExecutablePath), "panel"),
                CoreWebView2HostResourceAccessKind.DenyCors);
            core.Navigate("https://okpicker.local/index.html");
        }

        /// <summary>
        /// The browser inside. That of a panel just closed can take a while to let go of the folder they share: until it does,
        /// this one is refused, and tries again.
        /// </summary>
        async Task StartBrowser()
        {
            var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Settings.Folder, "WebView"));
            var giveUp = DateTime.UtcNow.AddSeconds(20);
            while (!destroyed && !IsDisposed)
            {
                try
                {
                    await web.EnsureCoreWebView2Async(env);
                    return;
                }
                catch (COMException e) when (e.HResult == Native.E_IN_USE && DateTime.UtcNow < giveUp) { }
                await Task.Delay(300);
            }
        }

        /// <summary>Every half second from the host.</summary>
        public void Tick()
        {
            if (client != null)
                client.IdlePollMs = !Visible ? 2000 : Native.Pid(Native.GetForegroundWindow()) == cspPid || typing ? 100 : 1000;
            if (status == "unpaired" && !lookingForCode) LookForCode();
            ShowOrHide(); // along with Clip Studio when it is minimised
            if (activeLastTick) HandBack();
            activeLastTick = Native.GetActiveWindow() == Handle;
        }

        /// <summary>Asked for from the tray. If the palette it covers is not on screen, it floats instead.</summary>
        public void Reveal()
        {
            if (settings.Docked && home == null) Undock();
            Fit();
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
            if (p == null) { SetStatus("unpaired"); return; }
            SetStatus("connecting");
            var c = client = new CspClient(p);
            c.Status += s => Later(() =>
            {
                if (client != c) return;
                if (s == "unpaired") { settings.SavePairing(null); Connect(null); }
                else SetStatus(s);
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

        void SetStatus(string s)
        {
            status = s;
            Page("onStatus", new { state = s });
        }

        void SendColor(CspColor c)
        {
            Page("onCspColor", new
            {
                r = c.R,
                g = c.G,
                b = c.B,
                index = c.Index,
                transparent = c.Transparent,
                canSet = c.CanSet
            });
            // last: with it the page knows both
            Page("onSubColor", new { r = c.SubR, g = c.SubG, b = c.SubB });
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
                    Page("onStatus", new { state = status });
                    if (last != null) SendColor(last.Value);
                    Page("onDock", settings.Docked);
                    Page("onAuto", Settings.OpenWithClipStudio);
                    if (home != null || palettes?.Count > 0) Skin(home ?? palettes[0]);
                    ShowOrHide();
                    break;
                case "setColor": client?.SetColor((int)N(1), (int)N(2), (int)N(3)); break;
                case "eyedropper": HoldAlt((bool)a[1]); break;
                case "copy": try { Clipboard.SetText((string)a[1]); } catch (Exception) { } break;
                case "paste": try { Page("onPaste", Clipboard.GetText()); } catch (Exception) { } break;
                case "save": SaveFile((string)a[1], (string)a[3]); break;
                case "auto": Settings.OpenWithClipStudio = (bool)a[1]; break;
                case "typing": SetTyping((bool)a[1]); break;
                case "press": pressing = (bool)a[1]; HandBack(); break;
                case "frame": Frame((string)a[1]); break;
                case "drag": Drag((string)a[1], (string)a[2], N(3), N(4), N(5), N(6)); break;
            }
        }

        void HoldAlt(bool on)
        {
            client?.HoldAlt(on);
            picking = false;
            watchPick.Enabled = on;
        }

        void WatchPick()
        {
            var pressed = CanvasPressed();
            if (picking && !pressed) Page("onPicked", null);
            picking = pressed;
        }

        /// <summary>The mouse or pen is down on one of Clip Studio's windows, and not to move the canvas.</summary>
        bool CanvasPressed()
        {
            if (Native.GetAsyncKeyState(4 /* VK_MBUTTON */) < 0) return false;
            if (Native.Pid(Native.MouseOwner(csp)) == cspPid) return true;
            return Native.GetAsyncKeyState(1 /* VK_LBUTTON */) < 0 && Native.Pid(Native.WindowFromPoint(Cursor.Position)) == cspPid;
        }

        /// <summary>
        /// A field or a menu needs the keyboard, so the panel takes it for that long and then hands it back to the canvas.
        /// </summary>
        void SetTyping(bool on)
        {
            if (typing == on) return;
            typing = on;
            var ex = (long)Native.GetWindowLongPtr(Handle, Native.GWL_EXSTYLE);
            Native.SetWindowLongPtr(Handle, Native.GWL_EXSTYLE,
                (IntPtr)(on ? ex & ~Native.WS_EX_NOACTIVATE : ex | Native.WS_EX_NOACTIVATE));
            if (on) Activate(Handle); // the form passes the focus on to the page, which keeps its focused field
            else HandBack();
        }

        /// <summary>
        /// The browser inside takes the focus on every press, whatever WM_MOUSEACTIVATE says. Clip Studio gets it back, so
        /// its shortcuts keep working, but only once the press is over: taking the focus away under a held button ends
        /// the drag and closes the menu being clicked.
        /// </summary>
        void HandBack()
        {
            if (typing || pressing || Native.GetActiveWindow() != Handle) return;
            // a button is down and the page has been too busy to say so
            if (Native.ButtonDown() || Native.MouseOwner(Handle) != IntPtr.Zero) { handBack.Start(); return; }
            // behind an open dialog the main window is disabled: the keyboard is the dialog's
            Activate(!Native.IsWindowEnabled(csp) && Native.IsWindowEnabled(activeBefore) ? activeBefore : csp);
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
                    catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                    {
                        MessageBox.Show(this, "Not saved.\n\n" + e.Message, "OK Picker");
                    }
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

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x21 /* WM_MOUSEACTIVATE */ && !typing) { m.Result = (IntPtr)3 /* MA_NOACTIVATE */; return; }
            base.WndProc(ref m);
            if (m.Msg == 0x2E0 /* WM_DPICHANGED */) Rescale((int)((long)m.WParam & 0xFFFF));
            if (m.Msg == 0x7E /* WM_DISPLAYCHANGE */) Later(Fit);
            if (m.Msg != 0x06 /* WM_ACTIVATE */) return;
            // what was waited for belongs to the press before
            handBack.Stop();
            activeLastTick = false;
            if (((long)m.WParam & 0xFFFF) != 0)
            {
                activeBefore = m.LParam;
                handBack.Start();
            }
            else if (typing) Later(() => { if (Native.GetActiveWindow() != Handle) Page("onLeft", null); });
        }
    }
}

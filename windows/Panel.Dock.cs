using System;
using System.Collections.Generic;
using System.Drawing;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace OkPicker
{
    /// <summary>Taking the place of one of Clip Studio's palettes, and following it.</summary>
    sealed partial class Panel
    {
        readonly Timer follow = new Timer { Interval = 120 };
        readonly Native.WinEventProc onMove;
        readonly IntPtr moveHook;
        Palette home;            // the palette it covers; null while that one is not on screen
        List<Palette> palettes;  // as of the last look
        bool looking, skinned;
        int lookAgain, misses;
        Rectangle canvas, frame; // Clip Studio's canvas and window when the palettes were last looked for
        Ghost ghost;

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

        /// <summary>
        /// Several times a second: is the palette it covers still there? Only when not, look at the whole window again.
        /// </summary>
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

        /// <summary>
        /// Reads Clip Studio's palettes off its window, on a worker thread: both programs share an input queue, so this
        /// one must never block.
        /// </summary>
        async void Look()
        {
            if (looking) return;
            looking = true;
            lookAgain = 20;
            canvas = Canvas();
            frame = Native.Bounds(csp);
            var all = await Task.Run(() =>
            {
                try
                {
                    return Palettes.Find(csp);
                }
                catch (Exception)
                {
                    return new List<Palette>();
                }
            });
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
            Page("onSkin", new
            {
                strip = "#" + p.StripColor.ToString("x6"),
                body = "#" + p.BodyColor.ToString("x6"),
                line = "#" + p.LineColor.ToString("x6"),
                title = titleCss
            });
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
                    p.ExStyle |= Native.WS_EX_TOOLWINDOW | Native.WS_EX_NOACTIVATE
                        | 0x20 /* WS_EX_TRANSPARENT: clicks go through */;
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
    }
}

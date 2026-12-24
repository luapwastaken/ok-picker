using System;
using System.Drawing;
using System.Windows.Forms;

namespace OkPicker
{
    /// <summary>Where it floats and how big it is: the first place, the size each mode asks for, dragging and resizing.</summary>
    sealed partial class Panel
    {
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

        /// <summary>
        /// The size the mode asks for: by hand in Full, the contents' height in Compact, the title bar when minimised.
        /// </summary>
        void Fit()
        {
            if (settings.Docked) { if (home != null) Bounds = home.Bounds; return; }
            var w = settings.Compact ? settings.CompactW : settings.W;
            var h = minimized ? Px(titleCss)
                : settings.Compact && fitCss > 0 ? Math.Min(Px(fitCss), Math.Max(Px(MinH), Screen.FromRectangle(Bounds).WorkingArea.Bottom - Top))
                : settings.H;
            Bounds = new Rectangle(Left, Top, w, h);
        }

        Rectangle from;
        double fromX, fromY, originX, originY;

        /// <summary>
        /// The page reports the pointer in screen coordinates, so a pen, a finger and a mouse all work the same. Next to a
        /// screen with another scale those start from somewhere else than Windows' own; where the pointer is in the page
        /// (px, py) tells by how much, at the start, while the window stands still.
        /// </summary>
        void Drag(string edge, string phase, double x, double y, double px, double py)
        {
            if (phase == "start")
            {
                var page = web.PointToScreen(Point.Empty);
                originX = page.X + (px - x) * Dpi;
                originY = page.Y + (py - y) * Dpi;
            }
            x = originX + x * Dpi;
            y = originY + y * Dpi;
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
                if (edge == "top" && !settings.Compact)
                {
                    var h = Math.Max(Px(MinH), r.Height - dy);
                    r.Y = r.Bottom - h;
                    r.Height = h;
                }
            }
            Bounds = r;
            if (phase != "end") return;
            settings.X = Left;
            settings.Y = Top;
            if (settings.Compact) settings.CompactW = Width; else { settings.W = Width; if (!minimized) settings.H = Height; }
            settings.Save();
        }
    }
}

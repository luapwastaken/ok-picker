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
            return OnScreen(new Rectangle(c.Right - settings.W - Px(340), c.Top + Px(120), w, settings.H));
        }

        /// <summary>
        /// No bigger than the screen, and with enough of the title on it, clear of the taskbar, to drag it back.
        /// </summary>
        Rectangle OnScreen(Rectangle r)
        {
            var s = Screen.FromRectangle(r).WorkingArea;
            r.Width = Math.Min(r.Width, s.Width);
            r.Height = Math.Min(r.Height, s.Height);
            r.X = Math.Max(s.Left + Px(100) - r.Width, Math.Min(r.X, s.Right - Px(60)));
            r.Y = Math.Max(s.Top, Math.Min(r.Y, s.Bottom - Px(40)));
            return r;
        }

        /// <summary>
        /// Sizes are kept in screen pixels, with the scale they belong to: on a screen with another one (the first run
        /// on a scaled screen, too) they grow or shrink along.
        /// </summary>
        void Rescale(int dpi)
        {
            if (dpi == settings.Dpi || dpi < 96) return;
            int Now(int size) => (int)Math.Round((double)size * dpi / settings.Dpi);
            settings.W = Now(settings.W);
            settings.H = Now(settings.H);
            settings.CompactW = Now(settings.CompactW);
            settings.Dpi = dpi;
            rescaled = true;
            Fit();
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
            Bounds = OnScreen(new Rectangle(Left, Top, w, h));
        }

        Rectangle from;
        double fromX, fromY, originX, originY;
        bool rescaled; // during the drag under way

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
                rescaled = false;
            }
            x = originX + x * Dpi;
            y = originY + y * Dpi;
            if (rescaled)
            {
                // on another screen now, where the page counts from somewhere else and in other pixels
                x = Cursor.Position.X;
                y = Cursor.Position.Y;
            }
            if (phase == "start")
            {
                from = Bounds;
                fromX = x;
                fromY = y;
                if (edge == "title") Look();
                return;
            }
            int dx = (int)(x - fromX), dy = (int)(y - fromY);
            var nudged = Math.Abs(dx) + Math.Abs(dy) < Px(10);
            if (settings.Docked)
            {
                if (edge != "title" || nudged) return;
                Undock();
                from.X = (int)Math.Max(from.X, x - Width + Px(20)) - dx; // the title stays under the pointer
            }
            var r = from;
            if (edge == "title")
            {
                // the size can change on the way: the contents in Compact, another screen
                r = new Rectangle(from.X + dx, from.Y + dy, Width, Height);
                var over = nudged ? null : palettes?.Find(p => p.Bounds.Contains((int)x, (int)y));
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
                // at once, for Fit: in Compact the page answers each new width with a new height
                if (settings.Compact)
                {
                    settings.CompactW = r.Width;
                    r.Height = Height;
                }
                else
                {
                    settings.W = r.Width;
                    settings.H = r.Height;
                }
            }
            Bounds = r;
            if (phase != "end") return;
            Fit();
            settings.X = Left;
            settings.Y = Top;
            settings.Save();
        }
    }
}

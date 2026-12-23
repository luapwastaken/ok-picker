using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Runtime.InteropServices;

namespace OkPicker
{
    /// <summary>
    /// One of Clip Studio's docked palettes, in screen pixels: from its title strip to its bottom, without the lines
    /// around it.
    /// </summary>
    sealed class Palette
    {
        public Rectangle Bounds;
        /// <summary>Height of the title strip.</summary>
        public int Strip;
        public int StripColor, BodyColor, LineColor;
        /// <summary>A hash of the title strip's first tab: tells palettes apart after they moved.</summary>
        public int Id;
        // the ≡ mark, relative to Bounds
        internal int MarkX, MarkY, MarkLength, MarkStep;
        /// <summary>The colours just past its right end and just below it.</summary>
        internal int Beside, Below;
    }

    /// <summary>
    /// Clip Studio draws its palettes itself, in one big window, so there are no windows to ask for their places. They
    /// are found by what they look like: every palette starts with a ≡ mark on a plain title strip, inside thin lines.
    /// Sizes and colours are read off the picture, never assumed, so themes, interface sizes and scaling all work.
    /// </summary>
    static class Palettes
    {
        const int MinWidth = 100, MinHeight = 60;

        /// <summary>A copy of part of a window's own surface, right even where other windows cover it. RGB per pixel.</summary>
        sealed class Picture
        {
            public readonly int W, H;
            readonly int[] px;
            public Picture(Bitmap b)
            {
                W = b.Width;
                H = b.Height;
                px = new int[W * H];
                var d = b.LockBits(new Rectangle(0, 0, W, H), ImageLockMode.ReadOnly, PixelFormat.Format32bppRgb);
                Marshal.Copy(d.Scan0, px, 0, px.Length);
                b.UnlockBits(d);
            }
            public int this[int x, int y] => x < 0 || y < 0 || x >= W || y >= H ? -1 : px[y * W + x] & 0xFFFFFF;

            public static Picture Of(IntPtr window, Rectangle part)
            {
                if (part.Width < 1 || part.Height < 1) return null;
                using (var b = new Bitmap(part.Width, part.Height, PixelFormat.Format32bppRgb))
                {
                    using (var g = Graphics.FromImage(b))
                    {
                        var from = Native.GetWindowDC(window);
                        var to = g.GetHdc();
                        Native.BitBlt(to, 0, 0, part.Width, part.Height, from, part.X, part.Y, 0x00CC0020 /* SRCCOPY */);
                        g.ReleaseHdc(to);
                        Native.ReleaseDC(window, from);
                    }
                    return new Picture(b);
                }
            }
        }

        public static List<Palette> Find(IntPtr csp)
        {
            var w = Native.Bounds(csp);
            // the canvas is a window of its own: nothing to look for there
            var canvas = Native.Descendants(csp)
                .Where(Native.IsWindowVisible)
                .Select(Native.Bounds)
                .Where(r => r.Width > 1)
                .ToList();
            foreach (var r in canvas.ToArray()) { canvas.Remove(r); r.Offset(-w.X, -w.Y); canvas.Add(r); }
            var all = Find(Picture.Of(csp, new Rectangle(0, 0, w.Width, w.Height)), canvas);
            foreach (var p in all) p.Bounds.Offset(w.Location);
            return all;
        }

        /// <summary>The same on a picture of Clip Studio's window, for --check.</summary>
        public static List<Palette> Find(Bitmap b) => Find(new Picture(b), new List<Rectangle>());

        static List<Palette> Find(Picture p, List<Rectangle> skip)
        {
            var found = new List<Palette>();
            if (p == null) return found;
            for (var y = 4; y < p.H - 40; y++)
                for (var x = 4; x < p.W - MinWidth; x++)
                {
                    var hole = skip.FirstOrDefault(r => r.Contains(x, y));
                    if (hole.Width > 0) { x = hole.Right; continue; }
                    if (p[x, y] == p[x - 1, y] || !Mark(p, x, y, out var len, out var step)) continue;
                    var pal = Frame(p, x, y, len, step);
                    if (pal != null) found.Add(pal);
                }
            // a palette ends above the next one in its column
            foreach (var a in found)
                foreach (var b in found)
                    if (b.Bounds.X == a.Bounds.X && b.Bounds.Y > a.Bounds.Y && b.Bounds.Y < a.Bounds.Bottom)
                    {
                        var bottom = b.Bounds.Y;
                        while (p[a.Bounds.X, bottom - 1] == a.LineColor) bottom--;
                        a.Bounds.Height = bottom - a.Bounds.Y;
                    }
            found.RemoveAll(a => a.Bounds.Height < MinHeight);
            foreach (var a in found) { a.Beside = p[a.Bounds.Right, a.Bounds.Y + 1]; a.Below = p[a.Bounds.X, a.Bounds.Bottom]; }
            return found;
        }

        /// <summary>Three equal bars, evenly spaced, on one flat colour. x, y is the top left pixel of the first.</summary>
        static bool Mark(Picture p, int x, int y, out int len, out int step)
        {
            len = step = 0;
            var bg = p[x - 1, y];
            if (p[x - 2, y] != bg || p[x, y - 1] != bg) return false;
            while (len < 32 && p[x + len, y] != bg) len++;
            if (len < 5 || len >= 32 || p[x + len + 1, y] != bg) return false;
            // the bars are 1 pixel thick at 100 %, more when scaled
            var thick = 1;
            while (thick < 5 && p[x + len / 2, y + thick] != bg) thick++;
            for (step = thick + 1; step < len && p[x + len / 2, y + step] == bg; step++) { }
            if (step * 1.6 > len || step * 3.4 < len) return false;
            for (var i = 0; i < len; i++)
            {
                if (p[x + i, y] == bg || p[x + i, y + step] == bg || p[x + i, y + 2 * step] == bg) return false;
                if (p[x + i, y - 1] != bg || p[x + i, y + step - 1] != bg
                    || p[x + i, y + 2 * step - 1] != bg || p[x + i, y + 2 * step + thick] != bg)
                    return false;
            }
            return p[x - 1, y + step] == bg && p[x + len, y + 2 * step] == bg;
        }

        /// <summary>From the ≡ mark out to the lines around the palette.</summary>
        static Palette Frame(Picture p, int x, int y, int len, int step)
        {
            var strip = p[x - 1, y];
            int left = x, top = y;
            while (p[left - 1, y] == strip) left--;
            while (p[x, top - 1] == strip) top--;
            if (x - left > 2 * len || y - top > 2 * len) return null;
            var right = left;
            while (p[right, top + 1] == strip) right++;
            if (right - left < MinWidth) return null;
            var line = p[left - 1, y];
            var height = 0;
            while (p[left, top + height] == strip) height++;
            var bottom = top;
            while (p[left - 1, bottom] == line) bottom++;
            var id = 17;
            for (var j = top + 1; j < top + height; j++)
                for (var i = x + len + 1; i < Math.Min(right, left + 7 * height); i++) id = unchecked(id * 31 + p[i, j]);
            return new Palette
            {
                Bounds = Rectangle.FromLTRB(left, top, right, bottom),
                Strip = height,
                StripColor = strip,
                BodyColor = p[left, top + height],
                LineColor = line,
                Id = id,
                MarkX = x - left,
                MarkY = y - top,
                MarkLength = len,
                MarkStep = step,
            };
        }

        /// <summary>
        /// Is the palette still exactly there? Looks at three small spots, so it can be asked many times a second.
        /// </summary>
        public static bool StillThere(IntPtr csp, Palette a)
        {
            var w = Native.Bounds(csp);
            var r = a.Bounds;
            r.Offset(-w.X, -w.Y);
            // the ≡ mark in its corner
            var p = Picture.Of(csp, new Rectangle(r.X - 1, r.Y - 1, a.MarkX + a.MarkLength + 3, a.Strip + 1));
            if (p == null || p[0, a.MarkY + 1] != a.LineColor || p[1, 1] != a.StripColor || p[1, 0] == a.StripColor) return false;
            for (var i = 0; i < 3; i++)
                if (p[a.MarkX + 1 + a.MarkLength / 2, a.MarkY + 1 + i * a.MarkStep] == a.StripColor
                    || p[a.MarkX, a.MarkY + 1 + i * a.MarkStep] != a.StripColor)
                    return false;
            // its right and bottom ends
            p = Picture.Of(csp, new Rectangle(r.Right - 1, r.Y + 1, 2, 1));
            if (p[0, 0] != a.StripColor || (a.Beside >= 0 && p[1, 0] != a.Beside)) return false;
            return a.Below < 0 || Picture.Of(csp, new Rectangle(r.X, r.Bottom, 1, 1))[0, 0] == a.Below;
        }
    }
}

using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace OkPicker
{
    static class Native
    {
        public const int WS_EX_NOACTIVATE = 0x08000000, WS_EX_TOOLWINDOW = 0x80,
            GWL_EXSTYLE = -20, GWLP_HWNDPARENT = -8, GW_OWNER = 4;
        /// <summary>ERROR_BUSY, "The requested resource is in use", as an exception carries it.</summary>
        public const int E_IN_USE = unchecked((int)0x800700AA);
        public const uint EVENT_OBJECT_SHOW = 0x8002, EVENT_OBJECT_HIDE = 0x8003, EVENT_OBJECT_LOCATIONCHANGE = 0x800B;
        public const uint SWP_NOSIZE = 1, SWP_NOMOVE = 2, SWP_NOZORDER = 4, SWP_NOACTIVATE = 0x10, SWP_SHOWWINDOW = 0x40;

        public delegate bool EnumProc(IntPtr h, IntPtr l);
        public delegate void WinEventProc(IntPtr hook, uint ev, IntPtr h, int obj, int child, uint thread, uint time);

        [StructLayout(LayoutKind.Sequential)]
        public struct RECT { public int L, T, R, B; public Rectangle Rect => Rectangle.FromLTRB(L, T, R, B); }

        [StructLayout(LayoutKind.Sequential)]
        struct GUITHREADINFO
        {
            public int Size, Flags;
            public IntPtr Active, Focus, Capture, MenuOwner, MoveSize, Caret;
            public RECT CaretPlace;
        }

        [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref GUITHREADINFO g);
        [DllImport("user32.dll")] public static extern short GetAsyncKeyState(int key);
        [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(Point p);
        [DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr h);
        [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
        [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr h, EnumProc f, IntPtr l);
        [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr h);
        [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr h, int cmd);
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW")]
        public static extern IntPtr SetWindowLongPtr(IntPtr h, int i, IntPtr v);
        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")] public static extern IntPtr GetWindowLongPtr(IntPtr h, int i);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] public static extern IntPtr SetActiveWindow(IntPtr h);
        [DllImport("user32.dll")] public static extern IntPtr GetActiveWindow();
        [DllImport("user32.dll")]
        public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int hh, uint flags);
        [DllImport("user32.dll")] public static extern int GetDpiForWindow(IntPtr h);
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] public static extern IntPtr GetWindowDC(IntPtr h);
        [DllImport("user32.dll")] public static extern int ReleaseDC(IntPtr h, IntPtr dc);
        [DllImport("gdi32.dll")]
        public static extern bool BitBlt(IntPtr to, int x, int y, int w, int h, IntPtr from, int fx, int fy, uint op);
        [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
        [DllImport("user32.dll")]
        public static extern IntPtr SetWinEventHook(uint min, uint max, IntPtr mod, WinEventProc f, uint pid, uint tid, uint flags);
        [DllImport("user32.dll")] public static extern bool UnhookWinEvent(IntPtr h);
        [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        static extern bool QueryFullProcessImageNameW(IntPtr h, uint flags, StringBuilder s, ref uint n);

        public static string Text(IntPtr h) { var s = new StringBuilder(256); GetWindowTextW(h, s, 256); return s.ToString(); }
        public static string Class(IntPtr h) { var s = new StringBuilder(256); GetClassNameW(h, s, 256); return s.ToString(); }
        public static uint Pid(IntPtr h) { GetWindowThreadProcessId(h, out var p); return p; }
        public static Rectangle Bounds(IntPtr h) { GetWindowRect(h, out var r); return r.Rect; }

        public static string ExeName(uint pid)
        {
            var p = OpenProcess(0x1000 /* query limited information */, false, pid);
            if (p == IntPtr.Zero) return "";
            try
            {
                var s = new StringBuilder(1024);
                uint n = 1024;
                return QueryFullProcessImageNameW(p, 0, s, ref n) ? Path.GetFileNameWithoutExtension(s.ToString()) : "";
            }
            finally { CloseHandle(p); }
        }

        public static List<IntPtr> TopLevel()
        {
            var all = new List<IntPtr>();
            EnumWindows((h, l) => { all.Add(h); return true; }, IntPtr.Zero);
            return all;
        }

        public static List<IntPtr> Descendants(IntPtr root)
        {
            var all = new List<IntPtr>();
            EnumChildWindows(root, (h, l) => { all.Add(h); return true; }, IntPtr.Zero);
            return all;
        }

        /// <summary>The left or the right button, whichever Windows is set to use first.</summary>
        public static bool ButtonDown()
        {
            return GetAsyncKeyState(1 /* VK_LBUTTON */) < 0 || GetAsyncKeyState(2 /* VK_RBUTTON */) < 0;
        }

        /// <summary>The window that has the mouse, of those on the same thread as this one.</summary>
        public static IntPtr MouseOwner(IntPtr h)
        {
            var g = new GUITHREADINFO { Size = Marshal.SizeOf(typeof(GUITHREADINFO)) };
            return GetGUIThreadInfo(GetWindowThreadProcessId(h, out _), ref g) ? g.Capture : IntPtr.Zero;
        }

        /// <summary>A window's own pixels, wherever it is on screen and whatever covers it.</summary>
        public static Bitmap Capture(IntPtr h)
        {
            var r = Bounds(h);
            if (r.Width < 1 || r.Height < 1) return null;
            var bmp = new Bitmap(r.Width, r.Height, System.Drawing.Imaging.PixelFormat.Format32bppRgb);
            using (var g = Graphics.FromImage(bmp))
            {
                var dc = g.GetHdc();
                PrintWindow(h, dc, 2 /* PW_RENDERFULLCONTENT */);
                g.ReleaseHdc(dc);
            }
            return bmp;
        }
    }
}

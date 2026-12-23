using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using ZXing;
using ZXing.Common;

namespace OkPicker
{
    /// <summary>
    /// Finds the pairing code while Clip Studio's "Connect to smartphone" window is open. Only Clip Studio's own
    /// windows are read, never the screen.
    /// </summary>
    static class QrWatch
    {
        public static Pairing Find(uint cspPid, IntPtr main)
        {
            // the code comes up in a window of its own
            var windows = Native.TopLevel()
                .Where(h => h != main && Native.IsWindowVisible(h) && !Native.IsIconic(h) && Native.Pid(h) == cspPid)
                .Select(h => new { h, r = Native.Bounds(h) })
                .Where(w => w.r.Width >= 150 && w.r.Height >= 150);
            foreach (var w in windows)
                using (var bmp = Native.Capture(w.h))
                {
                    var p = bmp == null ? null : Decode(bmp);
                    if (p != null) return p;
                }
            return null;
        }

        public static Pairing Decode(Bitmap bmp)
        {
            var data = bmp.LockBits(new Rectangle(0, 0, bmp.Width, bmp.Height),
                System.Drawing.Imaging.ImageLockMode.ReadOnly,
                System.Drawing.Imaging.PixelFormat.Format32bppRgb);
            var px = new byte[data.Stride * data.Height];
            System.Runtime.InteropServices.Marshal.Copy(data.Scan0, px, 0, px.Length);
            bmp.UnlockBits(data);
            var source = new RGBLuminanceSource(px, bmp.Width, bmp.Height, RGBLuminanceSource.BitmapFormat.BGR32);
            var hints = new Dictionary<DecodeHintType, object>
            {
                { DecodeHintType.TRY_HARDER, true },
                { DecodeHintType.POSSIBLE_FORMATS, new List<BarcodeFormat> { BarcodeFormat.QR_CODE } }
            };
            var hit = new MultiFormatReader().decode(new BinaryBitmap(new HybridBinarizer(source)), hints);
            return Pairing.FromUrl(hit?.Text);
        }
    }
}

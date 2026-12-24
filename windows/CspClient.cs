using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace OkPicker
{
    /// <summary>What the "Connect to smartphone" QR code holds (docs/PROTOCOL.md).</summary>
    sealed class Pairing
    {
        public int Port;
        public string Generation;
        /// <summary>The one-time password from the QR code, for a first login.</summary>
        public string QrPassword;
        /// <summary>The password this client chose at pairing, for every later login.</summary>
        public string SavedPassword;

        public static Pairing FromUrl(string url)
        {
            var m = Regex.Match(url ?? "", @"^https://companion\.clip-studio\.com/rc/.*[?&]s=((?:[0-9a-fA-F]{2})+)");
            if (!m.Success) return null;
            var f = Encoding.UTF8.GetString(Wire.Xor(Wire.Unhex(m.Groups[1].Value), Wire.QrKey)).Split('\t');
            int port;
            if (f.Length < 4 || !int.TryParse(f[1], out port)) return null;
            return new Pairing { Port = port, QrPassword = f[2], Generation = f[3] };
        }
    }

    /// <summary>One frame of the Companion Mode protocol, and its scrambling.</summary>
    static class Wire
    {
        public const byte Command = 0x01, Ok = 0x06, Error = 0x15;
        const char Sep = (char)0x1E, Tail = (char)0x0B;
        public static readonly byte[] QrKey = { 0x74, 0xB2, 0x92, 0x5B, 0x4A, 0x21, 0xDA };
        static readonly byte[] AuthKey = { 0xB6, 0xD5, 0x92, 0xC4, 0xA7, 0x83, 0xE1 };

        public static byte[] Xor(byte[] b, byte[] key) => b.Select((x, i) => (byte)(x ^ key[i % key.Length])).ToArray();
        public static byte[] Unhex(string s) => Enumerable.Range(0, s.Length / 2)
            .Select(i => Convert.ToByte(s.Substring(i * 2, 2), 16))
            .ToArray();
        public static string AuthHex(string s) =>
            string.Concat(Xor(Encoding.UTF8.GetBytes(s), AuthKey).Select(b => b.ToString("x2")));

        public static byte[] Encode(byte type, string command, long serial, string detail)
        {
            var fields = new[]
            {
                "$tcp_remote_command_protocol_version=1.0",
                "$command=" + command,
                "$serial=" + serial,
                "$detail=" + detail
            };
            return Encoding.UTF8.GetBytes((char)type + string.Concat(fields.Select(f => f + Sep)) + '\0');
        }

        public struct Frame { public byte Type; public string Command, Detail; public long Serial; }

        public static Frame Read(Stream s)
        {
            var type = s.ReadByte();
            var buf = new MemoryStream();
            int b = type;
            while (b >= 0 && (b = s.ReadByte()) > 0) buf.WriteByte((byte)b);
            if (b < 0) throw new EndOfStreamException("Clip Studio closed the connection");
            var f = new Frame { Type = (byte)type, Command = "", Detail = "", Serial = -1 };
            foreach (var part in Encoding.UTF8.GetString(buf.ToArray()).Split(Sep))
            {
                var eq = part.IndexOf('=');
                if (eq < 0) continue;
                var v = part.Substring(eq + 1);
                switch (part.Substring(0, eq))
                {
                    case "$command": f.Command = v; break;
                    case "$serial": long.TryParse(v, out f.Serial); break;
                    case "$detail": f.Detail = v.Split(Tail)[0]; break; // a binary tail can follow; not used
                }
            }
            return f;
        }
    }

    struct CspColor
    {
        public int R, G, B, Index, SubR, SubG, SubB;
        public bool Transparent, CanSet;
    }

    /// <summary>
    /// The Companion Mode client. One worker thread, strictly request and reply. Events arrive on that thread.
    /// </summary>
    sealed class CspClient
    {
        const string ReconnectMarker = "{{(([[reconnection request marker]]))}}\r\n";
        const int FastPollMs = 30, BurstMs = 1500;
        static readonly string[] Refusals = { "VersionMismatch", "PasswordMismatch", "ServerUnready" };

        /// <summary>State in the panel's words: connected, disconnected, unpaired.</summary>
        public event Action<string> Status;
        public event Action<CspColor> Color;
        /// <summary>A first pairing worked: save this to reconnect without a QR code.</summary>
        public event Action<Pairing> Paired;

        readonly Pairing pairing;
        readonly AutoResetEvent wake = new AutoResetEvent(false);
        readonly JavaScriptSerializer json = new JavaScriptSerializer();
        volatile bool running = true;
        TcpClient tcp;
        int[] wantColor;
        volatile bool wantAlt;
        volatile bool altIsDown;
        Thread worker;
        long serial;

        /// <summary>Time between reads while nothing changes. While the colour moves it reads every 30 ms.</summary>
        public volatile int IdlePollMs = 100;

        public CspClient(Pairing p) { pairing = p; }
        public void Start()
        {
            worker = new Thread(Run) { IsBackground = true, Name = "csp" };
            worker.Start();
        }
        /// <summary>One in flight, the latest wins.</summary>
        public void SetColor(int r, int g, int b) { Volatile.Write(ref wantColor, new[] { r, g, b }); wake.Set(); }
        /// <summary>Holds or releases Alt inside Clip Studio, which turns a brush into its eyedropper.</summary>
        public void HoldAlt(bool down) { wantAlt = down; wake.Set(); }
        public void Close()
        {
            running = false;
            wake.Set();
            if (altIsDown) worker.Join(300); // it lets go of Alt first, or Clip Studio would go on picking colours
            try { tcp?.Close(); } catch { }
        }

        static long Now => System.Diagnostics.Stopwatch.GetTimestamp() * 1000 / System.Diagnostics.Stopwatch.Frequency;

        void Run()
        {
            var backoff = 300;
            while (running)
            {
                try
                {
                    using (var c = new TcpClient { NoDelay = true, ReceiveTimeout = 5000, SendTimeout = 5000 })
                    {
                        tcp = c;
                        c.Connect("127.0.0.1", pairing.Port);
                        var io = c.GetStream();
                        serial = 0;
                        var refused = Login(io);
                        if (refused == null)
                        {
                            backoff = 300;
                            Status?.Invoke("connected");
                            Session(io);
                        }
                        else if (IsFinal(refused))
                        {
                            if (running) Status?.Invoke("unpaired");
                            return;
                        }
                    }
                }
                catch (Exception)
                {
                    // not listening yet, busy for too long, closed: all the same to the person, and all tried again
                    if (running) Status?.Invoke("disconnected");
                }
                if (!running) return;
                Thread.Sleep(backoff);
                backoff = Math.Min(backoff * 2, 3000);
            }
        }

        /// <summary>
        /// A pairing that has worked is given up only when Clip Studio says that its password is no longer good. A code just
        /// read is given up at once: the next look at it, or at a newer one, tries again.
        /// </summary>
        bool IsFinal(string refused) =>
            refused == "PasswordMismatch" || refused == "VersionMismatch"
            || (pairing.SavedPassword == null && refused != "ServerUnready");

        static void Write(Stream io, byte[] b) { io.Write(b, 0, b.Length); }

        Wire.Frame Request(BufferedReader io, string command, object detail)
        {
            var s = serial++;
            Write(io.Stream, Wire.Encode(Wire.Command, command, s, detail == null ? "" : json.Serialize(detail)));
            while (true)
            {
                var f = Wire.Read(io);
                // Clip Studio waits for an acknowledgement of every command it starts
                if (f.Type == Wire.Command) Write(io.Stream, Wire.Encode(Wire.Ok, f.Command, f.Serial, ""));
                else if (f.Serial == s) return f;
            }
        }

        /// <summary>Buffered reads over the socket; writes go straight to it.</summary>
        sealed class BufferedReader : Stream
        {
            public readonly Stream Stream;
            readonly byte[] buf = new byte[8192];
            int at, len;
            public BufferedReader(Stream s) { Stream = s; }
            public override int ReadByte()
            {
                if (at == len) { len = Stream.Read(buf, 0, buf.Length); at = 0; if (len <= 0) { len = 0; return -1; } }
                return buf[at++];
            }
            public override int Read(byte[] b, int o, int n) { throw new NotSupportedException(); }
            public override bool CanRead => true;
            public override bool CanSeek => false;
            public override bool CanWrite => false;
            public override long Length => throw new NotSupportedException();
            public override long Position
            {
                get { throw new NotSupportedException(); }
                set { throw new NotSupportedException(); }
            }
            public override void Flush() { }
            public override long Seek(long o, SeekOrigin r) { throw new NotSupportedException(); }
            public override void SetLength(long v) { throw new NotSupportedException(); }
            public override void Write(byte[] b, int o, int n) { throw new NotSupportedException(); }
        }

        BufferedReader io;

        /// <summary>Null when logged in, else the reason it was refused.</summary>
        string Login(Stream s)
        {
            io = new BufferedReader(s);
            var first = pairing.SavedPassword == null;
            var password = pairing.SavedPassword;
            if (first)
            {
                var rnd = new byte[6];
                using (var r = RandomNumberGenerator.Create()) r.GetBytes(rnd);
                password = Convert.ToBase64String(rnd);
            }
            var reply = Request(io, "Authenticate", new[]
            {
                pairing.Generation,
                Wire.AuthHex(first ? pairing.QrPassword : ReconnectMarker),
                Wire.AuthHex(password)
            });
            var d = Parse(reply.Detail);
            object reason = null;
            d?.TryGetValue("AuthErrorReason", out reason);
            // success is read from AuthErrorReason, not from the frame type
            if (Refusals.Contains(reason as string)) return (string)reason;
            if (d == null && reply.Type == Wire.Error) return "Error";
            if (!running) return "Closed";
            if (first)
            {
                pairing.SavedPassword = password;
                Paired?.Invoke(pairing);
            }
            return null;
        }

        Dictionary<string, object> Parse(string s)
        {
            try { return json.Deserialize<Dictionary<string, object>>(s); } catch { return null; }
        }

        void Session(Stream s)
        {
            CspColor? last = null;
            var canSet = true;
            var refused = false; // the colour wanted, the last time it was sent
            long nextBeat = 0, nextPoll = 0, changedAt = 0;
            while (running)
            {
                // setters are refused mid-stroke and under dialogs: hold the latest colour until Clip Studio is free
                var c = canSet ? Volatile.Read(ref wantColor) : null;
                if (c != null)
                {
                    var taken = SendColor(c).Type == Wire.Ok;
                    // forgotten only now, unless a newer one has come: a stroke just begun or a lost connection must not
                    // swallow the last colour of a drag
                    refused = !taken;
                    if (taken) Interlocked.CompareExchange(ref wantColor, null, c);
                    else
                    {
                        canSet = false;
                        nextPoll = Now + IdlePollMs;
                    }
                }
                if (wantAlt != altIsDown) Alt(wantAlt);
                var now = Now;
                if (now >= nextBeat) { Request(io, "TellHeartbeat", null); nextBeat = now + 1000; }
                if (now >= nextPoll)
                {
                    var read = ReadColor();
                    if (read != null)
                    {
                        var st = read.Value;
                        canSet = st.CanSet;
                        // the panel would take the old colour for Clip Studio's choice while the new one still waits here
                        st.CanSet &= !refused;
                        if (!st.Equals(last)) { last = st; changedAt = now; Color?.Invoke(st); }
                    }
                    nextPoll = now + (now - changedAt < BurstMs ? FastPollMs : IdlePollMs);
                }
                if ((Volatile.Read(ref wantColor) == null || !canSet) && wantAlt == altIsDown)
                    wake.WaitOne((int)Math.Max(1, Math.Min(nextBeat, nextPoll) - Now));
            }
            if (altIsDown) Alt(false);
        }

        void Alt(bool down)
        {
            Request(io, "DoModeChange", new Dictionary<string, object>
            {
                { "FlagShift", false },
                { "FlagControl", false },
                { "FlagAlt", true },
                { "ProxyKeyboardEventKind", down ? "KeyDown" : "KeyUp" }
            });
            altIsDown = down;
        }

        Wire.Frame SendColor(int[] c) => Request(io, "SetCurrentColor", new Dictionary<string, object>
        {
            { "IsColorTransparent", false },
            { "RGBColorR", c[0] },
            { "RGBColorG", c[1] },
            { "RGBColorB", c[2] }
        });

        CspColor? ReadColor()
        {
            var a = Request(io, "SyncSubViewUIState", null);
            var b = Request(io, "SyncColorCircleUIState", null);
            var s = a.Type == Wire.Ok ? Parse(a.Detail) : null;
            var c = b.Type == Wire.Ok ? Parse(b.Detail) : null;
            if (s == null || c == null) return null;
            double Num(Dictionary<string, object> d, string k) =>
                d.TryGetValue(k, out var v) && v != null ? Convert.ToDouble(v) : 0;
            bool Flag(Dictionary<string, object> d, string k, bool or) => d.TryGetValue(k, out var v) && v is bool f ? f : or;
            int Rgb(string k) => (int)Math.Round(Num(s, k) / 0x01010101);
            double Unit(string k) => Num(c, k) / 0xFFFFFFFFL;
            var hsv = c.TryGetValue("ColorSelectionModel", out var model) && (model as string) == "HSV";
            var sub = hsv ? Hsv(Unit("HSVColorSubH") * 360, Unit("HSVColorSubS"), Unit("HSVColorSubV"))
                          : Hls(Unit("HLSColorSubH") * 360, Unit("HLSColorSubL"), Unit("HLSColorSubS"));
            return new CspColor
            {
                R = Rgb("CurrentColorRed"),
                G = Rgb("CurrentColorGreen"),
                B = Rgb("CurrentColorBlue"),
                Index = (int)Num(c, "CurrentColorIndex"),
                SubR = sub[0],
                SubG = sub[1],
                SubB = sub[2],
                Transparent = Flag(s, "IsCurrentColorTransparent", false) || Flag(c, "IsCurrentColorTransparent", false),
                CanSet = Flag(s, "CanExecuteSetterCommand", true) && Flag(c, "CanExecuteSetterCommand", true),
            };
        }

        internal static int[] Hls(double h, double l, double s)
        {
            var a = s * Math.Min(l, 1 - l);
            int F(double n)
            {
                var k = (n + h / 30) % 12;
                return (int)Math.Round(255 * (l - a * Math.Max(-1, Math.Min(Math.Min(k - 3, 9 - k), 1))));
            }
            return new[] { F(0), F(8), F(4) };
        }

        internal static int[] Hsv(double h, double s, double v)
        {
            int F(double n)
            {
                var k = (n + h / 60) % 6;
                return (int)Math.Round(255 * (v - v * s * Math.Max(0, Math.Min(Math.Min(k, 4 - k), 1))));
            }
            return new[] { F(5), F(3), F(1) };
        }
    }
}

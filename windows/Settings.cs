using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace OkPicker
{
    /// <summary>What the window remembers, in %LOCALAPPDATA%\OK Picker. The panel keeps its own choices in its WebView.</summary>
    sealed class Settings
    {
        public static readonly string Folder = Environment.GetEnvironmentVariable("OKPICKER_DATA")
            ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "OK Picker");
        static readonly string FilePath = Path.Combine(Folder, "settings.json");
        const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run", RunName = "OK Picker";

        // floating place and size, in screen pixels at the scale Dpi
        public int X = int.MinValue, Y, W = 260, H = 640;
        public int CompactW = 220;
        public int Dpi = 96;
        public bool Compact, Hidden;
        // docked: on which of Clip Studio's palettes, measured from its window's left (or right) and top
        public bool Docked, DockRight;
        public int DockX, DockY, DockId;
        // pairing: the password is encrypted for this Windows account
        public int Port;
        public string Generation, Password;

        public static Settings Load()
        {
            try { return new JavaScriptSerializer().Deserialize<Settings>(File.ReadAllText(FilePath)) ?? new Settings(); }
            catch { return new Settings(); }
        }

        static Task writing = Task.CompletedTask;

        /// <summary>
        /// Written in the background, one after the other: a virus scanner can hold the file for half a second, and the
        /// panel would stand still for as long.
        /// </summary>
        public void Save()
        {
            var text = new JavaScriptSerializer().Serialize(this);
            writing = writing.ContinueWith(_ => Write(text), TaskScheduler.Default);
        }

        static void Write(string text)
        {
            try
            {
                Directory.CreateDirectory(Folder);
                // written beside the old one and then put in its place: ended halfway, the program still has the old one
                var written = FilePath + ".new";
                File.WriteAllText(written, text);
                if (File.Exists(FilePath)) File.Replace(written, FilePath, null);
                else File.Move(written, FilePath);
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException) { }
        }

        /// <summary>Waits until everything is on the disk: before the program ends.</summary>
        public static void Finish() => writing.Wait(5000);

        public Pairing SavedPairing()
        {
            if (string.IsNullOrEmpty(Password)) return null;
            try
            {
                return new Pairing
                {
                    Port = Port,
                    Generation = Generation,
                    SavedPassword = Encoding.UTF8.GetString(ProtectedData.Unprotect(Convert.FromBase64String(Password), null, DataProtectionScope.CurrentUser))
                };
            }
            catch { return null; }
        }

        public void SavePairing(Pairing p)
        {
            Port = p == null ? 0 : p.Port;
            Generation = p?.Generation;
            Password = p == null
                ? null
                : Convert.ToBase64String(ProtectedData.Protect(Encoding.UTF8.GetBytes(p.SavedPassword), null, DataProtectionScope.CurrentUser));
            Save();
        }

        /// <summary>Waits in the background from the Windows sign-in on, so the picker opens together with Clip Studio.</summary>
        public static bool OpenWithClipStudio
        {
            get { using (var k = Registry.CurrentUser.OpenSubKey(RunKey)) return k?.GetValue(RunName) != null; }
            set
            {
                using (var k = Registry.CurrentUser.CreateSubKey(RunKey))
                    if (value) k.SetValue(RunName, "\"" + System.Windows.Forms.Application.ExecutablePath + "\" --background");
                    else k.DeleteValue(RunName, false);
            }
        }
    }
}

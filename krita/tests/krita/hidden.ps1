param(
    [Parameter(Mandatory = $true)][string]$CmdFile,   # a .cmd file to run in the sandbox
    [int]$TimeoutSec = 240,
    [string]$DesktopName = "okh_private"
)
# Runs a .cmd in a sandbox that cannot reach what you are using (run.ps1 calls this; it is not meant to be run alone):
#   - a PRIVATE desktop of the current window station (windows there are invisible, take no focus, get no input)
#   - a Job Object whose UI limits the OS enforces: no clipboard read, no clipboard write, no USER handles of
#     processes outside the job (so no touching your windows), no logoff/shutdown, no display-setting or
#     system-parameter changes, private global atoms, no desktop switching
#   - kill-on-close, so everything it started dies with the job
# On timeout the whole job (only processes this script started) is terminated.
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class Hd {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct STARTUPINFO {
        public int cb; public string lpReserved; public string lpDesktop; public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2; public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }
    [StructLayout(LayoutKind.Sequential)]
    public struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
    [DllImport("user32", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr CreateDesktopW(string name, IntPtr dev, IntPtr devmode, int flags, uint access, IntPtr sa);
    [DllImport("user32", SetLastError = true)] public static extern bool CloseDesktop(IntPtr h);
    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool CreateProcessW(string app, string cmd, IntPtr pa, IntPtr ta, bool inherit, uint flags,
        IntPtr env, string cwd, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)] public static extern IntPtr CreateJobObjectW(IntPtr attrs, string name);
    [DllImport("kernel32", SetLastError = true)] public static extern bool SetInformationJobObject(IntPtr job, int infoClass, IntPtr info, int len);
    [DllImport("kernel32", SetLastError = true)] public static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32", SetLastError = true)] public static extern bool TerminateJobObject(IntPtr job, uint code);
    [DllImport("kernel32")] public static extern uint ResumeThread(IntPtr thread);
    [DllImport("kernel32")] public static extern uint WaitForSingleObject(IntPtr h, uint ms);
    [DllImport("kernel32")] public static extern bool GetExitCodeProcess(IntPtr h, out uint code);
    [DllImport("kernel32")] public static extern bool CloseHandle(IntPtr h);
}
"@
function Fail($msg) { Write-Output $msg; exit 4 }

# Job: kill-on-close + UI restrictions
$job = [Hd]::CreateJobObjectW([IntPtr]::Zero, [NullString]::Value)
if ($job -eq [IntPtr]::Zero) { Fail "CreateJobObject failed: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())" }
$ext = [Runtime.InteropServices.Marshal]::AllocHGlobal(144)
for ($i = 0; $i -lt 144; $i++) { [Runtime.InteropServices.Marshal]::WriteByte($ext, $i, 0) }
[Runtime.InteropServices.Marshal]::WriteInt32($ext, 16, 0x2000)          # LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
if (-not [Hd]::SetInformationJobObject($job, 9, $ext, 144)) { Fail "SetInformationJobObject(limits) failed: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())" }
$ui = [Runtime.InteropServices.Marshal]::AllocHGlobal(4)
# UI limits: HANDLES 0x1 | READCLIPBOARD 0x2 | WRITECLIPBOARD 0x4 | SYSTEMPARAMETERS 0x8 | DISPLAYSETTINGS 0x10 | GLOBALATOMS 0x20 | DESKTOP 0x40 | EXITWINDOWS 0x80
$uiMask = 0xFF   # every restriction above, always
[Runtime.InteropServices.Marshal]::WriteInt32($ui, 0, $uiMask)
if (-not [Hd]::SetInformationJobObject($job, 4, $ui, 4)) { Fail "SetInformationJobObject(UI limits) failed: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())" }

# Private desktop
$desk = [Hd]::CreateDesktopW($DesktopName, [IntPtr]::Zero, [IntPtr]::Zero, 0, 0x10000000, [IntPtr]::Zero)
if ($desk -eq [IntPtr]::Zero) { Fail "CreateDesktop failed: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())" }

# Process: suspended, no console window, on the private desktop; into the job before it runs a single instruction
$nul = [NullString]::Value   # PowerShell turns a plain $null into "" for string parameters, which Win32 rejects
$si = New-Object Hd+STARTUPINFO
$si.cb = [Runtime.InteropServices.Marshal]::SizeOf($si)
$si.lpReserved = $nul
$si.lpTitle = $nul
$si.lpDesktop = "WinSta0\$DesktopName"
$pi = New-Object Hd+PROCESS_INFORMATION
$cmdline = "cmd.exe /c `"$CmdFile`""
$CREATE_SUSPENDED = 0x4; $CREATE_UNICODE_ENVIRONMENT = 0x400; $CREATE_NO_WINDOW = 0x08000000
$ok = [Hd]::CreateProcessW($nul, $cmdline, [IntPtr]::Zero, [IntPtr]::Zero, $false, ($CREATE_SUSPENDED -bor $CREATE_UNICODE_ENVIRONMENT -bor $CREATE_NO_WINDOW), [IntPtr]::Zero, $nul, [ref]$si, [ref]$pi)
if (-not $ok) { [void][Hd]::CloseDesktop($desk); Fail "CreateProcess failed: $([Runtime.InteropServices.Marshal]::GetLastWin32Error())" }
if (-not [Hd]::AssignProcessToJobObject($job, $pi.hProcess)) {
    $e = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
    [void][Hd]::TerminateJobObject($job, 9); & taskkill.exe /PID $pi.dwProcessId /F | Out-Null
    Fail "AssignProcessToJobObject failed ($e); the suspended process was killed, nothing ran"
}
[void][Hd]::ResumeThread($pi.hThread)
Write-Output "started pid $($pi.dwProcessId) on desktop WinSta0\$DesktopName in a job with UI limits 0x$($uiMask.ToString('X'))"
$wait = [Hd]::WaitForSingleObject($pi.hProcess, [uint32]($TimeoutSec * 1000))
if ($wait -eq 0x102) {
    Write-Output "TIMEOUT after $TimeoutSec s: terminating the job (only the processes this script started)"
    [void][Hd]::TerminateJobObject($job, 1)
    Start-Sleep -Seconds 2
} else {
    $code = 0
    [void][Hd]::GetExitCodeProcess($pi.hProcess, [ref]$code)
    Write-Output "exit code $code"
}
[void][Hd]::CloseHandle($pi.hProcess); [void][Hd]::CloseHandle($pi.hThread)
[void][Hd]::CloseHandle($job)       # kill-on-close: anything left dies here
[void][Hd]::CloseDesktop($desk)

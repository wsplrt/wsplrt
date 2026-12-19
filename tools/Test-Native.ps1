[CmdletBinding()]
param(
  [string]$NativeDll = (Join-Path (Join-Path $PSScriptRoot '..') 'dist\wotgp_x64.dll'),
  [uint32]$ExpectedAbi = 0
)

$ErrorActionPreference = 'Stop'
$nativePath = (Resolve-Path -LiteralPath $NativeDll).Path

# Load only into this standalone PowerShell process. No game process is opened,
# modified, or injected. The C# delegates mirror native/include/wotgp/c_api.h.
$typeName = 'WotgpNativeSmoke' + [Guid]::NewGuid().ToString('N')
$source = @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public static class WOTGP_TYPE_NAME
{
    [StructLayout(LayoutKind.Sequential)]
    public struct Config
    {
        public float left_deadzone;
        public float right_deadzone;
        public float trigger_deadzone;
        public float response_curve;
        public int invert_left_y;
        public int invert_right_y;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct RawState
    {
        public int connected;
        public uint packet_number;
        public uint buttons;
        public int left_x;
        public int left_y;
        public int right_x;
        public int right_y;
        public uint left_trigger;
        public uint right_trigger;
        public int controller_index;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct Frame
    {
        public int connected;
        public uint packet_number;
        public uint buttons;
        public uint pressed_buttons;
        public uint released_buttons;
        public float left_x;
        public float left_y;
        public float right_x;
        public float right_y;
        public float left_trigger;
        public float right_trigger;
    }

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate uint AbiVersion();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate IntPtr CreateProcessor(IntPtr config);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate void DestroyProcessor(IntPtr processor);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate void ResetProcessor(IntPtr processor);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate int SetConfig(IntPtr processor, ref Config config);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate int ProcessFrame(IntPtr processor, ref RawState raw, out Frame frame);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate int PollXInput(out RawState state);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate IntPtr LibraryName();
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    private delegate int ClientHasFocus();

    [DllImport("kernel32", EntryPoint = "LoadLibraryW", CharSet = CharSet.Unicode,
        ExactSpelling = true, SetLastError = true)]
    private static extern IntPtr LoadLibrary(string path);
    [DllImport("kernel32", EntryPoint = "GetProcAddress", CharSet = CharSet.Ansi,
        ExactSpelling = true, SetLastError = true)]
    private static extern IntPtr GetProcAddress(IntPtr module, string name);
    [DllImport("kernel32", EntryPoint = "FreeLibrary", ExactSpelling = true,
        SetLastError = true)]
    private static extern bool FreeLibrary(IntPtr module);

    private static void Check(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }

    private static IntPtr RequireExport(IntPtr module, string name)
    {
        IntPtr address = GetProcAddress(module, name);
        if (address == IntPtr.Zero)
            throw new InvalidOperationException("Missing DLL export: " + name);
        return address;
    }

    private static T Export<T>(IntPtr module, string name)
    {
        IntPtr address = RequireExport(module, name);
        return (T)(object)Marshal.GetDelegateForFunctionPointer(address, typeof(T));
    }

    public static string[] Run(string path, uint expectedAbi)
    {
        IntPtr module = LoadLibrary(path);
        if (module == IntPtr.Zero)
            throw new InvalidOperationException("LoadLibrary failed with Win32 error " + Marshal.GetLastWin32Error());

        IntPtr processor = IntPtr.Zero;
        DestroyProcessor destroy = null;
        try
        {
            string[] required = {
                "wotgp_abi_version", "wotgp_default_config",
                "wotgp_processor_create", "wotgp_processor_destroy",
                "wotgp_processor_reset", "wotgp_processor_set_config",
                "wotgp_processor_process", "wotgp_xinput_poll",
                "wotgp_xinput_library_name", "wotgp_client_has_focus"
            };
            foreach (string name in required) RequireExport(module, name);

            AbiVersion abiVersion = Export<AbiVersion>(module, "wotgp_abi_version");
            CreateProcessor create = Export<CreateProcessor>(module, "wotgp_processor_create");
            destroy = Export<DestroyProcessor>(module, "wotgp_processor_destroy");
            ResetProcessor reset = Export<ResetProcessor>(module, "wotgp_processor_reset");
            SetConfig setConfig = Export<SetConfig>(module, "wotgp_processor_set_config");
            ProcessFrame process = Export<ProcessFrame>(module, "wotgp_processor_process");
            PollXInput poll = Export<PollXInput>(module, "wotgp_xinput_poll");
            LibraryName libraryName = Export<LibraryName>(module, "wotgp_xinput_library_name");
            ClientHasFocus hasFocus = Export<ClientHasFocus>(module, "wotgp_client_has_focus");

            uint actualAbi = abiVersion();
            Check(actualAbi != 0, "DLL returned zero ABI version");
            Check(expectedAbi == 0 || actualAbi == expectedAbi,
                "ABI mismatch: DLL " + actualAbi + ", expected " + expectedAbi);
            Check(Marshal.SizeOf(typeof(Config)) == 24, "Config size is not 24");
            Check(Marshal.SizeOf(typeof(RawState)) == 40, "RawState size is not 40");
            Check(Marshal.SizeOf(typeof(Frame)) == 44, "Frame size is not 44");

            List<string> report = new List<string>();
            report.Add("PASS LoadLibrary and 10 C exports; ABI " + actualAbi +
                "; sizes Config=24 RawState=40 Frame=44");

            processor = create(IntPtr.Zero);
            Check(processor != IntPtr.Zero, "wotgp_processor_create returned NULL");
            Config config = new Config();
            config.left_deadzone = 0.18f;
            config.right_deadzone = 0.16f;
            config.trigger_deadzone = 0.04f;
            config.response_curve = 1.0f;
            config.invert_left_y = 0;
            config.invert_right_y = 0;
            Check(setConfig(processor, ref config) == 1, "wotgp_processor_set_config failed");

            const uint buttonA = 0x1000;
            RawState raw = new RawState();
            raw.connected = 1;
            raw.controller_index = 0;
            raw.packet_number = 1;
            raw.buttons = buttonA;
            raw.left_y = 32767;
            raw.right_x = -32768;
            raw.left_trigger = 255;
            raw.right_trigger = 255;
            Frame frame;
            Check(process(processor, ref raw, out frame) == 1, "process failed");
            Check(frame.connected == 1 && frame.pressed_buttons == buttonA,
                "initial button edge mismatch");
            Check(Math.Abs(frame.left_y - 1.0f) < 0.0001f &&
                Math.Abs(frame.right_x + 1.0f) < 0.0001f &&
                Math.Abs(frame.left_trigger - 1.0f) < 0.0001f &&
                Math.Abs(frame.right_trigger - 1.0f) < 0.0001f,
                "normalized axis/trigger mismatch");

            raw.packet_number = 2;
            raw.buttons = 0;
            raw.left_y = 0;
            raw.right_x = 0;
            raw.left_trigger = 0;
            raw.right_trigger = 0;
            Check(process(processor, ref raw, out frame) == 1, "second process failed");
            Check(frame.released_buttons == buttonA, "button release edge mismatch");

            raw.packet_number = 3;
            raw.buttons = buttonA;
            Check(process(processor, ref raw, out frame) == 1, "third process failed");
            Check(frame.pressed_buttons == buttonA, "second press edge mismatch");
            raw.connected = 0;
            raw.controller_index = -1;
            raw.buttons = 0;
            Check(process(processor, ref raw, out frame) == 1, "disconnect process failed");
            Check(frame.connected == 0 && frame.released_buttons == buttonA,
                "disconnect did not release buttons");
            reset(processor);
            report.Add("PASS Windows C++ normalization, press/release edges, disconnect and reset");

            IntPtr namePointer = libraryName();
            string xinputName = namePointer == IntPtr.Zero ? null : Marshal.PtrToStringAnsi(namePointer);
            Check(!String.IsNullOrEmpty(xinputName), "XInput library name is empty");
            RawState xinput;
            Check(poll(out xinput) == 1, "XInput runtime is unavailable: " + xinputName);
            report.Add("PASS read-only XInput poll via " + xinputName +
                "; connected=" + (xinput.connected != 0) +
                "; slot=" + xinput.controller_index);

            int focused = hasFocus();
            Check(focused == 0 || focused == 1, "focus query returned " + focused);
            report.Add("PASS read-only foreground-focus query; focused=" + (focused == 1) +
                " (standalone PowerShell result is informational)");
            return report.ToArray();
        }
        finally
        {
            if (processor != IntPtr.Zero && destroy != null) destroy(processor);
            FreeLibrary(module);
        }
    }
}
'@
$source = $source.Replace('WOTGP_TYPE_NAME', $typeName)
# Add-Type -PassThru enumerates every user-defined type, including nested
# structs and delegates. Select the top-level smoke class by its exact name;
# calling GetMethod on the returned array produces null-valued expressions.
$nativeTypes = @(Add-Type -TypeDefinition $source -Language CSharp -PassThru)
$nativeType = $nativeTypes |
  Where-Object { $_.FullName -eq $typeName } |
  Select-Object -First 1
if ($null -eq $nativeType) {
  throw "Add-Type did not return the expected smoke type $typeName."
}
$flags = [System.Reflection.BindingFlags]::Public -bor [System.Reflection.BindingFlags]::Static
$run = $nativeType.GetMethod('Run', $flags, $null,
  [Type[]] @([string], [uint32]), $null)
if ($null -eq $run) {
  throw "Expected public static Run(string, uint32) was not found on $typeName."
}
$arguments = [object[]] @($nativePath, [uint32]$ExpectedAbi)
try {
  $report = $run.Invoke($null, $arguments)
} catch {
  $exception = $_.Exception
  while ($exception.InnerException -ne $null) {
    $exception = $exception.InnerException
  }
  throw $exception
}
foreach ($line in $report) {
  Write-Host $line
}
Write-Host "Native DLL: $nativePath"
Write-Host "SHA-256: $((Get-FileHash -LiteralPath $nativePath -Algorithm SHA256).Hash)"
Write-Host 'Standalone preflight only: exact-client loading and dispatch still require the live test plan.'

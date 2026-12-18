[CmdletBinding()]
param(
  [ValidateRange(1, 300)]
  [int]$Seconds = 30
)

$ErrorActionPreference = "Stop"

if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
  throw "This diagnostic requires Windows."
}

# Read-only XInput diagnostic. It loads only the system XInput library, reads
# controller state, and writes to the console. It does not access the game,
# inject code, emulate input, use the network, or write a report file.
# Add-Type compiles the small P/Invoke helper in the temporary directory.
$source = @'
using System;
using System.IO;
using System.Runtime.InteropServices;

namespace Wotgp
{
    [StructLayout(LayoutKind.Sequential)]
    public struct XInputGamepad
    {
        public ushort wButtons;
        public byte bLeftTrigger;
        public byte bRightTrigger;
        public short sThumbLX;
        public short sThumbLY;
        public short sThumbRX;
        public short sThumbRY;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct XInputState
    {
        public uint dwPacketNumber;
        public XInputGamepad Gamepad;
    }

    public static class XInputReader
    {
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate uint GetStateDelegate(uint userIndex, out XInputState state);

        private static IntPtr library = IntPtr.Zero;
        private static GetStateDelegate getState = null;

        public static string LibraryName { get; private set; }

        [DllImport("kernel32.dll", EntryPoint = "LoadLibraryW",
            CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
        private static extern IntPtr LoadLibrary(string fileName);

        [DllImport("kernel32.dll", EntryPoint = "GetProcAddress",
            CharSet = CharSet.Ansi, ExactSpelling = true, SetLastError = true)]
        private static extern IntPtr GetProcAddress(IntPtr module, string procName);

        [DllImport("kernel32.dll", EntryPoint = "FreeLibrary",
            ExactSpelling = true, SetLastError = true)]
        private static extern bool FreeLibrary(IntPtr module);

        public static bool Initialize()
        {
            if (getState != null)
            {
                return true;
            }

            string systemDirectory = Environment.GetFolderPath(
                Environment.SpecialFolder.System);
            if (String.IsNullOrEmpty(systemDirectory))
            {
                return false;
            }

            string[] candidates = { "xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll" };
            foreach (string name in candidates)
            {
                // An absolute system path avoids loading a lookalike DLL from
                // the current directory or from the game directory.
                IntPtr candidate = LoadLibrary(Path.Combine(systemDirectory, name));
                if (candidate == IntPtr.Zero)
                {
                    continue;
                }

                IntPtr procedure = GetProcAddress(candidate, "XInputGetState");
                if (procedure == IntPtr.Zero)
                {
                    FreeLibrary(candidate);
                    continue;
                }

                library = candidate;
                getState = (GetStateDelegate)Marshal.GetDelegateForFunctionPointer(
                    procedure, typeof(GetStateDelegate));
                LibraryName = name;
                return true;
            }

            return false;
        }

        public static uint GetState(uint userIndex, out XInputState state)
        {
            if (getState == null)
            {
                state = new XInputState();
                return 1167; // ERROR_DEVICE_NOT_CONNECTED
            }

            return getState(userIndex, out state);
        }

        public static void Shutdown()
        {
            getState = null;
            if (library != IntPtr.Zero)
            {
                FreeLibrary(library);
                library = IntPtr.Zero;
            }
            LibraryName = String.Empty;
        }
    }
}
'@

if (-not ("Wotgp.XInputReader" -as [type])) {
  Add-Type -TypeDefinition $source -Language CSharp
}

if (-not [Wotgp.XInputReader]::Initialize()) {
  throw "XInput was not found. Install the Xbox controller driver and reconnect the controller."
}

$buttonMap = @(
  @{ Mask = 0x0001; Name = "DPAD_UP" },
  @{ Mask = 0x0002; Name = "DPAD_DOWN" },
  @{ Mask = 0x0004; Name = "DPAD_LEFT" },
  @{ Mask = 0x0008; Name = "DPAD_RIGHT" },
  @{ Mask = 0x0010; Name = "START" },
  @{ Mask = 0x0020; Name = "BACK" },
  @{ Mask = 0x0040; Name = "LEFT_THUMB" },
  @{ Mask = 0x0080; Name = "RIGHT_THUMB" },
  @{ Mask = 0x0100; Name = "LEFT_SHOULDER" },
  @{ Mask = 0x0200; Name = "RIGHT_SHOULDER" },
  @{ Mask = 0x1000; Name = "A" },
  @{ Mask = 0x2000; Name = "B" },
  @{ Mask = 0x4000; Name = "X" },
  @{ Mask = 0x8000; Name = "Y" }
)

$libraryName = [Wotgp.XInputReader]::LibraryName
Write-Host "Read-only XInput diagnostic using $libraryName."
Write-Host "No input is sent to any game. Press Ctrl+C to stop early."
Write-Host "Raw ranges: sticks -32768..32767; triggers 0..255. Sampling every 250 ms."

$wasConnected = @($false, $false, $false, $false)
$waitingMessageShown = $false
$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

try {
  while ($stopwatch.Elapsed.TotalSeconds -lt $Seconds) {
    $anyConnected = $false

    for ($index = 0; $index -lt 4; $index++) {
      $state = New-Object -TypeName Wotgp.XInputState
      $result = [Wotgp.XInputReader]::GetState([uint32]$index, [ref]$state)

      if ($result -eq 0) {
        $anyConnected = $true
        if (-not $wasConnected[$index]) {
          Write-Host "Controller $index connected."
          $wasConnected[$index] = $true
        }

        $names = @()
        foreach ($button in $buttonMap) {
          if (($state.Gamepad.wButtons -band $button.Mask) -ne 0) {
            $names += $button.Name
          }
        }

        $buttonText = $names -join ","
        $buttonHex = $state.Gamepad.wButtons.ToString("X4")
        $packet = $state.dwPacketNumber
        $lx = $state.Gamepad.sThumbLX
        $ly = $state.Gamepad.sThumbLY
        $rx = $state.Gamepad.sThumbRX
        $ry = $state.Gamepad.sThumbRY
        $lt = $state.Gamepad.bLeftTrigger
        $rt = $state.Gamepad.bRightTrigger
        Write-Host "controller=$index packet=$packet buttons=0x$buttonHex [$buttonText] LX=$lx LY=$ly RX=$rx RY=$ry LT=$lt RT=$rt"
      } elseif ($wasConnected[$index]) {
        Write-Host "Controller $index disconnected."
        $wasConnected[$index] = $false
      }
    }

    if (-not $anyConnected -and -not $waitingMessageShown) {
      Write-Host "No XInput controller detected. Connect an Xbox controller and press any button."
      $waitingMessageShown = $true
    } elseif ($anyConnected) {
      $waitingMessageShown = $false
    }

    Start-Sleep -Milliseconds 250
  }

  Write-Host "Diagnostic finished. It only read XInput state; no input was sent to a game."
} finally {
  [Wotgp.XInputReader]::Shutdown()
}

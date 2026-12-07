# Crea l'accés directe «Wallpaper Studio» al menú Inici, amb la icona del projecte (icona.ico, si hi és)
# i el mateix AppUserModelID que fa servir l'app, perquè Windows hi agrupi la finestra i hi mostri la icona.
# Ús:  powershell -ExecutionPolicy Bypass -File tools\crea_acces_directe.ps1
$ErrorActionPreference = 'Stop'
$arrel = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $arrel '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "No s'ha trobat $pythonw. Segueix les instruccions del README.md." }
$icona = Join-Path $arrel 'icona.ico'
$desti = Join-Path ([Environment]::GetFolderPath('Programs')) 'Wallpaper Studio.lnk'

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Text;

public static class AccesDirecte {
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")] class CShellLink {}

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int n, IntPtr fd, uint fl);
        void GetIDList(out IntPtr p); void SetIDList(IntPtr p);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetHotkey(out short h); void SetHotkey(short h);
        void GetShowCmd(out int c); void SetShowCmd(int c);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n, out int i);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r);
        void Resolve(IntPtr hwnd, uint fl);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PROPERTYKEY { public Guid fmtid; public uint pid; }

    [StructLayout(LayoutKind.Explicit, Size = 24)]
    struct PROPVARIANT { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
    interface IPropertyStore {
        void GetCount(out uint c); void GetAt(uint i, out PROPERTYKEY k);
        void GetValue(ref PROPERTYKEY k, out PROPVARIANT v);
        void SetValue(ref PROPERTYKEY k, ref PROPVARIANT v);
        void Commit();
    }

    public static void Crea(string desti, string exe, string args, string dir, string icona, string aumid, string desc) {
        var l = (IShellLinkW)new CShellLink();
        l.SetPath(exe); l.SetArguments(args); l.SetWorkingDirectory(dir); l.SetDescription(desc);
        if (!string.IsNullOrEmpty(icona)) l.SetIconLocation(icona, 0);
        var ps = (IPropertyStore)l;
        var k = new PROPERTYKEY { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        var v = new PROPVARIANT { vt = 31, p = Marshal.StringToCoTaskMemUni(aumid) };  // VT_LPWSTR
        try { ps.SetValue(ref k, ref v); ps.Commit(); } finally { Marshal.FreeCoTaskMem(v.p); }
        ((IPersistFile)l).Save(desti, true);
    }
}
'@

$ico = if (Test-Path $icona) { $icona } else { '' }
[AccesDirecte]::Crea($desti, $pythonw, '-m wallpaper_studio', $arrel, $ico, 'WallpaperStudio.App', 'Wallpaper Studio')
Write-Output "Creat: $desti"

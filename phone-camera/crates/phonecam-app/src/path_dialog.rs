use std::ffi::OsString;
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::path::{Path, PathBuf};
use windows::core::{PCWSTR, PWSTR};
use windows::Win32::Foundation::HWND;
use windows::Win32::UI::Controls::Dialogs::{
    GetOpenFileNameW, OPENFILENAMEW, OFN_FILEMUSTEXIST, OFN_NOCHANGEDIR, OFN_PATHMUSTEXIST,
};

pub fn choose_executable(owner: HWND, current: &str, title: &str) -> Option<PathBuf> {
    let mut file = vec![0u16; 32_768];
    let current_path = Path::new(current);
    if current_path.is_file() {
        let encoded: Vec<u16> = current_path.as_os_str().encode_wide().collect();
        let n = encoded.len().min(file.len() - 1);
        file[..n].copy_from_slice(&encoded[..n]);
    }
    let filter: Vec<u16> = "Windows executable (*.exe)\0*.exe\0All files (*.*)\0*.*\0\0"
        .encode_utf16()
        .collect();
    let title: Vec<u16> = title.encode_utf16().chain(std::iter::once(0)).collect();
    let initial = current_path
        .parent()
        .filter(|p| p.exists())
        .map(|p| p.as_os_str().encode_wide().chain(std::iter::once(0)).collect::<Vec<_>>());
    let mut dialog = OPENFILENAMEW::default();
    dialog.lStructSize = std::mem::size_of::<OPENFILENAMEW>() as u32;
    dialog.hwndOwner = owner;
    dialog.lpstrFilter = PCWSTR(filter.as_ptr());
    dialog.lpstrFile = PWSTR(file.as_mut_ptr());
    dialog.nMaxFile = file.len() as u32;
    dialog.lpstrTitle = PCWSTR(title.as_ptr());
    dialog.lpstrInitialDir = initial.as_ref().map_or(PCWSTR::null(), |p| PCWSTR(p.as_ptr()));
    dialog.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
    if !unsafe { GetOpenFileNameW(&mut dialog) }.as_bool() {
        return None;
    }
    let len = file.iter().position(|&c| c == 0)?;
    Some(PathBuf::from(OsString::from_wide(&file[..len])))
}

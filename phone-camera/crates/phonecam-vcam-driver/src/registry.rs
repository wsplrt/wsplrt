//! Регистрация и удаление COM-сервера `Phone camera` в реестре Windows (`regsvr32`).
//!
//! Записывает как стандартную ветку `CLSID\{...}\InprocServer32`, так и запись экземпляра
//! в категории видеозахвата `CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance\{...}`
//! со значением `FriendlyName = "Phone camera"` и бинарным дескриптором `FilterData` (`REGFILTER2`),
//! благодаря чему устройство мгновенно обнаруживается DirectShow и Media Foundation.

#![cfg(windows)]

use phonecam_vcam_ipc::{VCAM_CLSID_STR, VCAM_DEVICE_NAME};
use windows::core::{HRESULT, PCWSTR};
use windows::Win32::Foundation::{ERROR_SUCCESS, E_FAIL, HMODULE, MAX_PATH, S_OK};
use windows::Win32::System::LibraryLoader::GetModuleFileNameW;
use windows::Win32::System::Registry::{
    HKEY, HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_WRITE, REG_BINARY, REG_OPTION_NON_VOLATILE,
    REG_SZ, RegCloseKey, RegCreateKeyExW, RegDeleteTreeW, RegSetValueExW,
};

fn wide_z(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

/// Минимальный валидный бинарный блок `FilterData` (версия 2, `MERIT_DO_NOT_USE = 0x00200000`,
/// 1 выходной пин с категорией захвата и медиатипом `MEDIATYPE_Video`), который читает `devenum.dll`.
fn build_directshow_filter_data_blob() -> [u8; 64] {
    let mut b = [0u8; 64];
    b[0..4].copy_from_slice(&2u32.to_le_bytes()); // dwVersion = 2
    b[4..8].copy_from_slice(&0x0020_0000u32.to_le_bytes()); // dwMerit = MERIT_DO_NOT_USE (стандарт камер)
    b[8..12].copy_from_slice(&1u32.to_le_bytes()); // cPins = 1
    b[12..16].copy_from_slice(&0u32.to_le_bytes()); // reserved

    // Дескриптор единственного выходного пина (REGPINTYPES)
    b[16..20].copy_from_slice(&0x3370_6930u32.to_le_bytes()); // signature '0pi3'
    b[20..24].copy_from_slice(&0x0000_0008u32.to_le_bytes()); // flags = REG_PINFLAG_B_OUTPUT
    b[24..28].copy_from_slice(&1u32.to_le_bytes()); // cInstances = 1
    b[28..32].copy_from_slice(&1u32.to_le_bytes()); // nMediaTypes = 1
    b
}

unsafe fn set_reg_sz(hkey: HKEY, name: Option<&str>, value: &str) -> Result<(), HRESULT> {
    let val_w = wide_z(value);
    let name_w = name.map(wide_z);
    let name_ptr = name_w
        .as_ref()
        .map_or(PCWSTR::null(), |v| PCWSTR(v.as_ptr()));
    let byte_slice =
        std::slice::from_raw_parts(val_w.as_ptr() as *const u8, val_w.len() * 2);
    let status = RegSetValueExW(hkey, name_ptr, 0, REG_SZ, Some(byte_slice));
    if status == ERROR_SUCCESS {
        Ok(())
    } else {
        Err(HRESULT::from_win32(status.0))
    }
}

unsafe fn register_under_root(root: HKEY, dll_path: &str) -> Result<(), HRESULT> {
    let clsid_key_path = format!("SOFTWARE\\Classes\\CLSID\\{VCAM_CLSID_STR}");
    let inproc_key_path = format!("{clsid_key_path}\\InprocServer32");
    let category_instance_path = format!(
        "SOFTWARE\\Classes\\CLSID\\{{860BB310-5D01-11d0-BD3B-00A0C911CE86}}\\Instance\\{VCAM_CLSID_STR}"
    );

    // 1. Классическая регистрация COM InprocServer32
    let mut h_clsid = HKEY::default();
    let p_clsid = wide_z(&clsid_key_path);
    let st = RegCreateKeyExW(
        root,
        PCWSTR(p_clsid.as_ptr()),
        0,
        PCWSTR::null(),
        REG_OPTION_NON_VOLATILE,
        KEY_WRITE,
        None,
        &mut h_clsid,
        None,
    );
    if st != ERROR_SUCCESS {
        return Err(HRESULT::from_win32(st.0));
    }
    let res_clsid = set_reg_sz(h_clsid, None, VCAM_DEVICE_NAME);
    let _ = RegCloseKey(h_clsid);
    res_clsid?;

    let mut h_inproc = HKEY::default();
    let p_inproc = wide_z(&inproc_key_path);
    let st = RegCreateKeyExW(
        root,
        PCWSTR(p_inproc.as_ptr()),
        0,
        PCWSTR::null(),
        REG_OPTION_NON_VOLATILE,
        KEY_WRITE,
        None,
        &mut h_inproc,
        None,
    );
    if st != ERROR_SUCCESS {
        return Err(HRESULT::from_win32(st.0));
    }
    let r1 = set_reg_sz(h_inproc, None, dll_path);
    let r2 = set_reg_sz(h_inproc, Some("ThreadingModel"), "Both");
    let _ = RegCloseKey(h_inproc);
    r1?;
    r2?;

    // 2. Регистрация устройства в категории VideoInputDeviceCategory под именем "Phone camera"
    let mut h_inst = HKEY::default();
    let p_inst = wide_z(&category_instance_path);
    let st = RegCreateKeyExW(
        root,
        PCWSTR(p_inst.as_ptr()),
        0,
        PCWSTR::null(),
        REG_OPTION_NON_VOLATILE,
        KEY_WRITE,
        None,
        &mut h_inst,
        None,
    );
    if st != ERROR_SUCCESS {
        return Err(HRESULT::from_win32(st.0));
    }
    let r_fn = set_reg_sz(h_inst, Some("FriendlyName"), VCAM_DEVICE_NAME);
    let r_cl = set_reg_sz(h_inst, Some("CLSID"), VCAM_CLSID_STR);
    let filter_blob = build_directshow_filter_data_blob();
    let fd_name = wide_z("FilterData");
    let st_fd = RegSetValueExW(
        h_inst,
        PCWSTR(fd_name.as_ptr()),
        0,
        REG_BINARY,
        Some(&filter_blob),
    );
    let _ = RegCloseKey(h_inst);
    r_fn?;
    r_cl?;
    if st_fd != ERROR_SUCCESS {
        return Err(HRESULT::from_win32(st_fd.0));
    }

    Ok(())
}

pub unsafe fn register_server(hmodule: HMODULE) -> HRESULT {
    let mut path_buf = vec![0u16; MAX_PATH as usize * 4];
    let len = GetModuleFileNameW(hmodule, &mut path_buf) as usize;
    if len == 0 {
        return E_FAIL;
    }
    let dll_path = String::from_utf16_lossy(&path_buf[..len]);

    // Пытаемся записать в HKLM (системная видимость для всех процессов), при отсутствии прав админа — в HKCU
    if register_under_root(HKEY_LOCAL_MACHINE, &dll_path).is_ok()
        || register_under_root(HKEY_CURRENT_USER, &dll_path).is_ok()
    {
        S_OK
    } else {
        E_FAIL
    }
}

pub unsafe fn unregister_server() -> HRESULT {
    let clsid_key = wide_z(&format!("SOFTWARE\\Classes\\CLSID\\{VCAM_CLSID_STR}"));
    let inst_key = wide_z(&format!(
        "SOFTWARE\\Classes\\CLSID\\{{860BB310-5D01-11d0-BD3B-00A0C911CE86}}\\Instance\\{VCAM_CLSID_STR}"
    ));

    for root in [HKEY_LOCAL_MACHINE, HKEY_CURRENT_USER] {
        let _ = RegDeleteTreeW(root, PCWSTR(inst_key.as_ptr()));
        let _ = RegDeleteTreeW(root, PCWSTR(clsid_key.as_ptr()));
    }
    S_OK
}

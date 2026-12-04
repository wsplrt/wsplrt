//! Точки входа COM In-Proc DLL (`phone_camera_vcam.dll`) для виртуальной камеры `Phone camera`.
//!
//! Экспортирует стандартные функции COM-сервера:
//! - `DllMain`
//! - `DllGetClassObject`
//! - `DllCanUnloadNow`
//! - `DllRegisterServer` (`regsvr32 phone_camera_vcam.dll`)
//! - `DllUnregisterServer` (`regsvr32 /u phone_camera_vcam.dll`)

pub mod guids;

#[cfg(windows)]
pub mod dshow_filter;
#[cfg(windows)]
pub mod registry;

#[cfg(windows)]
mod com_exports {
    use crate::dshow_filter::{DLL_SERVER_LOCKS, PhoneCameraClassFactory};
    use crate::guids::CLSID_PHONE_CAMERA_VCAM;
    use crate::registry::{register_server, unregister_server};
    use std::ffi::c_void;
    use std::sync::atomic::{AtomicIsize, Ordering};
    use windows::core::{GUID, HRESULT, Interface};
    use windows::Win32::Foundation::{
        BOOL, CLASS_E_CLASSNOTAVAILABLE, E_POINTER, HMODULE, S_FALSE, S_OK,
    };
    use windows::Win32::System::Com::IClassFactory;

    static DLL_INSTANCE: AtomicIsize = AtomicIsize::new(0);

    #[no_mangle]
    pub unsafe extern "system" fn DllMain(
        hinst_dll: HMODULE,
        fdw_reason: u32,
        _lpv_reserved: *const c_void,
    ) -> BOOL {
        const DLL_PROCESS_ATTACH: u32 = 1;
        if fdw_reason == DLL_PROCESS_ATTACH {
            DLL_INSTANCE.store(hinst_dll.0 as isize, Ordering::Release);
        }
        BOOL(1)
    }

    #[no_mangle]
    pub unsafe extern "system" fn DllGetClassObject(
        rclsid: *const GUID,
        riid: *const GUID,
        ppv: *mut *mut c_void,
    ) -> HRESULT {
        if rclsid.is_null() || riid.is_null() || ppv.is_null() {
            return E_POINTER;
        }
        *ppv = std::ptr::null_mut();
        if *rclsid != CLSID_PHONE_CAMERA_VCAM {
            return CLASS_E_CLASSNOTAVAILABLE;
        }

        let factory: IClassFactory = PhoneCameraClassFactory.into();
        factory.query(riid, ppv)
    }

    #[no_mangle]
    pub unsafe extern "system" fn DllCanUnloadNow() -> HRESULT {
        if DLL_SERVER_LOCKS.load(Ordering::Acquire) == 0 {
            S_OK
        } else {
            S_FALSE
        }
    }

    #[no_mangle]
    pub unsafe extern "system" fn DllRegisterServer() -> HRESULT {
        let hmod = HMODULE(DLL_INSTANCE.load(Ordering::Acquire) as *mut c_void);
        register_server(hmod)
    }

    #[no_mangle]
    pub unsafe extern "system" fn DllUnregisterServer() -> HRESULT {
        unregister_server()
    }
}

fn main() {
    println!("cargo:rerun-if-changed=../../assets/icons/phone-camera.ico");

    #[cfg(target_os = "windows")]
    {
        let icon = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../assets/icons/phone-camera.ico");
        winres::WindowsResource::new()
            .set_icon(icon.to_str().expect("icon path is not valid UTF-8"))
            .compile()
            .expect("failed to embed the Phone camera application icon");
    }
}

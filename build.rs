fn main() {
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() == Ok("windows") {
        let mut res = winres::WindowsResource::new();
        res.set_icon("assets/icon.ico");
        res.set("ProductName", "YouTube Downloader");
        res.set("FileDescription", "YouTube Downloader");
        res.set("ProductVersion", "1.0.1");
        res.set("FileVersion", "1.0.1");
        res.set("CompanyName", "YouTube Downloader");
        res.set("LegalCopyright", "MIT License");
        res.compile().expect("failed to compile Windows resources");
    }
    println!("cargo:rerun-if-changed=assets/icon.ico");
    println!("cargo:rerun-if-changed=build.rs");
}

//! Print how n1 reads textures: format, size, sRGB, normal-map flag (CompressionSettings TC_Normalmap*) and the
//! UnpackMin/Max range (sample = tex * (max - min) + min). Run from `n1/`:
//!   cargo run --release -p n1ffi --example texinfo -- <CookedXenon dir> <cache dir> <texture path>...
use std::path::Path;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    if a.len() < 4 {
        eprintln!("usage: texinfo <CookedXenon dir> <cache dir> <texture path>...");
        std::process::exit(2);
    }
    let db = assetdb::AssetDb::open(Path::new(&a[1]), Path::new(&a[2])).expect("open assetdb");
    for p in &a[3..] {
        match db.texture(p) {
            Some(t) => println!(
                "{p}: {}x{} {:?} srgb {} normal {} unpack {:?} mips {}",
                t.width,
                t.height,
                t.fmt,
                t.srgb,
                t.normal,
                t.unpack,
                t.mips.len()
            ),
            None => println!("{p}: not found"),
        }
    }
}

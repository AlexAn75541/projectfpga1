use std::collections::HashMap;
use std::path::Path;

fn main() {
    let material_path = Path::new("material-1.1.0/material.slint");
    let config = slint_build::CompilerConfiguration::new()
        .with_library_paths(HashMap::from([("material".to_string(), material_path.into())]));
    if let Err(err) = slint_build::compile_with_config("ui/main.slint", config) {
        eprintln!("Failed to compile Slint UI: {err}");
        std::process::exit(1);
    }
}

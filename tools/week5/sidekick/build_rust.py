"""Build an offline adapter to the pinned ygina/quack U32 implementation."""
import subprocess
from pathlib import Path

base = Path(__file__).resolve().parent
dest = base / "rust_build"
src = base / "vendor/src"
for file in src.rglob("*.rs"):
    text = file.read_text(encoding="utf8")
    text = text.replace("use serde::{Deserialize, Serialize};", "").replace(", Serialize, Deserialize", "")
    if file.name == "power_sum.rs":
        text = text.replace("use crate::precompute::INVERSE_TABLE_U32;", "")
        text = text.replace("INVERSE_TABLE_U32[i]", "ModularInteger::<u32>::new((i+1) as u32).inv()")
        text += (base / "bridge.rs").read_text(encoding="utf8")
    path = dest / file.relative_to(src)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(text, encoding="utf8")
(dest / "lib.rs").write_text("""
#[macro_use] mod macros;
pub mod arithmetic {
    mod evaluator;
    mod modint;
    pub use evaluator::*;
    pub use modint::{ModularArithmetic, ModularInteger};
}
pub mod power_sum;
""")
subprocess.run(["rustc","--edition=2021","--crate-type=cdylib","-O","lib.rs",
                "-o","libsk.so"], cwd=dest, check=True)

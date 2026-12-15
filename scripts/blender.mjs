// Runs a blender/*.py script with the Blender binary, from the project root.
// Resolution order for the binary: $BLENDER, /Applications/Blender.app (macOS default), then `blender` on PATH.
//
//   node scripts/blender.mjs <blender/script.py> [--blend <file.blend>] [-- args passed to the script]
//
// --blend opens that .blend (path relative to the project root) before running the script.
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

export function findBlender() {
  const candidates = [process.env.BLENDER, "/Applications/Blender.app/Contents/MacOS/Blender", "blender"].filter(
    Boolean,
  );
  for (const bin of candidates) {
    if (bin.includes("/")) {
      if (existsSync(bin)) return bin;
    } else if (spawnSync("which", [bin]).status === 0) {
      return bin;
    }
  }
  throw new Error("Blender not found. Set $BLENDER to the Blender executable.");
}

function main() {
  const argv = process.argv.slice(2);
  if (!argv[0]) {
    console.error("usage: node scripts/blender.mjs <blender/script.py> [--blend <file>] [-- args...]");
    process.exit(2);
  }
  const [script, ...rest] = argv;
  const blendAt = rest.indexOf("--blend");
  const blend = blendAt >= 0 ? path.join(ROOT, rest.splice(blendAt, 2)[1]) : null;
  const args = blend ? ["-b", blend, "--python", path.join(ROOT, "blender", script)] : ["-b", "--python", path.join(ROOT, "blender", script)];
  const result = spawnSync(findBlender(), [...args, "--", ...rest], { cwd: ROOT, stdio: "inherit" });
  process.exit(result.status ?? 1);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();

import { rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const out = new URL("../../backend/frontend/", import.meta.url);
for (const entry of ["assets", "index.html", "legacy.html", "favicon.svg"]) {
  rmSync(fileURLToPath(new URL(entry, out)), { recursive: true, force: true });
}

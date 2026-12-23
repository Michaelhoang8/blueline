import { copyFileSync, mkdirSync } from "node:fs";
mkdirSync("site/fonts", { recursive: true });
for (const f of ["index.html", "style.css"]) copyFileSync(`web/${f}`, `site/${f}`);
const at = "node_modules/";
copyFileSync(at + "@fontsource-variable/national-park/files/national-park-latin-wght-normal.woff2", "site/fonts/national-park.woff2");
copyFileSync(at + "@fontsource/architects-daughter/files/architects-daughter-latin-400-normal.woff2", "site/fonts/architects-daughter.woff2");

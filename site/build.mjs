// Builds the static site into dist/ using only Node built-ins (Node 24+).
import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { renderPage } from "./src/page.ts";

const at = (path) => new URL(path, import.meta.url);
const placeholder = "<!-- page -->";

const shell = await readFile(at("index.html"), "utf8");
if (!shell.includes(placeholder)) {
  throw new Error(`index.html is missing ${placeholder}`);
}

await rm(at("dist/"), { recursive: true, force: true });
await cp(at("public/"), at("dist/"), { recursive: true });
await mkdir(at("dist/assets/"));
await cp(at("src/site.js"), at("dist/assets/site.js"));
await cp(at("src/styles.css"), at("dist/assets/styles.css"));
await writeFile(at("dist/index.html"), shell.replace(placeholder, () => renderPage()));

console.log("Built site/dist");

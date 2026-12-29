import { rename } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));

// One file without outside requests: preview_page.py puts the episode's data into it.
export default defineConfig({
  plugins: [react(), tailwindcss(), viteSingleFile(), { name: "page", closeBundle: () => rename(here("dist/index.html"), here("page.html")) }],
  resolve: { alias: { "@": here("src") } },
});

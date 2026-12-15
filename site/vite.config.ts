import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { resolve } from "node:path";

// base "./" so the built folder works from any static host or sub-path.
// Two pages: the landing page (index.html) and the waitlist page (waitlist/index.html).
export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  build: { rollupOptions: { input: { main: resolve(__dirname, "index.html"), waitlist: resolve(__dirname, "waitlist/index.html") } } },
});

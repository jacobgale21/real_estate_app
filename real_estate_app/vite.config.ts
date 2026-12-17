import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
// https://vite.dev/config/
export default defineConfig({
  plugins: [tailwindcss(), react()],
  server: {
    proxy: {
      "/upload-input-pdf": "http://127.0.0.1:8000",
      "/upload-comparison-pdf": "http://127.0.0.1:8000",
      "/generate-report": "http://127.0.0.1:8000",
      "/generate-report-chatgpt": "http://127.0.0.1:8000",
      "/generate-report-manual": "http://127.0.0.1:8000",
      "/generate-chatgpt-prompt-manual": "http://127.0.0.1:8000",
      "/download-report": "http://127.0.0.1:8000",
      "/view-report": "http://127.0.0.1:8000",
      "/files": "http://127.0.0.1:8000",
    },
  },
});

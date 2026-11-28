import { defineConfig } from "vite";

export default defineConfig({
  build: {
    rolldownOptions: {
      onLog(level, log, forward) {
        // Ant Design's client directives need no special handling in this browser-only app.
        const antDesign = log.message.includes("/antd/es/") || log.message.includes("/@ant-design/icons/es/");
        if (log.code === "MODULE_LEVEL_DIRECTIVE" && log.message.includes('"use client"') && antDesign) {
          return;
        }
        forward(level, log);
      },
    },
  },
});

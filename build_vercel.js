const fs = require("fs");

fs.mkdirSync("dist", { recursive: true });
fs.copyFileSync("backend/app/web/index.html", "dist/index.html");
fs.writeFileSync(
  "dist/config.js",
  `window.ROADGUARD_API_BASE = ${JSON.stringify(process.env.API_BASE_URL || "")};\n`
);

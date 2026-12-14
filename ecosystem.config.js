// pm2 start ecosystem.config.js   (Telegram token/chat id go in .env next to this file)
const fs = require("fs");
const envFile = __dirname + "/.env";
const env = fs.existsSync(envFile)
  ? Object.fromEntries(fs.readFileSync(envFile, "utf8").split(/\r?\n/)
      .filter((l) => /^\s*[A-Z_]+\s*=/.test(l))
      .map((l) => [l.slice(0, l.indexOf("=")).trim(), l.slice(l.indexOf("=") + 1).trim()]))
  : {};

module.exports = {
  apps: [{
    name: "oci-free-vm",
    script: "create_vm.py",
    cwd: __dirname,
    interpreter: __dirname + "/.venv/bin/python",
    env,
    stop_exit_codes: [0],   // VM created / already exists -> stay stopped
    restart_delay: 60000,
    min_uptime: 300000,     // crash within 5 min counts as unstable...
    max_restarts: 10,       // ...so a missing .pem / LimitExceeded stops after 10 tries instead of spamming
  }],
};

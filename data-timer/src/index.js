// saltwater-dashboard-data-timer: the outside data timer for Saltwater Dashboard (README.md here). Cloudflare runs this every
// 10 minutes (wrangler.toml); each run decides what is due and logs one line. No fetch handler: it serves nothing.
import { tick } from './tick.js';

export default {
  async scheduled(controller, env) {
    const line = await tick({ now: Date.now(), scheduled: controller.scheduledTime, token: env.GITHUB_DISPATCH_TOKEN, fetch: (u, i) => fetch(u, i) });
    (line.includes('not started:') ? console.error : console.log)(line);
  },
};

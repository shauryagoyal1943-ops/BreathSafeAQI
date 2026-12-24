const OWNER = "shauryagoyal1943-ops";
const REPOSITORY = "BreathSafeAQI";
const WORKFLOW = "refresh-site.yml";
const API_VERSION = "2022-11-28";

export default {
  async scheduled(controller, env, ctx) {
    ctx.waitUntil(dispatchRefresh(env, controller));
  },

  async fetch(request) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return Response.json({
        service: "BreathSee hourly refresh scheduler",
        schedule: "hourly at minute 0 UTC",
        workflow: `https://github.com/${OWNER}/${REPOSITORY}/actions/workflows/${WORKFLOW}`,
      }, {
        headers: {
          "Cache-Control": "no-store",
          "Access-Control-Allow-Origin": "*",
        },
      });
    }
    return new Response("Not found", { status: 404 });
  },
};

async function dispatchRefresh(env, controller) {
  if (!env.GITHUB_TOKEN) {
    throw new Error("GITHUB_TOKEN secret is not configured");
  }

  const response = await fetch(
    `https://api.github.com/repos/${OWNER}/${REPOSITORY}/actions/workflows/${WORKFLOW}/dispatches`,
    {
      method: "POST",
      headers: {
        "Accept": "application/vnd.github+json",
        "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
        "X-GitHub-Api-Version": API_VERSION,
        "Content-Type": "application/json",
        "User-Agent": "BreathSee-hourly-refresh",
      },
      body: JSON.stringify({ ref: "main" }),
    },
  );

  if (response.status !== 204) {
    // Do not log response text; it may contain provider or credential details.
    throw new Error(`GitHub workflow dispatch failed with HTTP ${response.status}`);
  }

  console.log(JSON.stringify({
    event: "refresh_dispatched",
    workflow: WORKFLOW,
    scheduled_time: controller.scheduledTime,
    cron: controller.cron,
  }));
}

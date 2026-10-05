# Browser for the Browser Agent (docs/features/browser-agent.md §3).
# Runs a Playwright server; the worker connects over WebSocket. The container is
# only on the internal `browser_net` network: no route out except egress-proxy.
FROM mcr.microsoft.com/playwright:v1.63.0-noble
RUN npm install -g playwright@1.63.0 && npm cache clean --force
USER pwuser
EXPOSE 3000
# BROWSER_WS_SECRET is the WebSocket path — page scripts that reach the server
# on loopback can't guess it.
CMD ["sh", "-c", "exec playwright run-server --port 3000 --host 0.0.0.0 --path \"/${BROWSER_WS_SECRET:-browser}\""]

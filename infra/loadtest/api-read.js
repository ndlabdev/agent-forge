// Read-heavy API load test (no writes, no LLM calls).
//
//   docker run --rm -i --add-host=host.docker.internal:host-gateway \
//     -e BASE=http://host.docker.internal:8000/api/v1 -e TOKEN=<access token> \
//     -e AGENT_ID=<agent id> -e RUN_ID=<run id> \
//     -v "$PWD/infra/loadtest:/scripts" grafana/k6:1.2.2 run /scripts/api-read.js
//
// TOKEN is a short-lived access token of a test account; never commit one.
import http from 'k6/http'
import { check } from 'k6'

const BASE = __ENV.BASE
const H = { headers: { Authorization: `Bearer ${__ENV.TOKEN}` } }
const AGENT = __ENV.AGENT_ID
const RUN = __ENV.RUN_ID

// Weighted like a dashboard session: lists and details most, analytics less.
const ENDPOINTS = [
  ['users_me', '/users/me', 10],
  ['agents_list', '/agents?limit=20', 15],
  ['agent_detail', `/agents/${AGENT}`, 10],
  ['runs_list', '/runs?limit=20', 15],
  ['run_detail', `/runs/${RUN}`, 10],
  ['chat_sessions', `/agents/${AGENT}/chat/sessions?limit=20`, 8],
  ['notifications', '/notifications?limit=20', 6],
  ['approvals_count', '/approvals/count', 6],
  ['ai_models', '/ai-models', 5],
  ['marketplace', '/marketplace?limit=20', 5],
  ['analytics_overview', '/analytics/overview?days=30', 5],
  ['health', '@health', 5]
]
const TOTAL = ENDPOINTS.reduce((s, e) => s + e[2], 0)

export const options = {
  scenarios: {
    ramp: {
      executor: 'ramping-vus',
      stages: [
        { duration: '30s', target: 10 },
        { duration: '60s', target: 10 },
        { duration: '30s', target: 25 },
        { duration: '60s', target: 25 },
        { duration: '30s', target: 50 },
        { duration: '60s', target: 50 },
        { duration: '15s', target: 0 }
      ]
    }
  },
  thresholds: { http_req_failed: ['rate<0.01'] },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max']
}

for (const [name] of ENDPOINTS) {
  options.thresholds[`http_req_duration{name:${name}}`] = ['p(95)<100000'] // forces per-endpoint stats in the summary
}

function pick() {
  let r = Math.random() * TOTAL
  for (const e of ENDPOINTS) {
    r -= e[2]
    if (r <= 0) return e
  }
  return ENDPOINTS[0]
}

export default function () {
  const [name, path] = pick()
  const url = path === '@health' ? BASE.replace(/\/v1$/, '') + '/health' : `${BASE}${path}`
  const res = http.get(url, Object.assign({ tags: { name } }, H))
  check(res, { 'status 200': r => r.status === 200 })
}

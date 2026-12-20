import http from 'k6/http';
import { check } from 'k6';

const base = __ENV.EVENTOPS_BASE || 'http://127.0.0.1:8086';

export const options = {
  scenarios: {
    workspace: { executor: 'shared-iterations', vus: 10, iterations: 200, maxDuration: '60s' },
  },
  thresholds: {
    checks: ['rate==1'],
    http_req_failed: ['rate==0'],
    'http_req_duration{flow:workspace}': ['p(95)<1000'],
  },
};

export function setup() {
  const response = http.post(`${base}/api/login`, JSON.stringify({
    email: 'admin@eventops.test', password: 'eventops-demo',
  }), { headers: { 'Content-Type': 'application/json' } });
  if (response.status !== 200 || !response.cookies.eventops_session) {
    throw new Error(`Demo login failed (${response.status})`);
  }
  return { session: response.cookies.eventops_session[0].value };
}

export default function ({ session }) {
  const response = http.get(`${base}/api/events/summit-demo/workspace`, {
    cookies: { eventops_session: session }, tags: { flow: 'workspace' },
  });
  check(response, {
    'workspace returns 200': (r) => r.status === 200,
    'workspace contains stats': (r) => r.status === 200 && r.json('stats') !== undefined,
  });
}

import http from 'k6/http';
import { check, sleep } from 'k6';

const baseUrl = (__ENV.BASE_URL || '').replace(/\/$/, '');
if (!baseUrl) throw new Error('Set BASE_URL to the ALB URL, for example http://andes-....elb.amazonaws.com');

export const options = {
  stages: [
    { duration: '30s', target: 10 },
    { duration: '2m', target: 30 },
    { duration: '30s', target: 0 },
  ],
  thresholds: { http_req_failed: ['rate<0.05'], http_req_duration: ['p(95)<1500'] },
};

export default function () {
  const response = http.get(`${baseUrl}/api/products`);
  check(response, { 'GET /api/products returned 200': (r) => r.status === 200 });
  sleep(0.3);
}

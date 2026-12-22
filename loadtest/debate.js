// k6 load test: each virtual user plays complete debates (safety check, 3 objections, judge),
// one after the other, until the time is up. A debate that has started may finish.
//   docker run --rm -i --network container:devils-advocate-frontend-1 \
//     grafana/k6:2.4.0 run - < loadtest/debate.js
// Other values for one run, without editing: add -e VUS=4 -e DURATION=10m
// Raise RATE_LIMIT_PER_MINUTE first: all virtual users share one IP address.
import http from "k6/http";
import { check, fail, sleep } from "k6";
import { Counter, Trend } from "k6/metrics";

const BASE = __ENV.BASE_URL || "http://localhost:8000";
// TODO(member4-task6): set the users (0) and the duration ("0s"), run the test, write the result in RESULTS.md
const VUS = Number(__ENV.VUS || 0);
const DURATION = __ENV.DURATION || "0s";
const THINK = Number(__ENV.THINK_SECONDS || 0); // time a person spends reading and typing

export const options = {
  scenarios: {
    debates: { executor: "constant-vus", vus: VUS, duration: DURATION, gracefulStop: "15m" },
  },
  thresholds: {
    checks: ["rate>0.99"],
    objection_seconds: [`p(95)<${__ENV.MAX_OBJECTION_SECONDS || 30}`], // our limit for "handles it"
  },
  summaryTrendStats: ["avg", "med", "p(95)", "max"],
};

const objectionTime = new Trend("objection_seconds");
const verdictTime = new Trend("verdict_seconds");
const debateTime = new Trend("debate_seconds");
const completed = new Counter("debates_completed");

function post(path, body) {
  return http.post(BASE + path, body ? JSON.stringify(body) : null, {
    headers: { "Content-Type": "application/json" }, timeout: "600s",
  });
}

export default function () {
  const start = Date.now();
  const created = post("/api/debates", { decision: "I will quit my job to open a bakery.", persona: "investor" });
  if (!check(created, { "debate created": (r) => r.status === 200 && r.json("id") })) fail(created.body);
  const id = created.json("id");
  for (let round = 1; round <= 3; round++) {
    const res = post(`/api/debates/${id}/objection`);
    if (!check(res, { "objection streamed": (r) => r.status === 200 && r.body.includes('"done"') })) fail(res.body);
    objectionTime.add(res.timings.duration / 1000);
    sleep(THINK);
    check(post(`/api/debates/${id}/reply`, { text: "I have a year of savings and two years of sales data." }),
      { "reply accepted": (r) => r.status === 200 });
  }
  const verdict = post(`/api/debates/${id}/verdict`);
  if (!check(verdict, { "verdict valid": (r) => r.status === 200 && r.json("total") <= 40 })) fail(verdict.body);
  verdictTime.add(verdict.timings.duration / 1000);
  debateTime.add((Date.now() - start) / 1000);
  completed.add(1);
}

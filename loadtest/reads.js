import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  scenarios: {
    product_reads: {
      executor: "ramping-vus",
      startVUs: 1,
      stages: [
        { duration: "20s", target: 20 },
        { duration: "40s", target: 50 },
        { duration: "20s", target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<300", "p(99)<800"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://localhost:3000";

export function setup() {
  if (!__ENV.PRODUCT_ID) {
    throw new Error("PRODUCT_ID is required");
  }
  return { productId: __ENV.PRODUCT_ID };
}

export default function (data) {
  const response = http.get(`${BASE_URL}/products/${data.productId}`);
  check(response, {
    "status is 200": (r) => r.status === 200,
    "body has id": (r) => r.json("id") === data.productId,
  });
  sleep(0.2);
}

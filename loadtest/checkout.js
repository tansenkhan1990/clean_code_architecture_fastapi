import http from "k6/http";
import { check, sleep } from "k6";

/*
 * Requires a customer with `EMAIL`/`PASSWORD` and a product with enough
 * stock (`PRODUCT_ID`). Raise RATE_LIMIT_MAX for a meaningful load profile.
 * A 409 checkout_conflict / 402 decline is a valid outcome under contention.
 */
export const options = {
  scenarios: {
    checkout: {
      executor: "constant-vus",
      vus: 10,
      duration: "40s",
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<1500"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://localhost:3000";

export function setup() {
  const login = http.post(
    `${BASE_URL}/auth/login`,
    JSON.stringify({
      email: __ENV.EMAIL,
      password: __ENV.PASSWORD,
    }),
    { headers: { "Content-Type": "application/json" } },
  );

  if (login.status !== 200) {
    throw new Error(`login failed: ${login.status} ${login.body}`);
  }

  if (!__ENV.PRODUCT_ID) {
    throw new Error("PRODUCT_ID is required");
  }

  return {
    token: login.json("accessToken"),
    customerId: login.json("customer").id,
    productId: __ENV.PRODUCT_ID,
  };
}

export default function (data) {
  const auth = { Authorization: `Bearer ${data.token}` };
  const jsonHeaders = { ...auth, "Content-Type": "application/json" };

  const cart = http.post(
    `${BASE_URL}/customers/${data.customerId}/cart/items`,
    JSON.stringify({ productId: data.productId, quantity: 1 }),
    { headers: jsonHeaders },
  );
  check(cart, { "cart accepted": (r) => [200, 409, 429].includes(r.status) });

  if (cart.status === 200) {
    const response = http.post(
      `${BASE_URL}/checkout`,
      JSON.stringify({ customerId: data.customerId, currency: "USD" }),
      {
        headers: {
          ...jsonHeaders,
          "Idempotency-Key": `k6-${__VU}-${__ITER}-${Date.now()}`,
        },
      },
    );
    check(response, {
      "checkout ok": (r) => [200, 201, 202, 402, 409, 429].includes(r.status),
    });
  }

  sleep(0.5);
}

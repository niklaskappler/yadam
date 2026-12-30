import assert from "node:assert/strict";
import test from "node:test";
import { refuse } from "../app/access.ts";

const status = (headers: Record<string, string>) => refuse(new Request("http://x/", { headers }))?.status ?? 200;
const login = (password: string) => ({ authorization: "Basic " + Buffer.from("me:" + password).toString("base64") });

test("only known names and IP addresses are served", () => {
  process.env.YADAM_HOSTS = "yadam.example.com, NAS.local";
  for (const host of ["localhost:8765", "127.0.0.1:8765", "192.168.1.5:8765", "[::1]:8765", "yadam.example.com", "nas.local:80"]) assert.equal(status({ host }), 200, host);
  for (const host of ["evil.example", "yadam.example.com.evil.example", "", "1.2.3.4.evil.example"]) assert.equal(status({ host }), 403, host);
});

test("other websites cannot send requests", () => {
  const host = "yadam.example.com";
  assert.equal(status({ host, origin: "https://yadam.example.com" }), 200);
  for (const origin of ["https://evil.example", "null", "https://yadam.example.com:444"]) assert.equal(status({ host, origin }), 403, origin);
  assert.equal(status({ host, "sec-fetch-site": "cross-site" }), 403);
});

test("a password protects everything once it is set", () => {
  const host = "localhost";
  process.env.YADAM_PASSWORD = "pä:ss";
  assert.equal(status({ host }), 401);
  for (const wrong of ["", "wrong", "pä:sS", "pä:ss ", "pä:s"]) assert.equal(status({ host, ...login(wrong) }), 401, wrong);
  for (const authorization of ["Basic", "Basic !", "Bearer x"]) assert.equal(status({ host, authorization }), 401, authorization);
  assert.equal(status({ host, ...login("pä:ss") }), 200);
  assert.equal(status({ host, ...login("pä:ss"), origin: "https://evil.example" }), 403);
  delete process.env.YADAM_PASSWORD;
});

import { test } from "node:test";
import assert from "node:assert/strict";
import { generateKeyPairSync, sign } from "node:crypto";
import { handle } from "./worker.mjs";
const { privateKey, publicKey } = generateKeyPairSync("rsa", {
  modulusLength: 2048,
});
const binding = {
  publicKey: publicKey
    .export({ type: "spki", format: "der" })
    .toString("base64"),
  project: "id",
  repository: "example/site",
  hostname: "fixture.pages.dev",
  origin: "http://127.0.0.1:3100",
};
const base = "https://fixture.pages.dev";
const encode = (v) => Buffer.from(JSON.stringify(v)).toString("base64url");
const now = Math.floor(Date.now() / 1000);
function grant(changes = {}) {
  const message =
    encode({ alg: "RS256" }) +
    "." +
    encode({
      iss: "cloudpilot-preview",
      aud: binding.hostname,
      sub: "id",
      repo: "example/site",
      branch: "develop",
      sha: "a".repeat(40),
      iat: now,
      exp: now + 600,
      ...changes,
    });
  return (
    message +
    "." +
    sign("RSA-SHA256", Buffer.from(message), privateKey).toString("base64url")
  );
}
const post = (token, origin = binding.origin) => {
  const body = "grant=" + token;
  return new Request(base + "/_access", {
    method: "POST",
    body,
    headers: {
      origin,
      "content-type": "application/x-www-form-urlencoded",
      "content-length": String(body.length),
    },
  });
};
test("deny before any origin request", async () => {
  const blocked = [
    new Request(base),
    new Request(base + "/img/a.png"),
    post(grant() + "x"),
    post(grant(), "https://elsewhere.example"),
    post(grant({ exp: now - 1 })),
    post(grant({ iat: now - 60, exp: now + 60 })),
    post(grant({ branch: "main" })),
    post(grant({ aud: "other.pages.dev" })),
    post(grant({ repo: "other/site" })),
    post(grant({ sub: "foreign" })),
  ];
  for (const req of blocked)
    assert.equal((await handle(req, binding, () => assert.fail())).status, 403);
});
test("valid signed grant pins assets and keeps cookies off GitHub", async () => {
  const response = await handle(post(grant()), binding);
  assert.equal(response.status, 303);
  assert.match(response.headers.get("set-cookie"), /Secure; HttpOnly/);
  const cookie = response.headers.get("set-cookie").split(";")[0];
  const get = (path) => new Request(base + path, { headers: { cookie } });
  let target, options;
  const css = await handle(get("/style.css"), binding, async (u, o) => {
    target = u;
    options = o;
    return new Response("body{}");
  });
  assert.equal(css.status, 200);
  assert.equal(
    target,
    "https://raw.githubusercontent.com/example/site/" +
      "a".repeat(40) +
      "/style.css",
  );
  assert.deepEqual(Object.keys(options.headers), ["User-Agent"]);
  assert.match(css.headers.get("cache-control"), /no-store/);
  for (const path of [
    "/.env",
    "/.git/file.js",
    "/node_modules/app.js",
    "/a%2F..%2Ffile.html",
  ])
    assert.equal(
      (await handle(get(path), binding, () => assert.fail())).status,
      403,
    );
});

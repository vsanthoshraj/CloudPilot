// The operator injects public configuration only. No application files are uploaded.
const config = /*PUBLIC_BINDING*/ null;
const types = {
  html: "text/html; charset=utf-8",
  css: "text/css",
  js: "text/javascript",
  mjs: "text/javascript",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  webp: "image/webp",
  svg: "image/svg+xml",
  gif: "image/gif",
  ico: "image/x-icon",
  woff: "font/woff",
  woff2: "font/woff2",
  avif: "image/avif",
};
const headers = {
  "Cache-Control": "private, no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "Cross-Origin-Resource-Policy": "same-origin",
  "Content-Security-Policy":
    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; worker-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
};
const denied = () =>
  new Response("Private development site. Open it from CloudPilot.", {
    status: 403,
    headers,
  });
function decode(value) {
  return Uint8Array.from(
    atob(value.replace(/-/g, "+").replace(/_/g, "/")),
    (c) => c.charCodeAt(0),
  );
}
async function verify(token, binding, first) {
  if (!token || token.length > 2048 || !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(token))
    return null;
  const [head, body, signature] = token.split(".");
  const key = await crypto.subtle.importKey(
    "spki",
    decode(binding.publicKey),
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false,
    ["verify"],
  );
  if (
    !(await crypto.subtle.verify(
      "RSASSA-PKCS1-v1_5",
      key,
      decode(signature),
      new TextEncoder().encode(head + "." + body),
    ))
  )
    return null;
  const json = (s) => JSON.parse(new TextDecoder().decode(decode(s)));
  const claims = json(body);
  const now = Math.floor(Date.now() / 1000);
  if (
    json(head).alg !== "RS256" ||
    claims.iss !== "cloudpilot-preview" ||
    claims.aud !== binding.hostname ||
    claims.repo !== binding.repository ||
    claims.sub !== binding.project ||
    claims.branch !== "develop" ||
    !/^[a-f0-9]{40}$/.test(claims.sha) ||
    !Number.isInteger(claims.iat) ||
    !Number.isInteger(claims.exp) ||
    claims.iat > now + 5 ||
    claims.exp <= now ||
    claims.exp > claims.iat + 600 ||
    (first && now - claims.iat > 45)
  )
    return null;
  return claims;
}
export async function handle(request, binding, load = fetch) {
  const url = new URL(request.url);
  if (!binding || url.protocol !== "https:" || url.host !== binding.hostname)
    return denied();
  const first = request.method === "POST" && url.pathname === "/_access";
  let token, claims;
  try {
    if (first) {
      if (
        request.headers.get("origin") !== binding.origin ||
        request.headers.get("content-type")?.split(";")[0] !==
          "application/x-www-form-urlencoded" ||
        !/^\d{1,4}$/.test(request.headers.get("content-length") || "") ||
        Number(request.headers.get("content-length")) > 2500
      )
        return denied();
      token = new URLSearchParams(await request.text()).get("grant");
    } else {
      if (!["GET", "HEAD"].includes(request.method)) return denied();
      token = request.headers
        .get("cookie")
        ?.match(/(?:^|;\s*)__Host-cp-dev=([\w.-]+)/)?.[1];
    }
    claims = await verify(token, binding, first);
  } catch {
    return denied();
  }
  if (!claims) return denied();
  if (first)
    return new Response(null, {
      status: 303,
      headers: {
        ...headers,
        Location: "/",
        "Set-Cookie":
          "__Host-cp-dev=" +
          token +
          "; Secure; HttpOnly; SameSite=Lax; Path=/; Max-Age=600",
      },
    });
  let path;
  try {
    path = decodeURIComponent(url.pathname.slice(1));
  } catch {
    return denied();
  }
  if (!path || path.endsWith("/")) path += "index.html";
  const ext = path.split(".").pop().toLowerCase();
  if (
    path.length > 240 ||
    !Object.hasOwn(types, ext) ||
    !path
      .split("/")
      .every(
        (part) =>
          /^[a-zA-Z0-9_-][a-zA-Z0-9_.() -]*$/.test(part) &&
          part.toLowerCase() !== "node_modules",
      )
  )
    return denied();
  const target =
    "https://raw.githubusercontent.com/" +
    binding.repository +
    "/" +
    claims.sha +
    "/" +
    path.split("/").map(encodeURIComponent).join("/");
  try {
    const res = await load(target, {
      method: request.method,
      redirect: "error",
      headers: { "User-Agent": "CloudPilot-static-preview" },
    });
    if (res.status === 404)
      return new Response("File not found", { status: 404, headers });
    if (
      res.status !== 200 ||
      Number(res.headers.get("content-length")) > 12582912
    )
      throw Error();
    return new Response(res.body, {
      headers: {
        ...headers,
        "Content-Type": types[ext],
        "X-Preview-Commit": claims.sha,
      },
    });
  } catch {
    return new Response("Source unavailable", { status: 502, headers });
  }
}
export default {
  fetch(request) {
    return handle(request, config);
  },
};

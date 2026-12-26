"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { GitBranch, ArrowUpRight, Monitor } from "lucide-react";
import { z } from "zod";
import { localAppUrl, localBranch, commitSha as sha } from "@/lib/local-app";
import { Button } from "./ui/button";

const slot = z.object({
  head: sha,
  services: z
    .object({ web: z.boolean(), api: z.boolean(), db: z.boolean() })
    .nullish(),
  commit: sha.nullable(),
  state: z.enum(["running", "empty", "stopped", "unhealthy"]),
  rollback: z.boolean(),
  url: localAppUrl.nullable(),
});
const event = z.object({
  action: z.string(),
  branch: localBranch,
  sha,
});
const schema = z.object({
  branches: z
    .object({ main: slot, develop: slot })
    .refine(
      ({ main, develop }) =>
        (!main.url || main.url.includes("-main-")) &&
        (!develop.url || develop.url.includes("-develop-")),
    )
    .nullable(),
  job: event.nullable(),
  events: z.array(event.extend({ state: z.string(), at: z.number() })),
});
const labels = {
  build: "Deploy",
  start: "Start",
  stop: "Stop",
  restart: "Restart",
  rollback: "Roll back",
};
type Branch = "main" | "develop";
type RequestBody =
  | { action: keyof typeof labels; branch: Branch; sha: string }
  | "pair"
  | "disconnect";

async function request(url: string, csrf: string, action?: RequestBody) {
  const res = await fetch(
    url + (typeof action === "string" ? "/" + action : ""),
    {
      method: action ? "POST" : "GET",
      cache: "no-store",
      headers: action
        ? { "X-CSRF-Token": csrf, "Content-Type": "application/json" }
        : {},
      body: action
        ? JSON.stringify(typeof action === "string" ? {} : action)
        : undefined,
    },
  );
  const data = await res.json().catch(() => null);
  if (!res.ok)
    throw Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Could not reach the local service.",
    );
  return data as unknown;
}

export function LocalRuntime({
  org,
  project,
  csrf,
}: {
  org: string;
  project: string;
  csrf: string;
}) {
  const url =
    "/api/v1/organizations/" + org + "/projects/" + project + "/runtime";
  const [code, setCode] = useState("");
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [expired, setExpired] = useState(false);
  const query = useQuery({
    queryKey: ["runtime", org, project, csrf],
    gcTime: 0,
    retry: false,
    queryFn: async () => schema.parse(await request(url, csrf)),
    refetchInterval: (q) =>
      q.state.data?.job || code ? 3000 : q.state.data?.branches ? 8000 : false,
  });
  const branches = query.data?.branches;
  const job = query.data?.job;
  useEffect(() => {
    if (!code) return;
    const timer = setTimeout(
      () => {
        setCode("");
        setExpired(!branches);
      },
      branches ? 0 : 180000,
    );
    return () => clearTimeout(timer);
  }, [code, branches]);
  const change = useMutation({
    gcTime: 0,
    mutationFn: async (body: RequestBody) => {
      const data = await request(url, csrf, body);
      if (body === "pair") {
        setCode(z.object({ code: z.string().length(32) }).parse(data).code);
        setCopied(false);
        setCopyFailed(false);
        setExpired(false);
      }
    },
    onSettled: () => query.refetch(),
  });
  const busy = change.isPending || !!job;
  function act(action: keyof typeof labels, branch: Branch) {
    if (!branches || busy) return;
    if (
      (branch === "main" || action === "rollback") &&
      !window.confirm(labels[action] + " " + branch + " on this computer?")
    )
      return;
    change.mutate({ action, branch, sha: branches[branch].head });
  }
  return (
    <section aria-label="Local Docker" className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="mr-auto flex items-center gap-2 font-semibold">
          <Monitor size={18} />
          Local Docker
        </h3>
        {!query.isError && !query.isPending && !branches && !code && !job && (
          <Button
            variant="outline"
            disabled={busy}
            onClick={() => change.mutate("pair")}
          >
            Connect computer
          </Button>
        )}
      </div>
      {query.isPending ? (
        <p role="status">Checking connection…</p>
      ) : query.isError ? (
        <div role="alert">
          Connection unavailable.{" "}
          <button
            className="text-primary underline"
            onClick={() => void query.refetch()}
          >
            Retry
          </button>
        </div>
      ) : branches ? (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            {(["main", "develop"] as const).map((branch) => {
              const s = branches[branch];
              const running = s.state === "running";
              const next =
                !s.services && s.state === "stopped" && s.head === s.commit
                  ? "start"
                  : "build";
              return (
                <article
                  key={branch}
                  className="min-w-0 space-y-4 rounded-xl border bg-background/60 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="flex items-center gap-2 font-medium">
                      <GitBranch size={16} />
                      {branch}
                    </h4>
                    <span
                      className={
                        running
                          ? "text-sm text-primary"
                          : "text-sm text-muted-foreground"
                      }
                    >
                      {
                        {
                          running: "Running",
                          stopped: "Stopped",
                          empty: "Ready to deploy",
                          unhealthy: "Health check failed",
                        }[s.state]
                      }
                    </span>
                  </div>
                  {s.services && (
                    <ul
                      className="flex flex-wrap gap-2 text-xs"
                      aria-label={branch + " services"}
                    >
                      {(["web", "api", "db"] as const).map((key) => (
                        <li key={key} className="rounded-md border px-2 py-1">
                          {{ web: "Frontend", api: "API", db: "Database" }[key]}{" "}
                          - {s.services?.[key] ? "Healthy" : "Unavailable"}
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="font-mono text-xs text-muted-foreground">
                    {s.commit?.slice(0, 8) ?? s.head.slice(0, 8)}
                    {s.commit && s.commit !== s.head
                      ? " · New commit " + s.head.slice(0, 8)
                      : ""}
                  </p>
                  <div className="flex flex-wrap items-center gap-3">
                    {running && s.url && (
                      <Button asChild>
                        <a target="_blank" rel="noreferrer" href={s.url}>
                          Open {branch}
                          <ArrowUpRight />
                        </a>
                      </Button>
                    )}
                    {(!s.services || branch === "develop") &&
                      (!running || s.commit !== s.head) && (
                        <Button
                          variant={running ? "outline" : "default"}
                          disabled={busy}
                          onClick={() => act(next, branch)}
                        >
                          {labels[next]} {branch}
                        </Button>
                      )}
                    {!s.services && s.commit && (
                      <details className="w-full">
                        <summary>Manage {branch}</summary>
                        <div className="flex flex-wrap gap-2">
                          {(["build", "restart", "stop", "rollback"] as const)
                            .filter((a) =>
                              a === "rollback"
                                ? s.rollback
                                : a === "build"
                                  ? running && s.head === s.commit
                                  : s.state !== "stopped",
                            )
                            .map((a) => (
                              <Button
                                key={a}
                                variant="outline"
                                disabled={busy}
                                onClick={() => act(a, branch)}
                              >
                                {a === "build" ? "Rebuild" : labels[a]}
                              </Button>
                            ))}
                        </div>
                      </details>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
          <details>
            <summary>Deployment activity</summary>
            {query.data.events.length === 0 && (
              <p className="text-sm">No actions this session.</p>
            )}
            {query.data.events.map((e, i) => (
              <p key={i} className="border-b py-2 text-sm">
                {new Date(e.at * 1000).toLocaleTimeString()} · {e.branch} ·{" "}
                {e.action} · {e.sha.slice(0, 8)} · {e.state}
              </p>
            ))}
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => change.mutate("disconnect")}
            >
              Disconnect computer
            </Button>
          </details>
        </>
      ) : code ? (
        <div className="space-y-3 rounded-xl border p-4 text-sm">
          <p>
            Run <code>scripts\agent.ps1</code> with PowerShell and select a
            trusted Git folder. Paste this code in the prompt within three
            minutes. Leave the agent open.
          </p>
          <details>
            <summary>Connecting Campus Seats?</summary>
            <p>
              From CloudPilot, replace the example path with your trusted clone.
              This starts both stacks and downloads dependencies.
            </p>
            <code className="block break-all">
              .\scripts\agent.ps1 C:\Projects\campus-seats --campus
              --allow-downloads
            </code>
          </details>
          <div className="flex flex-wrap items-center gap-2">
            <input
              aria-label="Connection code"
              type={copyFailed ? "text" : "password"}
              autoComplete="off"
              className="field min-w-0 flex-1 font-mono"
              readOnly
              value={code}
              onFocus={(e) => e.target.select()}
            />
            <Button
              onClick={() =>
                !navigator.clipboard
                  ? setCopyFailed(true)
                  : void navigator.clipboard
                      .writeText(code)
                      .then(() => setCopied(true))
                      .catch(() => setCopyFailed(true))
              }
            >
              {copied
                ? "Copied"
                : copyFailed
                  ? "Select and copy manually"
                  : "Copy code"}
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setCode("");
                change.mutate("disconnect");
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          {expired
            ? "Code expired. Connect again."
            : "Run main and develop side by side from a trusted local Git folder."}
        </p>
      )}
      {job && (
        <p role="status">
          {job.branch} · {job.action} in progress…
        </p>
      )}
      {!job &&
        query.data?.events[0] &&
        ["failed", "changed", "unhealthy"].includes(
          query.data.events[0].state,
        ) && (
          <p role="alert">
            Deployment interrupted. Check the branch and agent output before
            retrying.
          </p>
        )}
      {change.error && <p role="alert">{change.error.message}</p>}
    </section>
  );
}

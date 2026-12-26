"use client";

import { useState, useRef } from "react";
import { z } from "zod";
import { localAppUrl, localBranch, commitSha as sha } from "@/lib/local-app";
import { GitBranch, ArrowUpRight } from "lucide-react";

const slot = z
  .object({
    branch: localBranch,
    sha,
    image: z.string().regex(/^sha256:[a-f0-9]{64}$/),
    framework: z.string().min(1).max(64),
    healthy: z.boolean(),
    url: localAppUrl,
  })
  .refine((s) => s.url.includes("-" + s.branch + "-"));
const report = z
  .object({
    version: z.literal(1),
    checked: z.number().int().positive().max(4102444800),
    slots: z.array(slot).max(2),
  })
  .refine(
    ({ slots }) =>
      new Set(slots.map((s) => s.branch)).size === slots.length &&
      new Set(slots.map((s) => s.url.slice(0, 31))).size <= 1,
  );
export function BranchReport() {
  const [snapshot, setSnapshot] = useState<z.infer<typeof report>>();
  const [message, setMessage] = useState("");
  const serial = useRef(0);
  async function read(file: File) {
    const id = ++serial.current;
    setSnapshot(undefined);
    setMessage("Reading snapshot…");
    try {
      if (file.size > 8192) throw Error();
      const data = report.parse(JSON.parse(await file.text()));
      if (serial.current === id) {
        setSnapshot(data);
        setMessage("");
      }
    } catch {
      if (serial.current === id)
        setMessage(
          "Invalid snapshot. Run status and choose the generated preview.json.",
        );
    }
  }
  return (
    <div className="max-w-5xl space-y-6">
      <div className="panel space-y-4 p-6">
        <h2 className="text-lg font-semibold">Compare a saved snapshot</h2>
        <p className="max-w-2xl text-sm text-muted-foreground">
          Open a saved preview.json here. For live Docker controls, open your
          project.
        </p>
        <label className="inline-flex cursor-pointer items-center rounded-full bg-primary px-4 py-2 font-semibold text-black focus-within:ring-2 focus-within:ring-white focus-within:ring-offset-4 focus-within:ring-offset-black">
          Open snapshot
          <input
            type="file"
            className="sr-only"
            accept=".json"
            onChange={(e) => {
              const file = e.currentTarget.files?.[0];
              e.currentTarget.value = "";
              if (file) void read(file);
            }}
          />
        </label>
        {message && (
          <p role={message.startsWith("Invalid") ? "alert" : "status"}>
            {message}
          </p>
        )}
      </div>
      {snapshot && (
        <section aria-label="Branch comparison" className="space-y-3">
          <p role="status" className="text-sm text-muted-foreground">
            Checked {new Date(snapshot.checked * 1000).toLocaleString()} · Local
            snapshot
          </p>
          <div className="grid gap-4 lg:grid-cols-2">
            {(["main", "develop"] as const).map((branch) => {
              const s = snapshot.slots.find((row) => row.branch === branch);
              return (
                <article key={branch} className="panel min-w-0 space-y-4 p-6">
                  <h2 className="flex items-center gap-2 text-xl font-semibold">
                    <GitBranch size={18} />
                    {branch}
                  </h2>
                  {!s ? (
                    <p>No container recorded</p>
                  ) : (
                    <>
                      <p
                        className={
                          s.healthy ? "text-primary" : "text-amber-300"
                        }
                      >
                        {s.healthy
                          ? "Healthy at last check"
                          : "Unavailable at last check"}
                      </p>
                      <dl className="space-y-2 text-sm">
                        <dt className="text-muted-foreground">Framework</dt>
                        <dd className="break-all">{s.framework}</dd>
                        <dt className="text-muted-foreground">Commit</dt>
                        <dd className="break-all font-mono">{s.sha}</dd>
                        <dt className="text-muted-foreground">Image ID</dt>
                        <dd className="break-all font-mono">
                          {s.image.slice(7, 19)}
                        </dd>
                      </dl>
                      {s.healthy && (
                        <a
                          className="inline-flex items-center gap-2 font-medium text-primary underline"
                          target="_blank"
                          rel="noreferrer"
                          href={s.url}
                        >
                          Open {branch}
                          <ArrowUpRight size={16} />
                        </a>
                      )}
                    </>
                  )}
                </article>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}

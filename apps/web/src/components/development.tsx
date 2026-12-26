import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { Button } from "./ui/button";
import type { Deployment, Project } from "@/lib/projects";

type Props = {
  org: string;
  project: Project;
  csrf: string;
  dep?: Deployment;
  manage: boolean;
  onReady?: (url: string) => void;
};
const result = z.object({
  host: z.string().optional(),
  grant: z.string().optional(),
  state: z.string().optional(),
  message: z.string().optional(),
  missing: z.string().optional(),
  pull: z
    .string()
    .regex(/^https:\/\/github\.com\/[\w-]+\/[\w.-]+\/pull\/\d+$/)
    .optional(),
  preview_url: z
    .string()
    .regex(/^http:\/\/[a-f0-9]{32}\.localhost:\d+\/_open#[\w-]{43}$/)
    .optional(),
});
export function Development({
  org,
  project,
  csrf,
  dep,
  manage,
  onReady,
}: Props) {
  const client = useQueryClient();
  async function send(action: string) {
    const response = await fetch(
      `/api/v1/organizations/${org}/projects/${project.id}/development`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ action, deployment_id: dep?.id }),
      },
    );
    const data = await response.json().catch(() => null);
    if (!response.ok)
      throw Error(
        typeof data?.detail === "string"
          ? data.detail
          : "Could not reach CloudPilot. Try again.",
      );
    return result.parse(data);
  }
  const status = useQuery({
    queryKey: ["site-status", org, project.id, dep?.id],
    enabled: !!dep,
    queryFn: () => send("status"),
    retry: false,
    gcTime: 0,
  });
  const change = useMutation({
    gcTime: 0,
    mutationFn: send,
    onSuccess: async (data, action) => {
      if (action === "hosted") {
        if (!data.host || data.host !== project.preview_hostname || !data.grant)
          throw Error("Invalid preview destination.");
        const form = document.createElement("form");
        form.method = "POST";
        form.action = "https://" + data.host + "/_access";
        const input = document.createElement("input");
        input.type = "hidden";
        input.name = "grant";
        input.value = data.grant;
        form.append(input);
        document.body.append(form);
        form.submit();
        form.remove();
        return;
      }
      if (data.preview_url && action === "open") {
        window.location.assign(data.preview_url);
        return;
      }
      if (data.preview_url) onReady?.(data.preview_url);
      if (dep) await status.refetch();
      if (!data.missing)
        await client.invalidateQueries({
          queryKey: ["deployments", org, project.id],
        });
    },
  });
  const source = project.config.github_repository_full_name;
  const state = status.data?.state;
  const pull = status.data?.pull;
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm">
      {!dep && (
        <>
          {project.preview_hostname && (
            <div className="w-full space-y-2 rounded-xl border p-4">
              <h3 className="font-medium">Development &middot; develop</h3>
              <p className="break-all text-muted-foreground">
                {project.preview_hostname}
              </p>
              <Button
                disabled={change.isPending}
                onClick={() => change.mutate("hosted")}
              >
                {change.isPending && change.variables === "hosted"
                  ? "Opening private site…"
                  : "Open private site"}
              </Button>
              <p className="text-xs text-muted-foreground">
                Opens the latest commit for 10 minutes. Use the local preview to
                submit a review.
              </p>
            </div>
          )}
          <Button
            disabled={change.isPending}
            onClick={() =>
              change.mutate(change.data?.missing ? "create" : "preview")
            }
          >
            {change.data?.missing
              ? "Create develop from main and preview"
              : "Preview develop locally"}
          </Button>
          <span className="text-muted-foreground">
            {change.data?.missing
              ? `This creates a branch in ${source} on GitHub.`
              : "Local preview · 15 minutes"}
          </span>
        </>
      )}
      {dep && state === "expired" && <span>Preview expired</span>}
      {dep && state && state !== "expired" && (
        <Button
          variant="outline"
          disabled={change.isPending}
          onClick={() => change.mutate("open")}
        >
          View site
        </Button>
      )}
      {dep?.branch === "develop" && state === "opened" && (
        <Button
          disabled={change.isPending}
          onClick={() => {
            if (
              window.confirm(
                `Confirm you tested ${dep.commit_sha.slice(0, 12)} and request a GitHub pull request into main?`,
              )
            )
              change.mutate("review");
          }}
        >
          Tests passed · Request review
        </Button>
      )}
      {pull && (
        <a
          className="text-primary underline"
          target="_blank"
          rel="noreferrer"
          href={pull}
        >
          Review pull request
        </a>
      )}
      {pull && manage && dep && (
        <Button
          disabled={change.isPending}
          onClick={() => {
            if (
              window.confirm(
                `Merge develop at ${dep.commit_sha.slice(0, 12)} into ${source} main on GitHub?`,
              )
            )
              change.mutate("merge");
          }}
        >
          Merge pull request
        </Button>
      )}
      {change.isPending && <span role="status">Working…</span>}
      {change.data?.message && <span role="status">{change.data.message}</span>}
      {(change.error || status.error) && (
        <span role="alert" className="text-bad">
          {change.error?.message ?? status.error?.message}
        </span>
      )}
    </div>
  );
}

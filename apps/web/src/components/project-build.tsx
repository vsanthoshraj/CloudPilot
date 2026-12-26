import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { autoAnalyzeRepo } from "@/lib/github-oauth";
import { downloadText } from "@/lib/download-text";
import { Button } from "./ui/button";

export function ProjectBuild({
  org,
  repository,
  branch,
}: {
  org: string;
  repository: string;
  branch: string;
}) {
  const [open, setOpen] = useState(false);
  const [owner, repo] = repository.split("/");
  const query = useQuery({
    queryKey: ["build-plan", org, repository, branch],
    enabled: open,
    retry: false,
    gcTime: 0,
    queryFn: () => autoAnalyzeRepo(org, owner, repo, branch),
  });
  const dockerfile = query.data?.plan?.dockerfile;
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Advanced build settings</summary>
      {open && (
        <div className="space-y-3 py-3">
          {query.isPending && <p role="status">Reading {branch}…</p>}
          {query.error && (
            <div role="alert">
              {query.error.message}{" "}
              <Button variant="outline" onClick={() => void query.refetch()}>
                Retry
              </Button>
            </div>
          )}
          {query.data && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3>
                  Dockerfile · {branch} · {query.data.commit_sha.slice(0, 8)}
                </h3>
                {dockerfile && (
                  <Button
                    variant="outline"
                    onClick={() => downloadText("Dockerfile", dockerfile)}
                  >
                    Download Dockerfile
                  </Button>
                )}
              </div>
              {dockerfile ? (
                <pre className="overflow-x-auto rounded-xl bg-background p-4 text-xs">
                  {dockerfile}
                </pre>
              ) : (
                <p>
                  No Dockerfile detected. Import this repository again to supply
                  one.
                </p>
              )}
              <p className="text-sm text-muted-foreground">
                Static previews serve files directly. To change the build
                method, use Add new project and select this repository.
              </p>
            </>
          )}
        </div>
      )}
    </details>
  );
}

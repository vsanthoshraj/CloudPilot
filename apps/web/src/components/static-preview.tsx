"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { previewRepoFile } from "@/lib/github-oauth";
import { Button } from "./ui/button";

const allowed = new Set(
  "main header footer nav section article aside div p span a h1 h2 h3 h4 h5 h6 ul ol li strong em b i br hr pre code blockquote figure figcaption table thead tbody tr td th button label small style".split(
    " ",
  ),
);

function stylesheetPath(link: Element) {
  const href = link.getAttribute("href")?.trim() ?? "";
  if (
    !/^stylesheet$/i.test(link.getAttribute("rel") ?? "") ||
    link.hasAttribute("disabled")
  )
    return null;
  const path = href.split(/[?#]/)[0].replace(/^(?:\.\/|\/(?!\/))/, "");
  if (
    path.length > 255 ||
    path.includes("..") ||
    !/^(?:[\w.-]+\/)*[\w.-]+\.css$/i.test(path)
  )
    return null;
  return path;
}

export function staticDocument(
  html: string,
  styles = new Map<string, string>(),
) {
  // A template keeps source elements inert while we rebuild a display-only subset.
  const source = document.createElement("template");
  source.innerHTML = html;
  const output = document.createElement("template");
  const included = new Set<string>();
  function copy(parent: Node, target: Node, depth: number) {
    if (depth > 64) return;
    for (const node of Array.from(parent.childNodes)) {
      if (node.nodeType === Node.TEXT_NODE) {
        target.appendChild(document.createTextNode(node.textContent ?? ""));
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        const el = node as Element;
        if (el.localName === "link") {
          const path = stylesheetPath(el) ?? "";
          const css = styles.get(path);
          if (css && !included.has(path)) {
            included.add(path);
            const style = output.content.ownerDocument.createElement("style");
            // CSS is raw text in HTML. Escape markup before serializing srcDoc.
            style.textContent = css.replaceAll("<", "\\3c ");
            style.media = el.getAttribute("media") ?? "all";
            target.appendChild(style);
          }
          continue;
        }
        if (
          el.namespaceURI !== "http://www.w3.org/1999/xhtml" ||
          !allowed.has(el.localName)
        )
          continue;
        const clean = output.content.ownerDocument.createElement(el.localName);
        for (const name of ["class", "id", "style"]) {
          const value = el.getAttribute(name);
          if (value) clean.setAttribute(name, value);
        }
        target.appendChild(clean);
        copy(el, clean, depth + 1);
      }
    }
  }
  copy(source.content, output.content, 0);
  return `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><body>${output.innerHTML}</body>`;
}

export function StaticPreview({
  orgId,
  repository,
  sha,
}: {
  orgId: string;
  repository: string;
  sha: string;
}) {
  const [open, setOpen] = useState(false);
  const [owner, repo] = repository.split("/");
  const file = useQuery({
    queryKey: ["static-preview", orgId, repository, sha, open],
    queryFn: async () => {
      async function read(path: string) {
        const file = await previewRepoFile(orgId, owner, repo, sha, path);
        if (file.ref !== sha || file.path !== path)
          throw new Error("Unexpected repository snapshot");
        return file.content;
      }
      const html = await read("index.html");
      const source = document.createElement("template");
      source.innerHTML = html;
      const paths = new Set(
        Array.from(
          source.content.querySelectorAll("link"),
          stylesheetPath,
        ).filter((path): path is string => Boolean(path)),
      );
      const styles = new Map<string, string>();
      await Promise.allSettled(
        [...paths].slice(0, 4).map(async (path) => {
          styles.set(path, await read(path));
        }),
      );
      return {
        html: staticDocument(html, styles),
        missing: paths.size - styles.size,
      };
    },
    enabled: open,
    retry: false,
    gcTime: 0,
  });
  return (
    <>
      <Button
        variant="outline"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? "Close preview" : "Preview HTML"}
      </Button>
      {open && (
        <div className="order-last w-full min-w-0 space-y-2 border-t pt-3">
          <p className="text-xs text-muted-foreground">
            Static snapshot of index.html · Includes up to four repository
            stylesheets. Scripts, images and external files are disabled.
          </p>
          {file.isPending && <p role="status">Loading index.html…</p>}
          {file.isError && (
            <p role="alert">
              Could not load index.html. Check GitHub access and that this
              commit has a root index.html under 64 KiB.{" "}
              <button className="underline" onClick={() => void file.refetch()}>
                Retry
              </button>
            </p>
          )}
          {file.data && file.data.missing > 0 && (
            <p role="status">
              Some repository stylesheets were unavailable or exceeded the
              preview limit.
            </p>
          )}
          {file.isSuccess && (
            <iframe
              title={`Static HTML at ${sha.slice(0, 12)}`}
              sandbox=""
              referrerPolicy="no-referrer"
              className="h-[55vh] w-full rounded-lg border bg-white"
              srcDoc={file.data.html}
            />
          )}
        </div>
      )}
    </>
  );
}

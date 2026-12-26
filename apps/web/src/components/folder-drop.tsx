import { useRef, useState } from "react";
import { FolderUp } from "lucide-react";
import { Button } from "./ui/button";

export async function publishSite(org: string, csrf: string, body: object) {
  const res = await fetch(`/api/v1/organizations/${org}/projects/sites`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => null);
  if (
    !res.ok ||
    typeof data?.project_id !== "string" ||
    typeof data.preview_url !== "string" ||
    !/^http:\/\/[a-f0-9]{32}\.localhost:\d+\/_open#[\w-]{43}$/.test(
      data.preview_url,
    )
  )
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Could not deploy. Check your site and try again.",
    );
  return {
    project_id: data.project_id as string,
    preview_url: data.preview_url as string,
  };
}
type Entry = { path: string; file: File };
async function walk(entry: FileSystemEntry, result: Entry[], prefix = "") {
  if (entry.name.startsWith(".") || entry.name === "node_modules") return;
  if (entry.isFile) {
    if (result.length >= 200) throw Error("Choose a smaller published folder.");
    const file = await new Promise<File>((resolve, reject) =>
      (entry as FileSystemFileEntry).file(resolve, reject),
    );
    result.push({ path: prefix + entry.name, file });
    return;
  }
  const reader = (entry as FileSystemDirectoryEntry).createReader();
  while (true) {
    const batch = await new Promise<FileSystemEntry[]>((resolve, reject) =>
      reader.readEntries(resolve, reject),
    );
    if (!batch.length) break;
    for (const child of batch)
      await walk(child, result, prefix + entry.name + "/");
  }
}
export function FolderDrop({
  org,
  csrf,
  done,
}: {
  org: string;
  csrf: string;
  done: (id: string, url: string) => void;
}) {
  const folder = useRef<HTMLInputElement>(null),
    single = useRef<HTMLInputElement>(null);
  const [items, setItems] = useState<Entry[]>([]),
    [slug, setSlug] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function choose(get: () => Promise<Entry[]>) {
    setBusy(true);
    setError("");
    setItems([]);
    try {
      const entries = await get();
      const root = entries[0]?.path.split("/")[0] ?? "";
      const files = entries
        .filter(
          ({ path }) =>
            !/(^|\/)(\.|node_modules\/)/i.test(path) &&
            /\.(html|css|m?js|png|jpe?g|webp|svg|gif|ico|woff2?|avif)$/i.test(
              path,
            ),
        )
        .map(({ path, file }) => ({
          file,
          path: path.includes("/") ? path.slice(root.length + 1) : "index.html",
        }));
      if (!files.some((f) => f.path === "index.html"))
        throw Error(
          "Choose a folder containing index.html or a single HTML file.",
        );
      if (
        files.length > 200 ||
        files.reduce((sum, x) => sum + x.file.size, 0) > 2097152
      )
        throw Error("Choose up to 200 files totaling 2 MiB or less.");
      setSlug(
        root
          .toLowerCase()
          .replace(/\.html$/, "")
          .replace(/[^a-z0-9]+/g, "-")
          .slice(0, 63)
          .replace(/^-|-$|^$/g, "") || "site",
      );
      setItems(files);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not read folder.");
    } finally {
      setBusy(false);
    }
  }
  async function deploy() {
    setBusy(true);
    setError("");
    try {
      const files: Record<string, string> = {};
      for (const { file, path } of items) {
        const bytes = new Uint8Array(await file.arrayBuffer());
        let data = "";
        for (let i = 0; i < bytes.length; i += 8192)
          data += String.fromCharCode(...bytes.subarray(i, i + 8192));
        files[path] = btoa(data);
      }
      const site = await publishSite(org, csrf, { slug, files });
      setItems([]);
      done(site.project_id, site.preview_url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <section
      className="rounded-2xl border border-dashed border-neutral-500 bg-card px-4 py-9 text-center"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        if (busy) return;
        const entry = e.dataTransfer.items[0]?.webkitGetAsEntry();
        const count = e.dataTransfer.items.length;
        void choose(async () => {
          if (
            count !== 1 ||
            !entry ||
            (!entry.isDirectory && !/\.html$/i.test(entry.name))
          )
            throw Error("Drop one folder or one HTML file.");
          const results: Entry[] = [];
          await walk(entry, results);
          return results;
        });
      }}
    >
      <FolderUp className="mx-auto mb-3 text-primary" />
      <h2 className="font-semibold">Drag and drop your site here</h2>
      <p className="mt-2 text-sm text-muted-foreground">
        Use a published folder with index.html or a single HTML file.
      </p>
      {[0, 1].map((i) => (
        <input
          hidden
          key={i}
          type="file"
          ref={i ? single : folder}
          aria-label={i ? "HTML file" : "Site folder"}
          {...(i ? { accept: ".html" } : { webkitdirectory: "" })}
          onChange={(e) => {
            const entries = Array.from(e.target.files ?? [], (file) => ({
              path: file.webkitRelativePath || file.name,
              file,
            }));
            e.target.value = "";
            if (entries.length) void choose(async () => entries);
          }}
        />
      ))}
      <div className="mt-3 flex flex-wrap justify-center gap-4 text-sm text-primary">
        <button disabled={busy} onClick={() => folder.current?.click()}>
          Choose folder
        </button>
        <button disabled={busy} onClick={() => single.current?.click()}>
          Browse HTML file
        </button>
      </div>
      {items.length > 0 && (
        <form
          className="mt-5 space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void deploy();
          }}
        >
          <p className="text-sm">
            {items.length} static files · Private local preview for 15 minutes
          </p>
          <input
            required
            aria-label="Project name"
            className="field max-w-full"
            pattern="[a-z0-9][a-z0-9\-]*"
            maxLength={63}
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
          />{" "}
          <Button disabled={busy}>Deploy preview</Button>
        </form>
      )}
      {busy && <p role="status">Preparing site...</p>}
      {error && (
        <p role="alert" className="mt-3 text-bad">
          {error}
        </p>
      )}
    </section>
  );
}

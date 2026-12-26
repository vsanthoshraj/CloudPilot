export function downloadText(filename: string, content: string) {
  // Chromium appends .txt to extensionless text/plain downloads.
  const type =
    filename === "Dockerfile"
      ? "application/octet-stream"
      : "text/plain;charset=utf-8";
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

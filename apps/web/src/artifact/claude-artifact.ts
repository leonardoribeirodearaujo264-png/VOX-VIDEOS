/**
 * Vox running as a Claude artifact (the `VOX_ARTIFACT=1` build).
 *
 * The artifact sandbox blocks what a normal web page would do for downloads and for the ffmpeg CDN, and offers the
 * same things through `window.claude.use(...)` capabilities instead. This module adapts the editor once at startup,
 * so the rest of the code keeps its ordinary browser paths.
 */

interface DownloadsCapability {
  save(request: { filename: string; data: Blob }): Promise<{ status: "saved" | "delivered" }>;
}

interface ClaudeHost {
  use(name: string): Promise<unknown>;
}

function claudeHost(): ClaudeHost | undefined {
  return (window as unknown as { claude?: ClaudeHost }).claude;
}

export function isClaudeArtifact(): boolean {
  return import.meta.env.VITE_VOX_ARTIFACT === "1";
}

let downloads: Promise<DownloadsCapability | null> | undefined;

function downloadsCapability(): Promise<DownloadsCapability | null> {
  downloads ??= (async () => {
    const host = claudeHost();
    if (!host) return null;
    try {
      return ((await host.use("downloads")) as DownloadsCapability | null) ?? null;
    } catch {
      return null;
    }
  })();
  return downloads;
}

/** What the viewer is told when a save does not go through. */
function reportDownloadFailure(filename: string, error: unknown): void {
  const code = error && typeof error === "object" && "code" in error ? String((error as { code: unknown }).code) : "";
  if (code === "declined") return; // the viewer said no: nothing to report
  console.error(`[vox] could not save ${filename}`, error);
  window.dispatchEvent(new CustomEvent("vox:download-failed", { detail: { filename, code } }));
}

/**
 * Every "download a file" in the editor (exports, stems, captions, LUTs...) clicks an `<a download href="blob:...">`.
 * The sandbox ignores that, so such clicks are handed to the `downloads` capability, which asks the viewer to confirm.
 */
function routeAnchorDownloadsToClaude(): void {
  const originalClick = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function click(this: HTMLAnchorElement): void {
    const filename = this.download;
    const href = this.href;
    if (!filename || !(href.startsWith("blob:") || href.startsWith("data:"))) {
      originalClick.call(this);
      return;
    }
    // Read the file now: callers revoke the blob URL soon after the click.
    const data = fetch(href).then((response) => response.blob());
    void (async () => {
      try {
        const capability = await downloadsCapability();
        if (!capability) throw Object.assign(new Error("Downloads are not available here"), { code: "unavailable" });
        await capability.save({ filename, data: await data });
      } catch (error) {
        reportDownloadFailure(filename, error);
      }
    })();
  };
}

export function installClaudeArtifactHost(): void {
  if (!isClaudeArtifact()) return;
  // The build copies the ffmpeg core beside the app (scripts/build-artifact.mjs): the CDN is outside the sandbox.
  (globalThis as { __VOX_FFMPEG_BASE_URL?: string }).__VOX_FFMPEG_BASE_URL = new URL("ffmpeg/", document.baseURI).href;
  routeAnchorDownloadsToClaude();
}

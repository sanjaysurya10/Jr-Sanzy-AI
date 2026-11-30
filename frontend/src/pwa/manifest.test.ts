import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

const PUBLIC_DIR = path.resolve(__dirname, "../../public");

interface ManifestIcon {
  src: string;
  sizes: string;
  type: string;
  purpose?: string;
}

interface Manifest {
  id: string;
  name: string;
  short_name: string;
  start_url: string;
  scope: string;
  display: string;
  background_color: string;
  theme_color: string;
  icons: ManifestIcon[];
}

function readManifest(): Manifest {
  return JSON.parse(
    readFileSync(path.join(PUBLIC_DIR, "manifest.webmanifest"), "utf-8"),
  ) as Manifest;
}

function readPngSize(relativePath: string): {
  width: number;
  height: number;
  isPng: boolean;
} {
  const data = readFileSync(path.join(PUBLIC_DIR, relativePath));
  return {
    isPng: data
      .subarray(0, 8)
      .equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])),
    width: data.readUInt32BE(16),
    height: data.readUInt32BE(20),
  };
}

describe("web app manifest (PRD 7.4)", () => {
  it("is named Jr Sanzy and opens standalone at the root", () => {
    const manifest = readManifest();

    expect(manifest.name).toBe("Jr Sanzy");
    expect(manifest.short_name).toBe("Jr Sanzy");
    expect(manifest.start_url).toBe("/");
    expect(manifest.scope).toBe("/");
    expect(manifest.display).toBe("standalone");
  });

  it("sets background and theme colours as hex values", () => {
    const manifest = readManifest();

    expect(manifest.background_color).toMatch(/^#[0-9a-f]{6}$/i);
    expect(manifest.theme_color).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it("has 192 and 512 pixel icons plus a maskable one", () => {
    const { icons } = readManifest();

    const anyPurpose = icons.filter(
      (icon) => (icon.purpose ?? "any") === "any",
    );
    expect(anyPurpose.map((icon) => icon.sizes).sort()).toEqual([
      "192x192",
      "512x512",
    ]);
    expect(icons.filter((icon) => icon.purpose === "maskable")).toHaveLength(1);
  });

  it("points every icon at a real PNG of the declared size", () => {
    for (const icon of readManifest().icons) {
      const [width, height] = icon.sizes.split("x").map(Number);
      const actual = readPngSize(icon.src);

      expect(icon.type).toBe("image/png");
      expect(actual, icon.src).toEqual({ isPng: true, width, height });
    }
  });

  it("ships the 180 pixel apple-touch-icon that iOS uses on the Home Screen", () => {
    expect(readPngSize("icons/apple-touch-icon.png")).toEqual({
      isPng: true,
      width: 180,
      height: 180,
    });
  });

  it("has an offline page that says the app is offline", () => {
    const html = readFileSync(path.join(PUBLIC_DIR, "offline.html"), "utf-8");

    expect(html).toContain("You're offline");
    expect(html).toContain('name="viewport"');
  });
});

/** The public site's address and pages, for metadata and sitemap.xml (DESIGN.md §10). */
import { INDUSTRY_SLUGS, ROLE_SLUGS } from "./copy/common";

export const SITE_ORIGIN = "https://iodriven.tech";

export const PUBLIC_PATHS: string[] = [
  "/",
  "/industries",
  ...INDUSTRY_SLUGS.map((s) => `/industries/${s}`),
  "/try",
  "/how-it-works",
  "/hardware",
  "/deployment",
  ...ROLE_SLUGS.map((s) => `/for/${s}`),
  "/photo-credits",
  "/privacy",
];

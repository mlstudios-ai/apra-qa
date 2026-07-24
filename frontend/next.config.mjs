/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static export → S3, served via CloudFront (CLAUDE.md §5). No SSR, no server runtime.
  output: "export",
  // No Next image optimization server; images are inlined/static.
  images: { unoptimized: true },
  // Trailing slashes make S3/CloudFront routing for a static export predictable.
  trailingSlash: true,
  reactStrictMode: true,
};

export default nextConfig;

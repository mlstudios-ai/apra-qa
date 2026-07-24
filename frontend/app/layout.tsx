import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "APRA-QA",
  description:
    "Grounded answers on Australian APRA prudential standards — cited to the source, or an explicit refusal. Not legal or compliance advice.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#fbfcfd" },
    { media: "(prefers-color-scheme: dark)", color: "#13171e" },
  ],
  width: "device-width",
  initialScale: 1,
};

// Apply the saved theme before first paint so there's no flash. Reads localStorage;
// falls back to the OS preference (handled by CSS when data-theme is absent).
const THEME_INIT = `(function(){try{var t=localStorage.getItem('apraqa-theme');if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t);}catch(e){}})();`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}

import { WorkspaceProvider } from "./workspace-state";
import "./globals.css";
import "./font-workspace.css";
import "./browse.css";
import "./presets.css";

export const metadata = {
  title: "Yadam — Asset library",
  description: "Browse and preserve your local creative assets.",
  icons: { icon: "data:," },
};

export default function RootLayout({ children }) {
  return <html lang="en"><body><WorkspaceProvider>{children}</WorkspaceProvider></body></html>;
}

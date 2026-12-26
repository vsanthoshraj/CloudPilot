import type { ReactNode } from "react";
import Link from "next/link";
import {
  Layers,
  Users,
  UserRound,
  Activity,
  Trash2,
  GitBranch,
} from "lucide-react";
import { Brand } from "./brand";
import "./workspace.css";

const sections = [
  ["/projects", "Projects", Layers],
  ["/local", "Local branches", GitBranch],
  ["/operations", "Activity", Activity],
  ["/workspaces", "Team settings", Users],
  ["/trash", "Trash", Trash2],
  ["/account", "Account", UserRound],
] as const;

export function WorkspaceShell({
  section,
  children,
}: {
  section: (typeof sections)[number][1];
  children: ReactNode;
}) {
  return (
    <div className="workspace dark">
      <aside>
        <Brand />
        <nav aria-label="Workspace navigation">
          {sections.map(([href, title, Icon]) => (
            <Link
              key={href}
              href={href}
              aria-current={section === title ? "page" : undefined}
            >
              <Icon />
              {title}
            </Link>
          ))}
        </nav>
      </aside>
      <main>
        <h1 className="mb-7 text-2xl font-semibold tracking-tight">
          {section}
        </h1>
        <div className="space-y-5">{children}</div>
      </main>
    </div>
  );
}

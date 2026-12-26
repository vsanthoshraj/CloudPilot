import { WorkspaceShell } from "@/components/workspace-shell";
import { WorkspaceManager } from "@/components/workspace-manager";
export const metadata = {
  title: "Team settings | CloudPilot",
  robots: { index: false },
};
export default function Page() {
  return (
    <WorkspaceShell section="Team settings">
      <WorkspaceManager />
    </WorkspaceShell>
  );
}

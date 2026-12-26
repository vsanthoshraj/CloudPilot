import { WorkspaceShell } from "@/components/workspace-shell";
import { ProjectsManager } from "@/components/projects-manager";
export const metadata = {
  title: "Projects | CloudPilot",
  robots: { index: false },
};
export default function Page() {
  return (
    <WorkspaceShell section="Projects">
      <ProjectsManager />
    </WorkspaceShell>
  );
}

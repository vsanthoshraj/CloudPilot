import { WorkspaceShell } from "@/components/workspace-shell";
import { ProjectsManager } from "@/components/projects-manager";
export const metadata = {
  title: "Trash | CloudPilot",
  robots: { index: false },
};
export default function Page() {
  return (
    <WorkspaceShell section="Trash">
      <ProjectsManager trash />
    </WorkspaceShell>
  );
}

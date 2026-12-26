import { WorkspaceShell } from "@/components/workspace-shell";
import { OperationsPanel } from "@/components/operations-panel";
export const metadata = {
  title: "Activity | CloudPilot",
  robots: { index: false },
};
export default function Page() {
  return (
    <WorkspaceShell section="Activity">
      <OperationsPanel />
    </WorkspaceShell>
  );
}

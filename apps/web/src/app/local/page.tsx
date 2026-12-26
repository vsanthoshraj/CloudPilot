import { WorkspaceShell } from "@/components/workspace-shell";
import { BranchReport } from "@/components/branch-report";
export const metadata = {
  title: "Local branches | CloudPilot",
  robots: { index: false },
};
export default function Page() {
  return (
    <WorkspaceShell section="Local branches">
      <BranchReport />
    </WorkspaceShell>
  );
}

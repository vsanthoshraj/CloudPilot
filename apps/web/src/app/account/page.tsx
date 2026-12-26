import { WorkspaceShell } from "@/components/workspace-shell";
import { AccountPanel } from "@/components/account-panel";

export const metadata = {
  title: "Account | CloudPilot",
  robots: { index: false, follow: false },
};
export default async function AccountPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string }>;
}) {
  const failed = (await searchParams).error === "signin";
  return (
    <WorkspaceShell section="Account">
      <div className="max-w-3xl space-y-6">
        <h2 className="section-title">Sign-in and security</h2>
        {failed && (
          <p
            role="alert"
            className="rounded-xl border border-bad/30 bg-bad/5 p-4 text-sm text-bad"
          >
            Google sign-in could not be completed. Start again with the intended
            account.
          </p>
        )}
        <AccountPanel />
      </div>
    </WorkspaceShell>
  );
}

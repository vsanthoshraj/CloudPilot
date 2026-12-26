import Link from "next/link";
import { Header } from "@/components/brand";
export default function Docs() {
  return (
    <>
      <Header />
      <main className="mx-auto max-w-3xl px-6 py-16">
        <div className="eyebrow">Documentation</div>
        <h1 className="my-5 text-4xl font-semibold tracking-tight">
          Explore CloudPilot locally
        </h1>
        <p>
          Sign in from{" "}
          <Link className="text-primary underline" href="/account">
            Account
          </Link>
          , then open{" "}
          <Link className="text-primary underline" href="/projects">
            Projects
          </Link>
          . Choose Add new project to connect GitHub or drop a folder with an
          index.html file for a local static preview.
        </p>
        <h2 className="mb-3 mt-10 text-2xl font-semibold">
          Test changes on develop
        </h2>
        <p>
          Use the local preview to test a commit and submit it for review. For
          configured projects, Open private site loads the latest develop commit
          for ten minutes. Reopen it from Projects after expiry or to see a
          newer commit.
        </p>
        <p className="mt-4">
          A rehearsal simulates a deployment. Downloading a Dockerfile saves a
          build recipe. Neither action publishes your site. Production
          publishing requires a separate release workflow after review and merge
          into main.
        </p>
        <h2 className="mb-3 mt-10 text-2xl font-semibold">
          Tour the read-only demo
        </h2>
        <ol className="list-decimal space-y-3 pl-5">
          <li>
            Open the{" "}
            <Link className="text-primary underline" href="/dashboard">
              dashboard
            </Link>{" "}
            and choose a sample workspace.
          </li>
          <li>
            Use Ctrl or ⌘ + K to search sections and projects. Select a project
            to filter the release history.
          </li>
          <li>
            Open a deployment for commit details. Switch between 7 and 30 days
            to compare activity.
          </li>
        </ol>
        <h2 className="mb-3 mt-10 text-2xl font-semibold">
          Check the local stack
        </h2>
        <p>
          Service health shows live checks every 30 seconds. If a check fails,
          run <code>docker compose ps</code> in the project root. Inspect the
          API and migration logs with{" "}
          <code>docker compose logs api migrate</code>.
        </p>
        <p className="mt-6">
          The FastAPI service exposes <code>/health</code>, <code>/ready</code>{" "}
          and interactive OpenAPI documentation at <code>/docs</code> on the API
          port (8100 by default).
        </p>
        <h2 id="accounts" className="mb-3 mt-10 text-2xl font-semibold">
          Account setup
        </h2>
        <p>
          The{" "}
          <Link className="text-primary underline" href="/account">
            account page
          </Link>{" "}
          is separate from the demo workspace. Sign-in is available only when an
          administrator configures a Google Web client. The setup steps and
          callback address are in <code>docs/security/authentication.md</code>.
        </p>
        <p className="mt-4">
          You can update your display name, sign out, revoke other sessions or
          link another Google identity. Linking and disconnection require a
          sign-in within the last five minutes.
        </p>
        <Link
          href="/api/ready"
          className="mt-6 inline-block text-primary underline"
        >
          View live readiness JSON
        </Link>
      </main>
    </>
  );
}

import { currentUser } from "@clerk/nextjs/server";
import { EmptyState } from "../../components/states/empty-state";

export default async function DashboardPage() {
  const user = await currentUser();
  const firstName = user?.firstName?.trim() || user?.username || "there";

  return (
    <>
      <header className="dashboard-page-heading">
        <p className="dashboard-page-heading__eyebrow">Overview</p>
        <h1>Welcome, {firstName}.</h1>
      </header>
      <EmptyState
        title="Your workspace starts here."
        description="Your team’s next conversation is waiting to take shape."
        illustration={{
          src: "/artwork/characters/mascot-hovering.png",
          width: 1263,
          height: 1246,
        }}
      />
    </>
  );
}

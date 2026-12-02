import { EmptyState } from "../../components/states/empty-state";

export function DashboardPlaceholder({
  description,
  title,
}: {
  description: string;
  title: string;
}) {
  return (
    <>
      <header className="dashboard-page-heading">
        <p className="dashboard-page-heading__eyebrow">Workspace</p>
        <h1>{title}</h1>
      </header>
      <EmptyState
        title="Coming soon"
        description={description}
        illustration={{
          src: "/artwork/characters/mascot-hovering.png",
          width: 1263,
          height: 1246,
        }}
      />
    </>
  );
}

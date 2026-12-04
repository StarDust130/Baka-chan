import type { ReactNode } from "react";
import { EmptyState } from "../../components/states/empty-state";

type DashboardPlaceholderProps = {
  action?: ReactNode;
  description: string;
  illustration?: { src: string; width: number; height: number };
  title: string;
};

export function DashboardPlaceholder({
  action,
  description,
  illustration = {
    src: "/artwork/characters/mascot-hovering.png",
    width: 1263,
    height: 1246,
  },
  title,
}: DashboardPlaceholderProps) {
  return (
    <div className="dashboard-content dashboard-placeholder">
      <header className="dashboard-page-heading">
        <h1>{title}</h1>
      </header>
      <EmptyState
        action={action}
        title="Coming soon"
        description={description}
        illustration={illustration}
      />
    </div>
  );
}

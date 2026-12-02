import type { ReactNode } from "react";
import { EmptyState } from "../../components/states/empty-state";

type DashboardPlaceholderProps = {
  action?: ReactNode;
  description: string;
  eyebrow?: string;
  illustration?: { src: string; width: number; height: number };
  title: string;
};

export function DashboardPlaceholder({
  action,
  description,
  eyebrow = "Workspace",
  illustration = {
    src: "/artwork/characters/mascot-hovering.png",
    width: 1263,
    height: 1246,
  },
  title,
}: DashboardPlaceholderProps) {
  return (
    <>
      <header className="dashboard-page-heading">
        <p className="dashboard-page-heading__eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
      </header>
      <EmptyState
        action={action}
        title="Coming soon"
        description={description}
        illustration={illustration}
      />
    </>
  );
}

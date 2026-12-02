import { LoadingState } from "../../components/states/loading-state";

export default function DashboardLoading() {
  return (
    <section
      className="dashboard-skeleton"
      aria-busy="true"
      aria-label="Loading your workspace"
    >
      <LoadingState label="Loading your workspace" />
    </section>
  );
}

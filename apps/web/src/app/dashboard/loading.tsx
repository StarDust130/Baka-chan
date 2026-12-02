import { LoadingState, Skeleton } from "../../components/states/loading-state";

export default function DashboardLoading() {
  return (
    <section
      className="dashboard-skeleton"
      aria-busy="true"
      aria-label="Loading your workspace"
    >
      <LoadingState compact label="Loading your workspace" />
      <div className="dashboard-skeleton__heading" aria-hidden="true">
        <Skeleton width="116px" height="12px" />
        <Skeleton width="min(320px, 78vw)" height="42px" />
      </div>
      <div className="dashboard-skeleton__empty" aria-hidden="true">
        <Skeleton
          width="clamp(112px, 17vw, 148px)"
          height="clamp(112px, 17vw, 148px)"
        />
        <div className="dashboard-skeleton__copy">
          <Skeleton width="min(280px, 70vw)" height="24px" />
          <Skeleton width="min(360px, 76vw)" height="16px" />
        </div>
      </div>
    </section>
  );
}

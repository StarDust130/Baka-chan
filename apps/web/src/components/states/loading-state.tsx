import { AnimatedMascot } from "../artwork/animated-mascot";
import { AmbientScene } from "../artwork/ambient-scene";

export function LoadingState({
  label = "Loading",
  compact = false,
}: {
  label?: string;
  compact?: boolean;
}) {
  return (
    <div
      className={`loading-state${compact ? " loading-state--compact" : ""}`}
      role="status"
    >
      <AmbientScene className="loading-state__scene">
        <AnimatedMascot className="loading-state__mascot" />
        <span className="loading-state__pixel loading-state__pixel--one" />
        <span className="loading-state__pixel loading-state__pixel--two" />
        <span className="loading-state__pixel loading-state__pixel--three" />
      </AmbientScene>
      <span>{label}</span>
    </div>
  );
}

export function Skeleton({
  className = "",
  height = "1rem",
  width = "100%",
}: {
  className?: string;
  height?: string;
  width?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={`skeleton${className ? ` ${className}` : ""}`}
      style={{ height, width }}
    />
  );
}

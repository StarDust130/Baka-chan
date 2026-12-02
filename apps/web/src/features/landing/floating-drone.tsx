import { heroAssets } from "../../components/artwork/hero-assets";
import { SceneAsset } from "../../components/artwork/scene-asset";

type FloatingDroneProps = {
  className?: string;
};

export function FloatingDrone({ className }: FloatingDroneProps) {
  const asset = heroAssets.drone;

  return (
    <div className={`floating-drone${className ? ` ${className}` : ""}`}>
      <span className="floating-drone__signal">
        <svg viewBox="0 0 48 40" aria-hidden="true" focusable="false">
          <path d="M11 33a20 20 0 0 1 0-26M19 29a11 11 0 0 1 0-18M27 26a4.5 4.5 0 0 1 0-10" />
        </svg>
      </span>
      <span className="floating-drone__hover">
        <SceneAsset
          src={asset.src}
          width={asset.width}
          height={asset.height}
          sizes={asset.sizes}
          className="floating-drone__sprite"
        />
      </span>
      <span className="floating-drone__spark floating-drone__spark--one" />
      <span className="floating-drone__spark floating-drone__spark--two" />
    </div>
  );
}

import { heroAssets } from "./hero-assets";
import { SceneAsset } from "./scene-asset";

type AnimatedMascotProps = {
  className?: string;
};

export function AnimatedMascot({ className }: AnimatedMascotProps) {
  return (
    <div className={`animated-mascot${className ? ` ${className}` : ""}`}>
      <span className="animated-mascot__shadow" />
      <span className="animated-mascot__hover">
        <span className="animated-mascot__pose animated-mascot__pose--idle">
          <SceneAsset
            src={heroAssets.mascot.src}
            width={heroAssets.mascot.width}
            height={heroAssets.mascot.height}
            sizes={heroAssets.mascot.sizes}
            priority
          />
        </span>
        <span className="animated-mascot__pose animated-mascot__pose--react">
          <SceneAsset
            src={heroAssets.mascotReact.src}
            width={heroAssets.mascotReact.width}
            height={heroAssets.mascotReact.height}
            sizes={heroAssets.mascotReact.sizes}
          />
        </span>
        <span className="animated-mascot__dash">
          <span className="animated-mascot__pose animated-mascot__pose--run">
            <SceneAsset
              src={heroAssets.mascotRun.src}
              width={heroAssets.mascotRun.width}
              height={heroAssets.mascotRun.height}
              sizes={heroAssets.mascotRun.sizes}
            />
          </span>
          <span className="animated-mascot__dash-mark" />
        </span>
      </span>
      <span className="animated-mascot__spark animated-mascot__spark--one" />
      <span className="animated-mascot__spark animated-mascot__spark--two" />
      <span className="animated-mascot__spark animated-mascot__spark--three" />
    </div>
  );
}

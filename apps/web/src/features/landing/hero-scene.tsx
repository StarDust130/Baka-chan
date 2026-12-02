import { AmbientScene } from "../../components/artwork/ambient-scene";
import { AnimatedMascot } from "../../components/artwork/animated-mascot";
import { DecorativeParticles } from "./decorative-particles";
import { FloatingDrone } from "./floating-drone";
import { heroAssets } from "../../components/artwork/hero-assets";
import { PixelCloud } from "./pixel-cloud";
import { PixelCrystal } from "./pixel-crystal";
import { PixelSun } from "./pixel-sun";
import { SceneAsset } from "../../components/artwork/scene-asset";

export function HeroScene() {
  return (
    <AmbientScene className="hero-scene">
      <span className="hero-scene__grid" />
      <span className="hero-scene__horizon" />

      <PixelSun className="hero-scene__sun" />
      <PixelCloud className="hero-scene__cloud hero-scene__cloud--one" />
      <PixelCloud className="hero-scene__cloud hero-scene__cloud--two" />
      <DecorativeParticles />

      <span className="hero-scene__bridge">
        <span className="hero-scene__bridge-line" />
        <span className="hero-scene__bridge-node hero-scene__bridge-node--one" />
        <span className="hero-scene__bridge-node hero-scene__bridge-node--two" />
        <span className="hero-scene__bridge-pulse" />
      </span>

      <div className="hero-scene__building hero-scene__building--left">
        <SceneAsset
          src={heroAssets.leftBuilding.src}
          width={heroAssets.leftBuilding.width}
          height={heroAssets.leftBuilding.height}
          sizes={heroAssets.leftBuilding.sizes}
          className="hero-scene__building-image"
          priority
        />
        <span className="hero-scene__light hero-scene__light--left-antenna" />
        <span className="hero-scene__light hero-scene__light--left-roof" />
        <span className="hero-scene__light hero-scene__light--left-door" />
      </div>

      <div className="hero-scene__building hero-scene__building--right">
        <SceneAsset
          src={heroAssets.rightBuilding.src}
          width={heroAssets.rightBuilding.width}
          height={heroAssets.rightBuilding.height}
          sizes={heroAssets.rightBuilding.sizes}
          className="hero-scene__building-image"
          priority
        />
        <span className="hero-scene__light hero-scene__light--right-antenna" />
        <span className="hero-scene__light hero-scene__light--right-dish" />
        <span className="hero-scene__light hero-scene__light--right-door" />
      </div>

      <div className="hero-scene__platform">
        <span className="hero-scene__platform-float">
          <SceneAsset
            src={heroAssets.platform.src}
            width={heroAssets.platform.width}
            height={heroAssets.platform.height}
            sizes={heroAssets.platform.sizes}
            className="hero-scene__platform-image"
          />
          <span className="hero-scene__platform-light hero-scene__platform-light--one" />
          <span className="hero-scene__platform-light hero-scene__platform-light--two" />
          <span className="hero-scene__platform-spark" />
        </span>
        <PixelCrystal className="hero-scene__crystal hero-scene__crystal--platform" />
        <AnimatedMascot className="hero-scene__mascot" />
      </div>

      <FloatingDrone className="hero-scene__drone" />

      <PixelCrystal className="hero-scene__crystal hero-scene__crystal--right" />
      <PixelCrystal className="hero-scene__crystal hero-scene__crystal--left" />

      <span className="hero-scene__signal">
        <span className="hero-scene__signal-bar hero-scene__signal-bar--one" />
        <span className="hero-scene__signal-bar hero-scene__signal-bar--two" />
        <span className="hero-scene__signal-bar hero-scene__signal-bar--three" />
      </span>

      <span className="hero-scene__relay">
        <span className="hero-scene__relay-tier hero-scene__relay-tier--one" />
        <span className="hero-scene__relay-tier hero-scene__relay-tier--two" />
        <span className="hero-scene__relay-tier hero-scene__relay-tier--three" />
        <span className="hero-scene__relay-light" />
      </span>
    </AmbientScene>
  );
}

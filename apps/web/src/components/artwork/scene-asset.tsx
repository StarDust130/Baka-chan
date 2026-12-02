import Image from "next/image";

type SceneAssetProps = {
  src: string;
  width: number;
  height: number;
  sizes: string;
  className?: string;
  priority?: boolean;
};

export function SceneAsset({
  src,
  width,
  height,
  sizes,
  className,
  priority = false,
}: SceneAssetProps) {
  return (
    <span className={`scene-asset${className ? ` ${className}` : ""}`}>
      <Image
        className="scene-asset__image"
        src={src}
        alt=""
        width={width}
        height={height}
        sizes={sizes}
        priority={priority}
      />
    </span>
  );
}

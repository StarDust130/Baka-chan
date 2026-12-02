type PixelCrystalProps = {
  className?: string;
};

export function PixelCrystal({ className }: PixelCrystalProps) {
  return (
    <span className={`pixel-crystal${className ? ` ${className}` : ""}`}>
      <svg viewBox="0 0 20 24" aria-hidden="true" focusable="false">
        <path
          fill="currentColor"
          d="M8 0h4v2H8zM7 2h6v2H7zM6 4h8v2H6zM5 6h10v2H5zM4 8h12v8H4zM5 16h10v2H5zM6 18h8v2H6zM7 20h6v2H7zM9 22h2v2H9z"
        />
        <path
          className="pixel-crystal__facet"
          d="M9 4h2v4h3v4H9v5H7v-5H6V8h3z"
        />
      </svg>
      <span className="pixel-crystal__spark" />
    </span>
  );
}

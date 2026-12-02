type PixelCloudProps = {
  className?: string;
};

export function PixelCloud({ className }: PixelCloudProps) {
  return (
    <span className={`pixel-cloud${className ? ` ${className}` : ""}`}>
      <svg viewBox="0 0 72 22" aria-hidden="true" focusable="false">
        <path
          fill="currentColor"
          d="M14 4h18v2H14zM26 2h20v2H26zM46 4h12v2H46zM8 6h6v2H8zM18 6h40v2H18zM52 6h12v2H52zM4 8h10v2H4zM20 8h34v2H20zM50 8h18v2H50zM12 10h52v2H12zM20 12h38v2H20zM28 14h24v2H28z"
        />
      </svg>
    </span>
  );
}

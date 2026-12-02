type PixelSunProps = {
  className?: string;
};

export function PixelSun({ className }: PixelSunProps) {
  return (
    <span className={`pixel-sun${className ? ` ${className}` : ""}`}>
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path
          fill="currentColor"
          d="M8 0h8v1H8zM6 1h12v1H6zM4 2h16v1H4zM3 3h18v1H3zM2 4h20v2H2zM1 6h22v4H1zM2 10h20v4H2zM3 14h18v2H3zM4 16h16v1H4zM6 17h12v1H6zM8 18h8v1H8zM0 9h1v1H0zM23 12h1v1h-1zM4 1h1v1H4zM19 0h1v1h-1zM3 21h1v1H3zM20 22h1v1h-1z"
        />
      </svg>
    </span>
  );
}

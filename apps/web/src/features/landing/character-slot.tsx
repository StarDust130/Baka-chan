import type { ReactNode } from "react";

type CharacterSlotProps = {
  children?: ReactNode;
  className?: string;
  variant?: "small" | "default" | "large";
};

export function CharacterSlot({
  children,
  className,
  variant = "default",
}: CharacterSlotProps) {
  return (
    <span
      className={`character-slot character-slot--${variant}${
        className ? ` ${className}` : ""
      }`}
      data-character-slot="empty"
      aria-hidden="true"
    >
      {children}
    </span>
  );
}

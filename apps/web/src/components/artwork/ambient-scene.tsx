"use client";

import { useEffect, useRef, type ReactNode } from "react";

type AmbientSceneProps = {
  children: ReactNode;
  className?: string;
};

export function AmbientScene({ children, className }: AmbientSceneProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;

    if (!("IntersectionObserver" in window)) {
      node.dataset.active = "true";
      return;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        node.dataset.active = entry.isIntersecting ? "true" : "false";
      },
      { rootMargin: "80px 0px", threshold: 0.05 },
    );

    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={ref}
      className={`ambient-scene${className ? ` ${className}` : ""}`}
      data-active="false"
      aria-hidden="true"
    >
      {children}
    </div>
  );
}

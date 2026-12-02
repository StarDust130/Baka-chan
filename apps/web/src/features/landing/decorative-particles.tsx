import type { CSSProperties } from "react";

type Particle = {
  kind: "star" | "data";
  left: string;
  top: string;
  size: string;
  delay: string;
  duration: string;
  driftX?: string;
  driftY?: string;
};

type ParticleStyle = CSSProperties & {
  "--particle-delay": string;
  "--particle-duration": string;
  "--drift-x": string;
  "--drift-y": string;
};

const particles: Particle[] = [
  {
    kind: "star",
    left: "6%",
    top: "25%",
    size: "3px",
    delay: "-2s",
    duration: "7s",
  },
  {
    kind: "star",
    left: "14%",
    top: "48%",
    size: "2px",
    delay: "-5s",
    duration: "9s",
  },
  {
    kind: "star",
    left: "23%",
    top: "16%",
    size: "3px",
    delay: "-1s",
    duration: "8s",
  },
  {
    kind: "star",
    left: "78%",
    top: "14%",
    size: "2px",
    delay: "-6s",
    duration: "10s",
  },
  {
    kind: "star",
    left: "88%",
    top: "38%",
    size: "3px",
    delay: "-3s",
    duration: "7s",
  },
  {
    kind: "star",
    left: "95%",
    top: "62%",
    size: "2px",
    delay: "-7s",
    duration: "9s",
  },
  {
    kind: "data",
    left: "33%",
    top: "73%",
    size: "4px",
    delay: "-1s",
    duration: "8s",
    driftX: "36px",
    driftY: "-24px",
  },
  {
    kind: "data",
    left: "42%",
    top: "82%",
    size: "3px",
    delay: "-5s",
    duration: "10s",
    driftX: "-24px",
    driftY: "-38px",
  },
  {
    kind: "data",
    left: "55%",
    top: "70%",
    size: "3px",
    delay: "-3s",
    duration: "9s",
    driftX: "30px",
    driftY: "-18px",
  },
  {
    kind: "data",
    left: "64%",
    top: "80%",
    size: "4px",
    delay: "-7s",
    duration: "11s",
    driftX: "-34px",
    driftY: "-28px",
  },
  {
    kind: "data",
    left: "72%",
    top: "68%",
    size: "2px",
    delay: "-2s",
    duration: "8s",
    driftX: "22px",
    driftY: "30px",
  },
];

export function DecorativeParticles({ className }: { className?: string }) {
  return (
    <span
      className={`decorative-particles${className ? ` ${className}` : ""}`}
    >
      {particles.map((particle, index) => (
        <span
          key={`${particle.kind}-${index}`}
          className={`decorative-particles__item decorative-particles__item--${particle.kind}`}
          style={
            {
              left: particle.left,
              top: particle.top,
              width: particle.size,
              height: particle.size,
              "--particle-delay": particle.delay,
              "--particle-duration": particle.duration,
              "--drift-x": particle.driftX ?? "0px",
              "--drift-y": particle.driftY ?? "0px",
            } as ParticleStyle
          }
        />
      ))}
    </span>
  );
}

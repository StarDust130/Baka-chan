"use client";

import { useState } from "react";
import Image from "next/image";
import { Pause, Play } from "lucide-react";

export function VoiceTerminal() {
  const [paused, setPaused] = useState(false);
  return (
    <div className="bm-terminal-art">
      <picture>
        <source media="(prefers-reduced-motion: reduce)" srcSet="/artwork/marketing/voice-terminal.png" />
        <Image
          src={`/artwork/marketing/voice-terminal.${paused ? "png" : "gif"}`}
          width={408}
          height={240}
          sizes="(max-width: 700px) 75vw, 360px"
          alt=""
          unoptimized
          draggable={false}
        />
      </picture>
      <button
        className="bm-motion-button"
        type="button"
        onClick={() => setPaused((value) => !value)}
        aria-label={paused ? "Play illustration animation" : "Pause illustration animation"}
      >
        {paused ? <Play size={14} aria-hidden="true" /> : <Pause size={14} aria-hidden="true" />}
      </button>
    </div>
  );
}

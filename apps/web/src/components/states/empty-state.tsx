import type { ReactNode } from "react";
import Image from "next/image";

type EmptyStateProps = {
  action?: ReactNode;
  description: string;
  illustration: { src: string; width: number; height: number };
  title: string;
};

export function EmptyState({
  action,
  description,
  illustration,
  title,
}: EmptyStateProps) {
  return (
    <section className="empty-state" aria-label={title}>
      <div className="empty-state__art" aria-hidden="true">
        <Image
        className="empty-state__illustration"
        src={illustration.src}
        alt=""
        width={illustration.width}
        height={illustration.height}
        />
      </div>
      <div className="empty-state__copy">
        <h2>{title}</h2>
        <p>{description}</p>
        {action ? <div className="empty-state__action">{action}</div> : null}
      </div>
    </section>
  );
}

import Image from "next/image";

type ComingSoonProps = {
  eyebrow: string;
  title: string;
  description: string;
  features: readonly string[];
  artwork: {
    src: string;
    staticSrc?: string;
    width: number;
    height: number;
    scene: "phone" | "messaging" | "conversations" | "analytics";
  };
};

export function ComingSoon({
  eyebrow,
  title,
  description,
  features,
  artwork,
}: ComingSoonProps) {
  const isAnimated = artwork.src.endsWith(".gif");

  return (
    <div className="dashboard-content dashboard-coming-soon">
      <div className="dashboard-coming-soon__inner">
        <section
          className="dashboard-coming-soon__hero"
          aria-labelledby="dashboard-coming-soon-title"
        >
          <div className="dashboard-coming-soon__copy">
            <p className="dashboard-coming-soon__eyebrow">{eyebrow}</p>
            <span className="dashboard-coming-soon__status">
              <span aria-hidden="true" />
              Coming soon
            </span>
            <h1 id="dashboard-coming-soon-title">{title}</h1>
            <p className="dashboard-coming-soon__description">{description}</p>
          </div>

          <div
            className={`dashboard-coming-soon__scene dashboard-coming-soon__scene--${artwork.scene}`}
            aria-hidden="true"
          >
            <picture className="dashboard-coming-soon__artwork">
              {artwork.staticSrc && (
                <source
                  srcSet={artwork.staticSrc}
                  media="(prefers-reduced-motion: reduce)"
                />
              )}
              <Image
                src={artwork.src}
                alt=""
                width={artwork.width}
                height={artwork.height}
                className="dashboard-coming-soon__artwork-image"
                unoptimized={isAnimated}
                loading="eager"
              />
            </picture>
          </div>
        </section>

        <section
          className="dashboard-coming-soon__planned"
          aria-labelledby="dashboard-coming-soon-planned"
        >
          <h2 id="dashboard-coming-soon-planned">Planned capabilities</h2>
          <ul>
            {features.map((feature) => (
              <li key={feature}>{feature}</li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}

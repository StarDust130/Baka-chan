import { currentUser } from "@clerk/nextjs/server";
import Image from "next/image";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { TemplateCard } from "../../features/dashboard/template-card";

const steps = [
  {
    title: "Create your first voice agent",
    description:
      "Start with a clear goal for the conversations it will handle.",
  },
  {
    title: "Give it instructions and knowledge",
    description: "Shape how it responds and what it knows about your business.",
  },
  {
    title: "Test and publish",
    description: "Review its experience before sharing it with your team.",
  },
];

const templates: {
  title: string;
  description: string;
  artwork: {
    name: string;
    width: number;
    height: number;
  };
}[] = [
  {
    title: "Customer support",
    description: "Answer common questions and guide customers to next steps.",
    artwork: { name: "customer-support", width: 160, height: 155 },
  },
  {
    title: "Sales discovery",
    description: "Discover what prospects need through a natural conversation.",
    artwork: { name: "sales-discovery", width: 160, height: 148 },
  },
  {
    title: "Lead qualification",
    description: "Capture needs and useful context from each new enquiry.",
    artwork: { name: "lead-qualification", width: 160, height: 128 },
  },
  {
    title: "Appointment assistant",
    description: "Help callers find a time that works for everyone.",
    artwork: { name: "appointment-assistant", width: 156, height: 160 },
  },
  {
    title: "Business FAQ",
    description: "Give clear answers about your products and services.",
    artwork: { name: "business-faq", width: 160, height: 92 },
  },
  {
    title: "Start from scratch",
    description: "Shape a voice experience around your own use case.",
    artwork: { name: "start-from-scratch", width: 160, height: 158 },
  },
];

function DashboardArtwork({
  name,
  width,
  height,
  className,
}: {
  name: string;
  width: number;
  height: number;
  className: string;
}) {
  return (
    <picture className={className}>
      <source
        srcSet={`/static/${name}.png`}
        media="(prefers-reduced-motion: reduce)"
      />
      <Image
        src={`/gif/dashboard-gif/${name}.gif`}
        alt=""
        aria-hidden="true"
        className={`${className}__image`}
        width={width}
        height={height}
        unoptimized
      />
    </picture>
  );
}

export default async function DashboardPage() {
  const user = await currentUser();
  const firstName = user?.firstName?.trim();

  return (
    <div className="dashboard-content dashboard-home">
      <header className="dashboard-home__welcome">
        <h1>{firstName ? `Welcome back, ${firstName}.` : "Welcome back."}</h1>
        <p>Build a voice experience your team can rely on.</p>
      </header>

      <section
        className="dashboard-home__section dashboard-home__getting-started"
        aria-labelledby="getting-started-title"
      >
        <div className="dashboard-home__section-heading">
          <div>
            <h2 id="getting-started-title">Get started</h2>
            <p>Your first agent is just a few steps away.</p>
          </div>
          <Link
            className="dashboard-home__create-link"
            href="/dashboard/agents/new"
          >
            Create agent
            <ArrowUpRight aria-hidden="true" size={15} />
          </Link>
        </div>
        <ol className="dashboard-home__steps">
          {steps.map((step, index) => (
            <li className="dashboard-home__step" key={step.title}>
              <span className="dashboard-home__step-marker" aria-hidden="true">
                {index + 1}
              </span>
              <div className="dashboard-home__step-copy">
                <h3>{step.title}</h3>
                <p>{step.description}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section
        className="dashboard-home__section"
        aria-labelledby="templates-title"
      >
        <div className="dashboard-home__section-heading">
          <div>
            <h2 id="templates-title">Explore agent templates</h2>
            <p>Choose a starting point that fits your next idea.</p>
          </div>
          <span
            className="dashboard-home__coming-soon"
            id="templates-coming-soon"
          >
            Template selection coming soon
          </span>
        </div>
        <div className="dashboard-template-grid">
          {templates.map((template) => (
            <TemplateCard
              key={template.title}
              title={template.title}
              description={template.description}
            >
              <DashboardArtwork
                className="dashboard-template__art"
                name={template.artwork.name}
                width={template.artwork.width}
                height={template.artwork.height}
              />
            </TemplateCard>
          ))}
        </div>
      </section>

      <section className="dashboard-demo" aria-labelledby="aangan-demo-title">
        <DashboardArtwork
          className="dashboard-demo__art"
          name="aangan-loan-assistant"
          width={160}
          height={144}
        />
        <div className="dashboard-demo__copy">
          <p className="dashboard-demo__eyebrow">Official demo</p>
          <h2 id="aangan-demo-title">Aangan Loan Assistant</h2>
          <p>Preview the assistant; live voice is not connected yet.</p>
        </div>
        <Link className="dashboard-demo__link" href="/demo/loan-agent">
          Try demo
          <ArrowUpRight aria-hidden="true" size={16} />
        </Link>
      </section>
    </div>
  );
}

import { currentUser } from "@clerk/nextjs/server";
import Image from "next/image";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

const steps = [
  {
    number: "01",
    title: "Create your first voice agent",
    description: "Choose a starting point for your assistant.",
  },
  {
    number: "02",
    title: "Add instructions and knowledge",
    description: "Shape how it responds and what it knows.",
  },
  {
    number: "03",
    title: "Test and publish",
    description: "Review the experience before sharing it.",
  },
];

const templates = [
  {
    title: "Customer support",
    description: "Help customers find answers and next steps.",
    image: "/artwork/characters/mascot-waving.png",
    width: 1254,
    height: 1254,
  },
  {
    title: "Sales discovery",
    description: "Understand a prospect's needs through conversation.",
    image: "/artwork/characters/mascot-confident.png",
    width: 1313,
    height: 1198,
  },
  {
    title: "Lead qualification",
    description: "Collect useful context from new enquiries.",
    image: "/artwork/characters/courier-drone.png",
    width: 1536,
    height: 1024,
  },
  {
    title: "Appointment assistant",
    description: "Help callers find a time that works for them.",
    image: "/artwork/characters/drone-cute.png",
    width: 1536,
    height: 1024,
  },
  {
    title: "Business FAQ",
    description: "Answer common questions about your business.",
    image: "/artwork/objects/knowledge-core.png",
    width: 1536,
    height: 1024,
  },
  {
    title: "Start from scratch",
    description: "Sketch out a new idea for your own assistant.",
    image: "/artwork/platforms/landing-platform.png",
    width: 1448,
    height: 1086,
  },
];

export default async function DashboardPage() {
  const user = await currentUser();
  const firstName = user?.firstName?.trim();

  return (
    <div className="dashboard-content dashboard-home">
      <header className="dashboard-home__welcome">
        <h1>{firstName ? `Welcome back, ${firstName}` : "Welcome back"}</h1>
        <p>Build a voice experience for your team, one step at a time.</p>
      </header>

      <section
        className="dashboard-home__section dashboard-home__getting-started"
        aria-labelledby="getting-started-title"
      >
        <div className="dashboard-home__section-heading">
          <div>
            <h2 id="getting-started-title">Get started</h2>
            <p>A simple path from idea to your first voice agent.</p>
          </div>
        </div>
        <ol className="dashboard-home__steps">
          {steps.map((step, index) => (
            <li className="dashboard-home__step" key={step.number}>
              <span className="dashboard-home__step-number" aria-hidden="true">
                {step.number}
              </span>
              <div className="dashboard-home__step-copy">
                <h3>{step.title}</h3>
                <p>{step.description}</p>
              </div>
              {index === 0 && (
                <Link
                  className="dashboard-home__create-link"
                  href="/dashboard/agents/new"
                >
                  Create agent
                  <ArrowUpRight aria-hidden="true" size={15} />
                </Link>
              )}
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
            <h2 id="templates-title">Agent templates</h2>
            <p>Explore a few ways to get started. Template selection is coming soon.</p>
          </div>
        </div>
        <div className="dashboard-template-grid">
          {templates.map((template) => (
            <article className="dashboard-template" key={template.title}>
              <div className="dashboard-template__art">
                <Image
                  src={template.image}
                  alt=""
                  width={template.width}
                  height={template.height}
                  sizes="48px"
                />
              </div>
              <div className="dashboard-template__copy">
                <h3>{template.title}</h3>
                <p>{template.description}</p>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section
        className="dashboard-demo"
        aria-labelledby="aangan-demo-title"
      >
        <div className="dashboard-demo__art">
          <Image
            src="/artwork/characters/mascot-red-scarf.png"
            alt=""
            width={1287}
            height={1222}
            sizes="56px"
          />
        </div>
        <div className="dashboard-demo__copy">
          <p className="dashboard-demo__eyebrow">Official demo</p>
          <h2 id="aangan-demo-title">Aangan Loan Assistant</h2>
          <p>
            Explore the public preview. Live voice is not connected yet.
          </p>
        </div>
        <Link className="dashboard-demo__link" href="/demo/aangan">
          Try demo
          <ArrowUpRight aria-hidden="true" size={16} />
        </Link>
      </section>
    </div>
  );
}

import { AmbientScene } from "../../components/artwork/ambient-scene";
import { CharacterSlot } from "./character-slot";
import { Reveal } from "./reveal";

const steps = [
  {
    label: "Create",
    title: "Define the agent.",
    copy: "Set its purpose, instructions and voice. Give it a clear point of view before it says a word.",
    scene: "create",
  },
  {
    label: "Teach",
    title: "Give it your knowledge.",
    copy: "Add documents, business context and approved tools so every answer is grounded in your world.",
    scene: "teach",
  },
  {
    label: "Deploy",
    title: "Put it in front of people.",
    copy: "Test the conversation, publish a version and share it with the people who need it.",
    scene: "deploy",
  },
];

function CreateScene() {
  return (
    <div className="step-scene step-scene--create">
      <span className="create-frame" />
      <span className="create-bar create-bar--one" />
      <span className="create-bar create-bar--two" />
      <span className="create-bar create-bar--three" />
      <span className="create-block" />
      <CharacterSlot className="step-scene__slot" variant="small" />
    </div>
  );
}

function TeachScene() {
  return (
    <div className="step-scene step-scene--teach">
      <span className="teach-sheet teach-sheet--one" />
      <span className="teach-sheet teach-sheet--two" />
      <span className="teach-sheet teach-sheet--three" />
      <span className="teach-rail" />
      <span className="teach-block" />
      <CharacterSlot className="step-scene__slot" variant="small" />
    </div>
  );
}

function DeployScene() {
  return (
    <div className="step-scene step-scene--deploy">
      <span className="deploy-gate" />
      <span className="deploy-gate deploy-gate--inner" />
      <span className="deploy-path" />
      <span className="deploy-block" />
      <CharacterSlot className="step-scene__slot" variant="small" />
    </div>
  );
}

function StepScene({ scene }: { scene: string }) {
  if (scene === "create") return <CreateScene />;
  if (scene === "teach") return <TeachScene />;
  return <DeployScene />;
}

export function HowItWorks() {
  return (
    <section
      className="section process"
      id="how-it-works"
      aria-labelledby="process-title"
    >
      <div className="shell">
        <Reveal>
          <header className="section-intro">
            <div>
              <p className="eyebrow">
                <span className="eyebrow__mark" aria-hidden="true" />
                How it works
              </p>
              <h2 id="process-title">From an idea to a conversation.</h2>
            </div>
            <p className="section-intro__copy">
              One system carries an agent from a blank page to a live
              conversation. Define, teach and release, without rebuilding the
              foundation each time.
            </p>
          </header>
        </Reveal>

        <ol className="process__list">
          {steps.map((step, index) => (
            <li className="process__step" key={step.label}>
              <Reveal delay={index * 70}>
                <div className="process__top">
                  <span className="process__dot" aria-hidden="true" />
                  <span className="process__label">{step.label}</span>
                </div>

                <AmbientScene className="process__scene">
                  <StepScene scene={step.scene} />
                </AmbientScene>

                <h3>{step.title}</h3>
                <p>{step.copy}</p>
              </Reveal>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

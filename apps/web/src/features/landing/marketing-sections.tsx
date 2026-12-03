import type { ReactNode } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  ArrowRight, ArrowUpRight, AudioLines, BookOpen, Check,
  ChevronDown, FileText, Globe, Headphones, MessageSquare,
  Phone, Settings2, ShieldCheck, Workflow,
} from "lucide-react";
import { VoiceTerminal } from "./voice-terminal";

const steps = [
  { number: "01", icon: Settings2, title: "Create your agent", description: "Choose a purpose, voice and instructions that fit your business.", visual: "configure" },
  { number: "02", icon: BookOpen, title: "Add your knowledge", description: "Give your agent approved documents and business context to work with.", visual: "knowledge" },
  { number: "03", icon: AudioLines, title: "Test and publish", description: "Try conversations, refine your agent and publish a version when ready.", visual: "publish" },
] as const;

const faqs = [
  { q: "What is Baka-chan?", a: "Baka-chan is a workspace for creating, testing and managing AI voice agents. You can define how an agent behaves, give it business knowledge and review saved conversations." },
  { q: "Can I try a voice agent without creating an account?", a: "Yes. Open the Aangan Loan Assistant browser demo to try a voice conversation. Availability depends on the demo's current limits and provider connection." },
  { q: "Which languages does the demo support?", a: "The Aangan demo is designed for Hindi and English conversations, including mixed-language speech. Transcription and response quality can vary with audio conditions." },
  { q: "Can I use my own business knowledge?", a: "The agent workspace includes instructions and a knowledge base. Add approved business material and test the agent before publishing." },
  { q: "Are conversations recorded?", a: "Signed-in calls can save conversation history, transcripts and recordings, subject to recording disclosure, permissions and availability. Public demo access is separate. See the privacy policy for details." },
  { q: "Can I connect a phone number?", a: "Phone-number deployment and additional channels are planned capabilities. The browser voice demo is the current way to try the realtime experience." },
];

function SectionHeading({ eyebrow, title, description, id }: { eyebrow: string; title: string; description: string; id: string }) {
  return <header className="bm-section-heading">
    <div><p className="bm-kicker">{eyebrow}</p><h2 id={id}>{title}</h2></div>
    <p className="bm-section-description">{description}</p>
  </header>;
}

function FeatureCard({ icon, title, description, children, className = "" }: { icon: ReactNode; title: string; description: string; children: ReactNode; className?: string }) {
  return <article className={`bm-feature ${className}`}>
    <div className="bm-feature-copy"><span className="bm-icon">{icon}</span><h3>{title}</h3><p>{description}</p></div>
    <div className="bm-feature-visual" aria-hidden="true">{children}</div>
  </article>;
}

function DemoSection() {
  return <section className="bm-section bm-demo" id="platform" aria-labelledby="bm-demo-title"><div className="shell">
    <SectionHeading eyebrow="Experience it" title="Meet your first voice agent." description="Aangan shows how a conversation can move from a simple greeting to a useful, structured next step." id="bm-demo-title" />
    <div className="bm-demo-console">
      <div className="bm-console-bar"><div className="bm-console-identity"><span className="bm-icon"><Headphones size={20} /></span><div><strong>Aangan Loan Assistant</strong><small>Loan guidance · Reference agent</small></div></div><span className="bm-tag"><i /> Browser demo</span></div>
      <div className="bm-demo-grid">
        <div className="bm-demo-call">
          <VoiceTerminal />
          <h3>Hear the difference.</h3>
          <p>Talk to an AI loan assistant in Hindi or English, right from your browser.</p>
          <Link href="/demo/loan-agent" className="btn bm-primary"><AudioLines aria-hidden="true" /> Start a conversation <ArrowUpRight aria-hidden="true" /></Link>
          <small>No phone setup required</small>
        </div>
        <div className="bm-transcript">
          <div className="bm-mini-heading"><span><MessageSquare size={15} aria-hidden="true" /> Conversation</span><span className="bm-muted-label">Illustrative example</span></div>
          <div className="bm-message"><span className="bm-speaker bm-speaker--agent">A</span><div><small>Agent</small><p>Hello! I’m calling from Aangan Capital. Is this a good time to talk?</p></div></div>
          <div className="bm-message bm-message--user"><span className="bm-speaker">Y</span><div><small>Caller</small><p>Yes, I’d like to know more about the loan.</p></div></div>
          <div className="bm-message"><span className="bm-speaker bm-speaker--agent">A</span><div><small>Agent</small><p>Of course. May I ask a few questions to understand your requirements?</p></div></div>
          <div className="bm-result"><Check size={17} aria-hidden="true" /><div><strong>Interest captured</strong><small>Example outcome · Qualification can continue</small></div></div>
          <p className="bm-example-note">Example dialogue, not a live transcript or a customer record.</p>
        </div>
      </div>
      <div className="bm-console-footer"><span><Globe size={16} /> Hindi & English</span><span><AudioLines size={16} /> Realtime voice</span><span><Workflow size={16} /> Structured outcomes</span></div>
    </div>
  </div></section>;
}

function Capabilities() {
  return <section className="bm-section" id="capabilities" aria-labelledby="bm-cap-title"><div className="shell">
    <SectionHeading eyebrow="The platform" title="Everything around the conversation." description="From agent instructions to conversation review, keep the important parts of your voice workflow together." id="bm-cap-title" />
    <div className="bm-bento">
      <FeatureCard className="bm-feature--wide" icon={<AudioLines size={20} />} title="Voice that listens." description="Realtime speech-to-speech interactions, with natural turn-taking and interruption handling.">
        <div className="bm-wave-art"><div className="bm-wave-orb"><AudioLines size={35} strokeWidth={1.4} /></div><div className="bm-wave-bars">{Array.from({length: 29}, (_, i) => <i key={i} style={{ height: `${12 + Math.round(Math.sin(i * 1.7) ** 2 * (42 - Math.abs(i - 14)))}px` }} />)}</div><span>Voice session</span></div>
      </FeatureCard>
      <FeatureCard icon={<BookOpen size={20} />} title="Answers with context." description="Use business instructions and approved knowledge to guide each agent.">
        <div className="bm-doc-stack">{["Business context", "Product knowledge", "Agent instructions"].map((name) => <div key={name}><FileText size={16}/><span>{name}</span><Check size={15}/></div>)}</div>
      </FeatureCard>
      <FeatureCard icon={<FileText size={20} />} title="Review every saved call." description="Inspect recordings, transcripts and conversation outcomes when available.">
        <div className="bm-log-art"><div className="bm-mini-heading"><span><Headphones size={15}/> Recording</span><span className="bm-muted-label">Example</span></div><div className="bm-mini-wave">{Array.from({length: 38}, (_,i) => <i key={i} style={{height: `${8 + (i * 13 % 29)}px`}} />)}</div><div className="bm-mini-log"><span><MessageSquare size={14}/> Transcript</span><span><Check size={14}/> Outcome</span></div></div>
      </FeatureCard>
      <FeatureCard className="bm-feature--wide" icon={<Workflow size={20} />} title="More than an answer." description="Collect validated information and support approved actions such as callback requests or handoffs.">
        <div className="bm-flow"><span><MessageSquare size={20}/>Conversation</span><ArrowRight size={17}/><span><ShieldCheck size={20}/>Validation</span><ArrowRight size={17}/><span><Workflow size={20}/>Next step</span></div>
      </FeatureCard>
    </div>
    <div className="bm-section-link"><Link href="/dashboard/agents" className="text-link">Explore the workspace <ArrowUpRight aria-hidden="true" /></Link></div>
  </div></section>;
}

function StepVisual({ kind }: { kind: typeof steps[number]["visual"] }) {
  if (kind === "configure") return <div className="bm-step-visual bm-step-config" aria-hidden="true"><div className="bm-ui-mock"><div><span className="bm-small-dot"/> Agent configuration</div><span>Voice</span><b>Choose a voice <ChevronDown size={13}/></b><span>Instructions</span><i/><i/><i/></div><Image src="/artwork/characters/mascot-red-scarf.png" width={1287} height={1222} sizes="100px" alt="" /></div>;
  if (kind === "knowledge") return <div className="bm-step-visual" aria-hidden="true"><div className="bm-doc-stack">{["Instructions", "Knowledge base", "Business rules"].map(name => <div key={name}><FileText size={18}/><span>{name}</span><Check size={15}/></div>)}</div></div>;
  return <div className="bm-step-visual bm-step-publish" aria-hidden="true"><div className="bm-publish-orb"><AudioLines size={38} strokeWidth={1.5}/></div><span className="bm-publish-status"><Check size={14}/> Ready to test</span></div>;
}

function WorkflowSection() {
  return <section className="bm-section" id="how-it-works" aria-labelledby="bm-workflow-title"><div className="shell">
    <SectionHeading eyebrow="How it works" title="From an idea to a conversation." description="Create an agent, teach it what matters, and test it with the people who will use it." id="bm-workflow-title" />
    <ol className="bm-steps">{steps.map(({number, icon: Icon, title, description, visual}) => <li className="bm-step" key={number}><div className="bm-step-top"><span className="bm-step-number">{number}</span><Icon size={18} aria-hidden="true"/></div><StepVisual kind={visual}/><h3>{title}</h3><p>{description}</p></li>)}</ol>
    <div className="bm-section-link"><Link className="btn" href="/sign-up">Create your agent <ArrowUpRight aria-hidden="true" /></Link></div>
  </div></section>;
}

function Roadmap() {
  return <section className="bm-section bm-roadmap" aria-labelledby="bm-roadmap-title"><div className="shell"><div className="bm-roadmap-inner"><div><p className="bm-kicker">What’s next</p><h2 id="bm-roadmap-title">A voice workspace that keeps growing.</h2><p>We’re building beyond the browser demo. These capabilities are planned, not available today.</p></div><div className="bm-roadmap-list">{[{icon:Phone,title:"Phone numbers",copy:"Connect voice agents to telephone channels."},{icon:MessageSquare,title:"Messaging",copy:"Extend agents to more communication channels."},{icon:Workflow,title:"Advanced analytics",copy:"Compare performance and usage across agents."}].map(({icon:Icon,title,copy}) => <div className="bm-roadmap-item" key={title}><span className="bm-icon"><Icon size={19}/></span><div><h3>{title}</h3><p>{copy}</p></div><span className="bm-muted-label">Planned</span></div>)}</div></div></div></section>;
}

function Faq() {
  return <section className="bm-section" id="faq" aria-labelledby="bm-faq-title"><div className="shell bm-faq"><div><p className="bm-kicker">FAQ</p><h2 id="bm-faq-title">Good questions.</h2><p>Everything you need to know before your first conversation.</p><Link href="/demo/loan-agent" className="text-link">Try the demo <ArrowUpRight aria-hidden="true"/></Link></div><div className="bm-faq-list">{faqs.map(({q,a}) => <details key={q}><summary>{q}<ChevronDown size={17} aria-hidden="true"/></summary><p>{a}</p></details>)}</div></div></section>;
}

function Closing() {
  return <section className="bm-closing" aria-labelledby="bm-closing-title"><div className="shell"><div className="bm-closing-inner"><div><p className="bm-kicker">Get started</p><h2 id="bm-closing-title">Your next conversation starts here<span>.</span></h2><p>Build your own voice agent, or try the reference agent first.</p><div className="bm-closing-actions"><Link className="btn bm-primary" href="/sign-up">Start building <ArrowUpRight aria-hidden="true"/></Link><Link className="btn btn--ghost" href="/demo/loan-agent">Try live demo <ArrowUpRight aria-hidden="true"/></Link></div></div><Image src="/artwork/characters/mascot-red-scarf.png" alt="" width={1287} height={1222} sizes="(max-width: 700px) 140px, 250px" /></div></div></section>;
}

export function MarketingSections() {
  return <><div className="bm-capability-strip"><div className="shell"><span><AudioLines size={17}/> Realtime voice</span><span><Globe size={17}/> Hindi & English demo</span><span><BookOpen size={17}/> Business knowledge</span><span><FileText size={17}/> Conversation history</span></div></div><DemoSection/><Capabilities/><WorkflowSection/><Roadmap/><Faq/><Closing/></>;
}

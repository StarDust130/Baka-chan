import { PlaygroundEntry } from "./playground";

export default function Page() {
  return (
    <>
      <header>
        <p className="eyebrow">BAKA-CHAN / DEVELOPMENT</p>
        <h1>API Playground</h1>
        <p>Test organizations, agents, and published knowledge.</p>
      </header>
      <PlaygroundEntry
        publishableKey={process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY}
        apiBase={
          process.env.NEXT_PUBLIC_BAKA_API_URL ?? "http://127.0.0.1:8000"
        }
      />
    </>
  );
}

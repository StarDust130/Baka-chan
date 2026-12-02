import { ComingSoon } from "../../../features/dashboard/coming-soon";

export default function ConversationsPage() {
  return (
    <ComingSoon
      eyebrow="Monitor"
      title="Conversation logs"
      description="Review what happened in each agent conversation, from the transcript to the information collected and its final outcome."
      features={[
        "Browse history by agent, channel and date",
        "Read transcripts and conversation events",
        "Inspect collected information",
        "Review outcomes and handoffs",
      ]}
      artwork={{
        src: "/gif/dashboard-gif/customer-support.gif",
        staticSrc: "/static/customer-support.png",
        width: 160,
        height: 155,
        scene: "conversations",
      }}
    />
  );
}

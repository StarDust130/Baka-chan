import { ComingSoon } from "../../../features/dashboard/coming-soon";

export default function MessagingPage() {
  return (
    <ComingSoon
      eyebrow="Deploy"
      title="Messaging"
      description="Bring supported text channels into one place. WhatsApp, Telegram, SMS, Signal, iMessage and web chat depend on each platform's API access and permissions."
      features={[
        "Connect channels when provider APIs allow",
        "Route inbound chats to an agent",
        "Send and receive messages on supported channels",
        "Review delivery status and conversation history",
      ]}
      artwork={{
        src: "/gif/dashboard-gif/business-faq.gif",
        staticSrc: "/static/business-faq.png",
        width: 160,
        height: 92,
        scene: "messaging",
      }}
    />
  );
}

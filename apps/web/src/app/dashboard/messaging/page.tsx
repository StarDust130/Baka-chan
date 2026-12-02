import { DashboardPlaceholder } from "../../../features/dashboard/dashboard-placeholder";

export default function MessagingPage() {
  return (
    <DashboardPlaceholder
      eyebrow="Deploy"
      title="Messaging"
      description="WhatsApp, SMS and text-based AI agent integrations will be available here. Messaging is not connected yet."
      illustration={{
        src: "/artwork/characters/courier-drone.png",
        width: 1536,
        height: 1024,
      }}
    />
  );
}

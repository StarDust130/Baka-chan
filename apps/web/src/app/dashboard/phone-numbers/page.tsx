import { ComingSoon } from "../../../features/dashboard/coming-soon";

export default function PhoneNumbersPage() {
  return (
    <ComingSoon
      eyebrow="Deploy"
      title="Phone numbers"
      description="Connect supported business numbers, assign voice agents and review call activity. Available call features depend on provider integration and account access."
      features={[
        "Connect provider-supported business numbers",
        "Assign agents to inbound call routing",
        "Enable authorized outbound calls",
        "Review call status and conversation outcomes",
      ]}
      artwork={{
        src: "/artwork/buildings/communications-tower.png",
        width: 1254,
        height: 1254,
        scene: "phone",
      }}
    />
  );
}

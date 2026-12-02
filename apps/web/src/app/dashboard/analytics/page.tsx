import { ComingSoon } from "../../../features/dashboard/coming-soon";

export default function AnalyticsPage() {
  return (
    <ComingSoon
      eyebrow="Monitor"
      title="Analytics"
      description="A focused view of conversation activity, response quality and operating costs, using recorded usage rather than estimates."
      features={[
        "Monitor conversation volume over time",
        "Track response latency and completion rates",
        "Review actual usage and costs",
        "Compare trends by agent and channel",
      ]}
      artwork={{
        src: "/gif/dashboard-gif/lead-qualification.gif",
        staticSrc: "/static/lead-qualification.png",
        width: 160,
        height: 128,
        scene: "analytics",
      }}
    />
  );
}

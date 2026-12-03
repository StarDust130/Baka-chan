import type { Metadata } from "next";
import { AnalyticsDashboard } from "../../../features/dashboard/analytics/analytics-dashboard";
import "../../../features/dashboard/analytics/analytics.css";

export const metadata: Metadata = {
  title: "Analytics",
  description: "Understand the performance of your voice agents.",
};

export default function AnalyticsPage() {
  return <AnalyticsDashboard apiBase={process.env.NEXT_PUBLIC_BAKA_API_URL ?? "http://127.0.0.1:8000"} />;
}

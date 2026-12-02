import Link from "next/link";
import { DashboardPlaceholder } from "../../../features/dashboard/dashboard-placeholder";

export default function LiveDemoPage() {
  return (
    <DashboardPlaceholder
      title="Live demo"
      description="The official Aangan Loan Agent will be featured here. Voice is not connected yet; you can view the current public preview."
      illustration={{
        src: "/artwork/characters/mascot-red-scarf.png",
        width: 1287,
        height: 1222,
      }}
      action={
        <Link className="btn btn--ghost" href="/demo/loan-agent">
          View public preview
        </Link>
      }
    />
  );
}

import type { Metadata } from "next";
import { Suspense } from "react";
import { ConversationLogs } from "../../../features/dashboard/conversations/conversation-logs";
import "../../../features/dashboard/conversations/conversation-logs.css";

export const metadata: Metadata = {
  title: "Conversation logs",
  description: "Review voice calls, recordings, transcripts and outcomes.",
};

export default function ConversationsPage() {
  return (
    <Suspense>
      <ConversationLogs apiBase={process.env.NEXT_PUBLIC_BAKA_API_URL ?? ""} />
    </Suspense>
  );
}

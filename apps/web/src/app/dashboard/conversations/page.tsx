import type { Metadata } from "next";
import { ConversationLogs } from "../../../features/dashboard/conversations/conversation-logs";
import "../../../features/dashboard/conversations/conversation-logs.css";

export const metadata: Metadata = {
  title: "Conversation logs",
  description: "Review voice calls, recordings, transcripts and outcomes.",
};

export default function ConversationsPage() {
  return (
    <ConversationLogs
      apiBase={process.env.NEXT_PUBLIC_BAKA_API_URL ?? "http://127.0.0.1:8000"}
    />
  );
}

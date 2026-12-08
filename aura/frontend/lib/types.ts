export interface AnalyticsSummary {
  period: string;
  totalConversations: number;
  unresolvedCount: number;
  flaggedCount: number;
  avgSentimentScore: number;
  topIntents: IntentCount[];
  sentimentTrend: SentimentTrend[];
}

export interface AnalyticsDetail {
  period: string;
  totalConversations: number;
  resolvedCount: number;
  escalatedCount: number;
  resolutionRate: number;
  totalMessages: number;
  intentHighConfidenceRate: number;
  storeChats?: number;
  realOnly?: boolean;
  generatedAt: string;
}

export interface IntentCount {
  label: string;
  count: number;
}

interface SentimentTrend {
  date: string;
  positive: number;
  neutral: number;
  negative: number;
}

interface MessageItem {
  messageID: string;
  senderType: string;
  messageText: string;
  timestamp: string;
  intent?: string;
  sentiment?: string;
  confidence?: number;
  audioUrl?: string | null;
}

export interface ConversationDetail {
  conversationID: string;
  status: string;
  startTime: string;
  alertLevel?: string | null;
  alertReason?: string | null;
  handledBy?: string | null;
  messages: MessageItem[];
}

export interface KnowledgeDoc {
  documentID: string;
  title: string;
  category: string;
  filePath: string;
  chunkCount: number;
  uploadedAt: string;
}

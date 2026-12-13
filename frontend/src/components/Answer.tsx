import ReactMarkdown from 'react-markdown'
import type { Message } from '@/lib/chat-history'

export default function Answer({ message: m }: { message: Message }) {
  return <div className="markdown"><ReactMarkdown>{m.content}</ReactMarkdown>{m.isStreaming && <span className="cursor"/>}</div>
}

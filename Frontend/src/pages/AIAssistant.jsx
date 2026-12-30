import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  Send,
  Bot,
  User,
  FileText,
  HelpCircle,
  AlertCircle,
  Database,
  CheckCircle2,
} from 'lucide-react';
import PageHeader from '../components/layout/PageHeader';
import Card, { CardHeader, CardTitle, CardDescription, CardContent } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import Select from '../components/ui/Select';
import aiService from '../services/aiService';
import transportPlanService from '../services/transportPlanService';
import { useToast } from '../context/ToastContext';

const SUGGESTED_QUESTIONS = [
  'Which farms require immediate transportation?',
  'Which trucks have available capacity?',
  'Which warehouses have sufficient capacity?',
  'Give me a summary of critical produce.',
  'Why was the top farm prioritized in the queue?',
];

const REPORT_TYPES = [
  { value: 'daily_logistics', label: 'Daily Logistics Report' },
  { value: 'critical_produce', label: 'Critical Produce Report' },
  { value: 'truck_utilization', label: 'Truck Utilization Report' },
  { value: 'warehouse_capacity', label: 'Warehouse Capacity Report' },
  { value: 'transport_plan_summary', label: 'Transport Plan Summary' },
  { value: 'bottleneck_report', label: 'Logistics Bottleneck Report' },
];

function formatInlineText(text) {
  return text.split(/(\*\*.*?\*\*|`[^`]+`|\*[^*]+\*)/g).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={index} className="font-semibold text-white">{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={index} className="rounded bg-black/30 px-1 py-0.5 font-mono text-emerald-300">{part.slice(1, -1)}</code>;
    }
    if (part.startsWith('*') && part.endsWith('*')) {
      return <em key={index}>{part.slice(1, -1)}</em>;
    }
    return part;
  });
}

function FormattedAssistantMessage({ content }) {
  const blocks = [];
  let paragraphLines = [];
  let listItems = [];
  let listType = null;

  const flushParagraph = () => {
    if (!paragraphLines.length) return;
    blocks.push(
      <p key={blocks.length} className="leading-6">
        {formatInlineText(paragraphLines.join(' '))}
      </p>
    );
    paragraphLines = [];
  };

  const flushList = () => {
    if (!listItems.length) return;
    const List = listType;
    blocks.push(
      <List key={blocks.length} className="list-inside space-y-1.5 pl-1">
        {listItems.map((item, index) => (
          <li key={index} className="leading-6">
            {formatInlineText(item)}
          </li>
        ))}
      </List>
    );
    listItems = [];
    listType = null;
  };

  String(content || '').split(/\r?\n/).forEach((rawLine) => {
    const line = rawLine.trim();
    if (!line) {
      flushParagraph();
      flushList();
      return;
    }

    const heading = /^(#{1,3})\s+(.+)$/.exec(line);
    if (heading) {
      flushParagraph();
      flushList();
      const Heading = `h${heading[1].length + 1}`;
      blocks.push(
        <Heading key={blocks.length} className="pt-1 text-base font-semibold text-white">
          {formatInlineText(heading[2])}
        </Heading>
      );
      return;
    }

    const unorderedItem = /^(?:[-*•])\s+(.+)$/.exec(line);
    const orderedItem = /^\d+[.)]\s+(.+)$/.exec(line);
    const item = unorderedItem || orderedItem;
    if (item) {
      flushParagraph();
      const nextListType = orderedItem ? 'ol' : 'ul';
      if (listType && listType !== nextListType) flushList();
      listType = nextListType;
      listItems.push(item[1]);
      return;
    }

    flushList();
    paragraphLines.push(line);
  });

  flushParagraph();
  flushList();
  return <div className="space-y-2.5">{blocks}</div>;
}

export function AIAssistant() {
  const { error, success } = useToast();
  const [activeTab, setActiveTab] = useState('chat'); // 'chat' | 'explain' | 'reports'
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content:
        'Hello! I am the AgroLogix AI Operations Assistant. Ask me about farm urgency, truck capacity, warehouse storage, or transport plan routing. All answers are grounded in live backend APIs.',
      toolsUsed: [],
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);

  // Explain tab state
  const [plans, setPlans] = useState([]);
  const [selectedPlanId, setSelectedPlanId] = useState('');
  const [explainQuestion, setExplainQuestion] = useState(
    'Explain why the farms were prioritized and how the route and truck were selected.'
  );
  const [explainResult, setExplainResult] = useState(null);

  // Reports tab state
  const [reportType, setReportType] = useState('daily_logistics');
  const [reportResult, setReportResult] = useState(null);

  useEffect(() => {
    transportPlanService
      .getAllTransportPlans()
      .then((data) => setPlans(Array.isArray(data) ? data : []))
      .catch(() => setPlans([]));
  }, []);

  const handleSendChat = async (questionText = input) => {
    const q = questionText.trim();
    if (!q || loading) return;

    const userMsg = { role: 'user', content: q };
    const nextMessages = [...messages, userMsg];
    setMessages(nextMessages);
    setInput('');
    setLoading(true);

    try {
      const historyPayload = nextMessages.slice(-6).map((m) => ({
        role: m.role,
        content: m.content,
      }));
      const res = await aiService.chat({ question: q, history: historyPayload });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          toolsUsed: res.toolsUsed || [],
          groundedContext: res.groundedContext,
          llmStatus: res.llmStatus,
          llmError: res.llmError,
        },
      ]);
    } catch (err) {
      error(err.message || 'Failed to get response from AI Assistant');
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Error: ${err.message || 'Unable to reach AI Assistant service.'}`,
          isError: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleExplain = async () => {
    if (!explainQuestion.trim() || loading) return;
    try {
      setLoading(true);
      const res = await aiService.explainDecision({
        question: explainQuestion,
        planId: selectedPlanId || undefined,
      });
      setExplainResult(res);
    } catch (err) {
      error(err.message || 'Failed to generate explanation');
    } finally {
      setLoading(false);
    }
  };

  const handleGenerateReport = async () => {
    if (loading) return;
    try {
      setLoading(true);
      const res = await aiService.generateReport(reportType);
      setReportResult(res);
      success('Operational report generated');
    } catch (err) {
      error(err.message || 'Failed to generate report');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Logistics Assistant"
        description="Context-aware operational Q&A, optimization decision explanations, and AI-generated logistics reports."
        icon={Sparkles}
      />

      {/* Mode Switcher */}
      <div className="flex flex-wrap gap-2">
        <Button
          variant={activeTab === 'chat' ? 'primary' : 'secondary'}
          size="sm"
          icon={Bot}
          onClick={() => setActiveTab('chat')}
        >
          Conversational Assistant
        </Button>
        <Button
          variant={activeTab === 'explain' ? 'primary' : 'secondary'}
          size="sm"
          icon={HelpCircle}
          onClick={() => setActiveTab('explain')}
        >
          Explain Decisions
        </Button>
        <Button
          variant={activeTab === 'reports' ? 'primary' : 'secondary'}
          size="sm"
          icon={FileText}
          onClick={() => setActiveTab('reports')}
        >
          Operational Reports
        </Button>
      </div>

      {/* TAB 1: CHAT */}
      {activeTab === 'chat' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <Card className="lg:col-span-8 flex flex-col h-[600px]">
            <CardHeader className="border-b border-zinc-900">
              <CardTitle>Logistics Operations Chat</CardTitle>
              <CardDescription>
                Uses allowlisted read-only backend tools; never fabricates entities
              </CardDescription>
            </CardHeader>

            <CardContent className="flex-1 overflow-y-auto space-y-4 py-4">
              {messages.map((msg, idx) => (
                <div
                  key={idx}
                  className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  {msg.role === 'assistant' && (
                    <div className="w-8 h-8 rounded-lg bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center text-emerald-400 shrink-0">
                      <Bot className="w-4 h-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[82%] rounded-xl p-3.5 text-sm ${
                      msg.role === 'user'
                        ? 'bg-emerald-600/20 border border-emerald-500/30 text-white'
                        : msg.isError
                        ? 'bg-red-950/40 border border-red-800 text-red-200'
                        : 'bg-zinc-900/90 border border-zinc-800 text-zinc-200'
                    }`}
                  >
                    {msg.role === 'assistant' ? (
                      <FormattedAssistantMessage content={msg.content} />
                    ) : (
                      <p className="whitespace-pre-wrap leading-6">{msg.content}</p>
                    )}

                    {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                      <div className="mt-2.5 pt-2 border-t border-zinc-800 flex flex-wrap items-center gap-1.5">
                        <span className="text-[10px] font-mono text-zinc-500 uppercase">Tools:</span>
                        {msg.toolsUsed.map((t) => (
                          <Badge key={t} variant="neutral" className="text-[10px]">
                            {t}
                          </Badge>
                        ))}
                      </div>
                    )}

                    {msg.groundedContext && (
                      <details className="mt-2 text-xs text-zinc-400">
                        <summary className="cursor-pointer font-mono text-[11px] text-emerald-400 hover:underline">
                          Inspect Grounded Context JSON
                        </summary>
                        <pre className="mt-2 p-2 rounded bg-black/70 overflow-x-auto max-h-48 text-[11px]">
                          {JSON.stringify(msg.groundedContext, null, 2)}
                        </pre>
                      </details>
                    )}
                  </div>

                  {msg.role === 'user' && (
                    <div className="w-8 h-8 rounded-lg bg-zinc-800 border border-zinc-700 flex items-center justify-center text-zinc-300 shrink-0">
                      <User className="w-4 h-4" />
                    </div>
                  )}
                </div>
              ))}

              {loading && (
                <div className="flex items-center gap-2 text-xs text-zinc-400 font-mono">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
                  Querying authorized logistics APIs & generating response...
                </div>
              )}
            </CardContent>

            <div className="p-4 border-t border-zinc-900 flex gap-2">
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSendChat()}
                placeholder="Ask about critical farms, truck availability, warehouse capacity..."
                className="flex-1 bg-zinc-950 border border-zinc-800 rounded-lg px-3.5 py-2 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
              />
              <Button
                variant="primary"
                icon={Send}
                loading={loading}
                disabled={!input.trim() || loading}
                onClick={() => handleSendChat()}
              >
                Send
              </Button>
            </div>
          </Card>

          <Card className="lg:col-span-4 h-fit">
            <CardHeader>
              <CardTitle>Suggested Questions</CardTitle>
              <CardDescription>Click any prompt to query live system state</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {SUGGESTED_QUESTIONS.map((q) => (
                <button
                  key={q}
                  onClick={() => handleSendChat(q)}
                  disabled={loading}
                  className="w-full text-left p-2.5 rounded-lg bg-zinc-950 hover:bg-zinc-900 border border-zinc-800/80 text-xs text-zinc-300 transition-colors"
                >
                  {q}
                </button>
              ))}
            </CardContent>
          </Card>
        </div>
      )}

      {/* TAB 2: EXPLAIN DECISIONS */}
      {activeTab === 'explain' && (
        <Card>
          <CardHeader>
            <CardTitle>Explain Logistics Engine Decisions</CardTitle>
            <CardDescription>
              Explains Priority Queue ordering, Best-Fit Truck Assignment, Warehouse selection, and Dijkstra routes
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-mono text-zinc-400 mb-1.5">
                  Optional Transport Plan
                </label>
                <select
                  value={selectedPlanId}
                  onChange={(e) => setSelectedPlanId(e.target.value)}
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-2 text-sm text-white"
                >
                  <option value="">All Recent Plans / General Engine State</option>
                  {plans.map((p) => (
                    <option key={p._id} value={p._id}>
                      Plan {p._id.slice(-6)} • {p.status} • {p.totalLoad}kg
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-mono text-zinc-400 mb-1.5">
                  Explanation Question
                </label>
                <input
                  type="text"
                  value={explainQuestion}
                  onChange={(e) => setExplainQuestion(e.target.value)}
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-2 text-sm text-white"
                />
              </div>
            </div>

            <Button variant="primary" icon={HelpCircle} loading={loading} onClick={handleExplain}>
              Explain Decision
            </Button>

            {explainResult && (
              <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-3">
                <div className="flex items-center justify-between">
                  <Badge variant={explainResult.llmStatus === 'ok' ? 'success' : 'warning'}>
                    {explainResult.llmStatus === 'ok' ? 'AI Explanation' : 'Grounded Context Only'}
                  </Badge>
                  <span className="text-xs font-mono text-zinc-500">
                    Tools: {(explainResult.toolsUsed || []).join(', ')}
                  </span>
                </div>
                <p className="text-sm text-zinc-200 whitespace-pre-wrap">{explainResult.explanation}</p>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* TAB 3: OPERATIONAL REPORTS */}
      {activeTab === 'reports' && (
        <Card>
          <CardHeader>
            <CardTitle>AI-Generated Operational Reports</CardTitle>
            <CardDescription>
              Structured summaries grounded in current farms, trucks, warehouses, and transport plans
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="w-72">
                <label className="block text-xs font-mono text-zinc-400 mb-1.5">Report Type</label>
                <select
                  value={reportType}
                  onChange={(e) => setReportType(e.target.value)}
                  className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-3 py-2 text-sm text-white"
                >
                  {REPORT_TYPES.map((rt) => (
                    <option key={rt.value} value={rt.value}>
                      {rt.label}
                    </option>
                  ))}
                </select>
              </div>
              <Button variant="primary" icon={FileText} loading={loading} onClick={handleGenerateReport}>
                Generate Report
              </Button>
            </div>

            {reportResult && (
              <div className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono text-emerald-400 uppercase">
                    {reportResult.reportType}
                  </span>
                  <Badge variant={reportResult.llmStatus === 'ok' ? 'success' : 'warning'}>
                    {reportResult.llmStatus}
                  </Badge>
                </div>
                <div className="text-sm text-zinc-200 whitespace-pre-wrap">{reportResult.report}</div>
                <details className="text-xs text-zinc-400">
                  <summary className="cursor-pointer font-mono text-emerald-400">
                    View Grounded Metrics JSON
                  </summary>
                  <pre className="mt-2 p-2 rounded bg-black/70 overflow-x-auto max-h-60 text-[11px]">
                    {JSON.stringify(reportResult.groundedContext, null, 2)}
                  </pre>
                </details>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

export default AIAssistant;

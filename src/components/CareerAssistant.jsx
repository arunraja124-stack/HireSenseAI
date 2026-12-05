import { useEffect, useRef, useState } from "react";
import {
  Bot,
  Download,
  FileText,
  MessageCircle,
  Minus,
  Send,
  Sparkles,
  Trash2,
  RotateCw,
  Pencil,
  X,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import "./CareerAssistant.css";

const API_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");
const CONVERSATION_KEY = "hiresense-career-assistant-conversation";
const SUGGESTED_QUESTIONS = [
  "Why is my ATS score what it is?",
  "What skills am I missing?",
  "Suggest projects to strengthen my resume",
  "Generate Python developer interview questions",
];

function getConversationId() {
  const saved = window.localStorage.getItem(CONVERSATION_KEY);
  if (saved) return saved;
  const created = window.crypto?.randomUUID?.() ||
    "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (char) => {
      const random = Math.floor(Math.random() * 16);
      return (char === "x" ? random : (random & 0x3) | 0x8).toString(16);
    });
  window.localStorage.setItem(CONVERSATION_KEY, created);
  return created;
}

function formatTime(value) {
  if (!value) return "";
  return new Date(value).toLocaleTimeString([], {
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function CareerAssistant() {
  const [conversationId] = useState(getConversationId);
  const [open, setOpen] = useState(false);
  const [minimized, setMinimized] = useState(false);
  const [closing, setClosing] = useState(false);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [error, setError] = useState("");
  const [retryMessage, setRetryMessage] = useState("");
  const [resumeMode, setResumeMode] = useState(false);
  const [resumeRole, setResumeRole] = useState("Python Developer");
  const [resumeDraft, setResumeDraft] = useState(null);
  const [selectedTemplate, setSelectedTemplate] = useState("classic-professional");
  const [resumeEditing, setResumeEditing] = useState(true);
  const scrollRef = useRef(null);
  const inputRef = useRef(null);

  const closePanel = () => {
    setClosing(true);
    window.setTimeout(() => {
      setOpen(false);
      setClosing(false);
    }, 150);
  };

  const refreshMessages = async (signal) => {
    const response = await fetch(
      `${API_URL}/api/chat/history?conversation_id=${encodeURIComponent(conversationId)}`,
      { signal }
    );
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Could not load chat history.");
    setMessages(Array.isArray(data.messages) ? data.messages : []);
  };

  useEffect(() => {
    let active = true;
    fetch(`${API_URL}/api/chat/history?conversation_id=${encodeURIComponent(conversationId)}`)
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Could not load chat history.");
        if (active) setMessages(Array.isArray(data.messages) ? data.messages : []);
      })
      .catch((loadError) => {
        if (active) setError(loadError.message || "Could not load chat history.");
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    return () => { active = false; };
  }, [conversationId]);

  useEffect(() => {
    if (open && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, loading, open]);

  const sendMessage = async (text = draft) => {
    const message = text.trim();
    if (!message || loading) return;

    const temporaryId = `pending-${Date.now()}`;
    const temporaryMessage = {
      message_id: temporaryId,
      role: "user",
      content: message,
      created_at: new Date().toISOString(),
    };
    setMessages((current) => [...current, temporaryMessage]);
    setDraft("");
    setError("");
    setRetryMessage("");
    setLoading(true);
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 50000);

    try {
      const response = await fetch(resumeMode ? `${API_URL}/api/chat/resume/generate` : `${API_URL}/api/chat/message`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(resumeMode
          ? { conversation_id: conversationId, message, current_resume: resumeDraft }
          : { conversation_id: conversationId, message }),
        signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(`Gemini request failed (HTTP ${response.status}): ${data.detail || "No error details returned."}`);
      }

      if (resumeMode) {
        setResumeDraft(data.resume);
        setResumeEditing(!data.ready_to_preview);
        await refreshMessages();
      } else {
        setMessages((current) => [
          ...current.filter((item) => item.message_id !== temporaryId),
          data.user_message,
          data.assistant_message,
        ]);
      }
      setRetryMessage("");
    } catch (sendError) {
      setRetryMessage(message);
      setError(sendError.name === "AbortError"
        ? "Gemini request timed out. Please retry."
        : sendError.message || "Gemini could not reply.");
      const historyController = new AbortController();
      const historyTimeoutId = window.setTimeout(() => historyController.abort(), 5000);
      try {
        await refreshMessages(historyController.signal);
      } catch {
        setMessages((current) => current.filter((item) => item.message_id !== temporaryId));
      } finally {
        window.clearTimeout(historyTimeoutId);
      }
    } finally {
      window.clearTimeout(timeoutId);
      setLoading(false);
      inputRef.current?.focus();
    }
  };

  const downloadResume = async () => {
    if (!resumeDraft) return;
    setError("");
    try {
      const response = await fetch(`${API_URL}/api/chat/resume/download`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...resumeDraft, template_id: selectedTemplate }),
      });
      if (!response.ok) throw new Error(`Resume PDF failed (HTTP ${response.status}).`);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "hiresense-resume.pdf";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (downloadError) {
      setError(downloadError.message || "Could not download the resume PDF.");
    }
  };

  const updateResumeField = (key, value, multiple = false) => {
    setResumeDraft((current) => ({
      ...current,
      [key]: multiple ? value.split("\n").map((item) => item.trim()).filter(Boolean) : value,
    }));
  };

  const clearConversation = async () => {
    if (loading) return;
    setError("");
    setHistoryLoading(true);
    try {
      const response = await fetch(
        `${API_URL}/api/chat/history?conversation_id=${encodeURIComponent(conversationId)}`,
        { method: "DELETE" }
      );
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not clear the conversation.");
      setMessages([]);
    } catch (clearError) {
      setError(clearError.message || "Could not clear the conversation.");
    } finally {
      setHistoryLoading(false);
    }
  };

  return (
    <div className="career-assistant-root">
      {open && (
        <section className={`career-chat-panel ${closing ? "closing" : ""} ${minimized ? "minimized" : ""}`} aria-label="HireSense AI Career Assistant" aria-hidden={minimized} inert={minimized}>
          <header className="career-chat-header">
            <div className="career-chat-brand-icon"><Sparkles size={18} /></div>
            <div className="career-chat-title">
              <strong>HireSense AI</strong>
              <span>Career Assistant</span>
            </div>
            <div className="career-chat-header-actions">
              <button type="button" onClick={clearConversation} disabled={loading || historyLoading} title="Clear conversation" aria-label="Clear conversation">
                <Trash2 size={16} />
              </button>
              <button type="button" onClick={() => setMinimized(true)} title="Minimize chat" aria-label="Minimize chat">
                <Minus size={18} />
              </button>
              <button type="button" onClick={closePanel} title="Close chat" aria-label="Close chat">
                <X size={18} />
              </button>
            </div>
          </header>

          <div className="career-chat-subhead">
            <span className="career-chat-online-dot" />
            Resume-aware career guidance
          </div>

          <div className="career-chat-messages" ref={scrollRef} aria-live="polite">
            {historyLoading && <div className="career-chat-loading">Loading your conversation…</div>}
            {!historyLoading && messages.length === 0 && (
              <div className="career-chat-welcome">
                <div className="career-chat-welcome-icon"><Bot size={22} /></div>
                <strong>Hi, I’m your career assistant.</strong>
                <p>Ask about your saved resume analysis, interview preparation, or career next steps.</p>
              </div>
            )}
            {messages.map((message) => (
              <div className={`career-message-row ${message.role}`} key={message.message_id}>
                {message.role === "assistant" && <span className="career-message-avatar"><Sparkles size={13} /></span>}
                <div className={`career-message ${message.role}`}>
                  <div className="career-message-content">
                    {message.role === "assistant" ? (
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={{
                          a: ({ href, title, children }) => (
                            <a href={href} title={title} target="_blank" rel="noopener noreferrer">
                              {children}
                            </a>
                          ),
                        }}
                      >
                        {message.content}
                      </ReactMarkdown>
                    ) : message.content}
                  </div>
                  <time>{formatTime(message.created_at)}</time>
                </div>
              </div>
            ))}
            {resumeDraft && (
              <section className={`career-resume-preview template-${selectedTemplate}`} aria-label="Resume draft preview">
                <div className="career-resume-preview-title"><FileText size={16} /><strong>Resume Preview</strong></div>
                <div className="career-template-selector" role="group" aria-label="Choose resume template">
                  {[
                    ["classic-professional", "Classic Professional", "Black & white · Traditional ATS"],
                    ["modern-professional", "Modern Professional", "Navy accent · Software layout"],
                    ["executive-minimal", "Executive Minimal", "Elegant type · Minimal design"],
                  ].map(([id, title, description]) => (
                    <button type="button" key={id} className={selectedTemplate === id ? "selected" : ""} aria-pressed={selectedTemplate === id} onClick={() => setSelectedTemplate(id)}>
                      <span className={`career-template-mini ${id}`} aria-hidden="true"><i /><b /><em /></span>
                      <strong>{title}</strong><small>{description}</small>
                    </button>
                  ))}
                </div>
                {resumeDraft.missing_information?.length > 0 && (
                  <p className="career-resume-missing">Please add or confirm: {resumeDraft.missing_information.join(", ")}</p>
                )}
                {[["name", "Name"], ["email", "Email"], ["phone", "Phone"], ["location", "Location"], ["portfolio", "Portfolio URL"], ["summary", "Professional Summary"], ["technical_skills", "Technical Skills"], ["education", "Education"], ["experience", "Internships and Work Experience"], ["projects", "Projects"], ["certifications", "Certifications"], ["achievements", "Achievements"]].map(([key, label]) => {
                  const multiple = Array.isArray(resumeDraft[key]);
                  const value = multiple ? resumeDraft[key].join("\n") : (resumeDraft[key] || "");
                  if (!resumeEditing && !value) return null;
                  return (
                    <label className="career-resume-field" key={key}>
                      <span>{label}</span>
                      {resumeEditing ? (
                        <textarea value={value} rows={key === "summary" ? 3 : multiple ? 3 : 1} onChange={(event) => updateResumeField(key, event.target.value, multiple)} />
                      ) : <p>{value}</p>}
                    </label>
                  );
                })}
                <div className="career-resume-actions">
                  <button type="button" onClick={() => setResumeEditing((current) => !current)}><Pencil size={14} />{resumeEditing ? "Preview" : "Edit Resume"}</button>
                  <button type="button" onClick={() => sendMessage("Regenerate the resume using only the confirmed details in the current draft. Keep unknown details blank and list any missing information.")} disabled={loading}><RotateCw size={14} />Regenerate</button>
                  <button type="button" onClick={downloadResume}><Download size={14} />Download PDF</button>
                </div>
              </section>
            )}
            {loading && (
              <div className="career-message-row assistant">
                <span className="career-message-avatar"><Sparkles size={13} /></span>
                <div className="career-typing" aria-label="Career Assistant is typing">
                  <i /><i /><i />
                </div>
              </div>
            )}
          </div>

          {messages.length < 3 && !loading && (
            <div className="career-suggestions">
              {SUGGESTED_QUESTIONS.map((question) => (
                <button type="button" key={question} onClick={() => sendMessage(question)}>
                  {question}
                </button>
              ))}
            </div>
          )}
          {!resumeMode ? (
            <div className="career-resume-start">
              <select aria-label="Resume target role" value={resumeRole} onChange={(event) => setResumeRole(event.target.value)}>
                {["Python Developer", "AI/ML Engineer", "Data Scientist", "Full Stack Developer"].map((role) => <option key={role}>{role}</option>)}
              </select>
              <button type="button" onClick={() => { setResumeMode(true); setDraft("Help me create an ATS-friendly " + resumeRole + " resume. Reuse confirmed details from my saved analysis, ask me for missing information, and never invent qualifications."); }}>
                <FileText size={14} /> Build Resume
              </button>
            </div>
          ) : (
            <div className="career-resume-mode">Resume builder is active <button type="button" onClick={() => setResumeMode(false)}>Exit</button></div>
          )}

          {error && (
            <div className="career-chat-error" role="alert">
              <span>{error}</span>
              {retryMessage && (
                <button type="button" onClick={() => sendMessage(retryMessage)} disabled={loading}>
                  Retry
                </button>
              )}
            </div>
          )}

          <form
            className="career-chat-composer"
            onSubmit={(event) => { event.preventDefault(); sendMessage(); }}
          >
            <input
              ref={inputRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Ask a career question…"
              maxLength={2000}
              aria-label="Message HireSense AI Career Assistant"
              disabled={loading}
            />
            <button type="submit" disabled={loading || !draft.trim()} aria-label="Send message">
              <Send size={17} />
            </button>
          </form>
          <div className="career-chat-footnote">AI can make mistakes. Verify important career decisions.</div>
        </section>
      )}

      <button
        type="button"
        className={`career-chat-launcher ${open && !minimized ? "is-open" : ""}`}
        onClick={() => { setOpen(true); setMinimized(false); }}
        aria-label={minimized || !open ? "Restore HireSense AI Career Assistant" : "HireSense AI Career Assistant is open"}
        aria-expanded={open && !minimized}
      >
        {open && !minimized ? <X size={23} /> : <MessageCircle size={23} />}
        {(!open || minimized) && <span className="career-chat-launcher-ping" />}
      </button>
    </div>
  );
}

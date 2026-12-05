
import { useCallback, useEffect, useState } from "react";
import {
  Upload,
  FileText,
  BrainCircuit,
  Target,
  CheckCircle2,
  AlertCircle,
  Sparkles,
  LoaderCircle,
  X,
  BriefcaseBusiness,
  Award,
  TrendingUp,
  ShieldCheck,
  ChevronRight,
  RotateCcw,
} from "lucide-react";
import "./App.css";
import CareerAssistant from "./components/CareerAssistant.jsx";

const API_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

function getScoreColor(score = 0) {
  if (score >= 80) return "green";
  if (score >= 60) return "blue";
  if (score >= 50) return "orange";
  return "red";
}

function ScoreCard({ title, score, subtitle, icon: Icon }) {
  const color = getScoreColor(score);

  return (
    <div className="score-card">
      <div className="score-card-top">
        <div className="score-icon"><Icon size={20} /></div>
        <span className={`score-label ${color}`}>{score ?? 0}/100</span>
      </div>
      <h3>{title}</h3>
      <div className="score-track">
        <div
          className={`score-fill ${color}`}
          style={{ width: `${Math.min(100, Math.max(0, score || 0))}%` }}
        />
      </div>
      <p>{subtitle}</p>
    </div>
  );
}

function SkillList({ title, skills, type }) {
  const individualSkills = (skills || []).filter(
    (skill) => !/\s+or\s+|\//i.test(String(skill))
  );

  return (
    <div className="skill-group">
      <div className="skill-heading">
        <h4>{title}</h4>
        <span>{individualSkills.length}</span>
      </div>

      {individualSkills.length ? (
        <div className="skill-tags">
          {individualSkills.map((skill, index) => (
            <span className={`skill-tag ${type}`} key={`${skill}-${index}`}>
              {type === "matched" ? (
                <CheckCircle2 size={13} />
              ) : (
                <AlertCircle size={13} />
              )}
              {skill}
            </span>
          ))}
        </div>
      ) : (
        <p className="empty-text">No skills to display.</p>
      )}
    </div>
  );
}

function AlternativeList({ items = [] }) {
  if (!items.length) return null;

  const labelFor = (skill) => {
    const labels = { aws: "AWS", gcp: "GCP", sql: "SQL" };
    return labels[skill] || skill.replace(/\b\w/g, (letter) => letter.toUpperCase());
  };

  return (
    <div className="skill-group alternative-group">
      <div className="skill-heading">
        <h4>Alternative requirements</h4>
        <span>{items.length}</span>
      </div>
      <div className="alternative-list">
        {items.map((item) => (
          <div
            className={`alternative-chip ${item.matched ? "matched" : "missing"}`}
            key={item.requirement}
          >
            <strong>{item.requirement}</strong>
            <span>
              {item.matched_options?.length
                ? `Matched: ${item.matched_options.map(labelFor).join(", ")}`
                : "No listed option found"}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function EvidenceTags({ items = [], status }) {
  const statuses = Array.isArray(status) ? status : [status];
  const selected = items.filter((item) => statuses.includes(item.status));
  if (!selected.length) return <p className="empty-text">None identified.</p>;

  return (
    <div className="evidence-tags">
      {selected.map((item) => (
        <span className={`evidence-tag ${item.status}`} key={item.requirement}>
          <strong>{item.requirement}</strong>
          <small>
            {item.evidence_sections?.length
              ? item.evidence_sections.join(" · ")
              : "No resume evidence"}
          </small>
        </span>
      ))}
    </div>
  );
}

function App() {
  const [file, setFile] = useState(null);
  const [jobDescription, setJobDescription] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const [historyActionId, setHistoryActionId] = useState(null);
  const [currentAnalysisId, setCurrentAnalysisId] = useState(null);

  const loadHistory = useCallback(async (restoreLatest = false) => {
    setHistoryError("");
    setHistoryLoading(true);
    try {
      const response = await fetch(`${API_URL}/api/analysis/history`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not load analysis history.");

      const items = Array.isArray(data.items) ? data.items : [];
      setHistory(items);

      if (restoreLatest && items.length) {
        const latestResponse = await fetch(
          `${API_URL}/api/analysis/history/${encodeURIComponent(items[0].analysis_id)}`
        );
        const latest = await latestResponse.json();
        if (!latestResponse.ok) throw new Error(latest.detail || "Could not restore the latest analysis.");
        setResult(latest);
        setJobDescription(latest.job_description || "");
        setCurrentAnalysisId(latest.analysis_id);
      }
    } catch (error) {
      setHistoryError(error.message || "Could not load analysis history.");
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    // This effect starts an async history request; state updates happen after the request settles.
    // oxlint-disable-next-line react/set-state-in-effect
    loadHistory(true);
  }, [loadHistory]);

  const openHistoryItem = async (analysisId) => {
    setHistoryActionId(analysisId);
    setHistoryError("");
    try {
      const response = await fetch(
        `${API_URL}/api/analysis/history/${encodeURIComponent(analysisId)}`
      );
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not open this analysis.");
      setFile(null);
      setResult(data);
      setJobDescription(data.job_description || "");
      setCurrentAnalysisId(data.analysis_id);
      setTimeout(() => {
        document.getElementById("results")?.scrollIntoView({ behavior: "smooth" });
      }, 50);
    } catch (error) {
      setHistoryError(error.message || "Could not open this analysis.");
    } finally {
      setHistoryActionId(null);
    }
  };

  const deleteHistoryItem = async (analysisId) => {
    setHistoryActionId(analysisId);
    setHistoryError("");
    try {
      const response = await fetch(
        `${API_URL}/api/analysis/history/${encodeURIComponent(analysisId)}`,
        { method: "DELETE" }
      );
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not delete this analysis.");

      const listResponse = await fetch(`${API_URL}/api/analysis/history`);
      const listData = await listResponse.json();
      if (!listResponse.ok) throw new Error(listData.detail || "Could not refresh analysis history.");
      const items = Array.isArray(listData.items) ? listData.items : [];
      setHistory(items);

      if (currentAnalysisId === analysisId) {
        if (items.length) {
          await openHistoryItem(items[0].analysis_id);
        } else {
          setResult(null);
          setCurrentAnalysisId(null);
        }
      }
    } catch (error) {
      setHistoryError(error.message || "Could not delete this analysis.");
    } finally {
      setHistoryActionId(null);
    }
  };

  const selectFile = (selectedFile) => {
    setError("");

    if (!selectedFile) return;

    const allowed = /\.(pdf|docx|txt)$/i.test(selectedFile.name);

    if (!allowed) {
      setError("Please upload a PDF, DOCX or TXT resume.");
      return;
    }

    if (selectedFile.size > 10 * 1024 * 1024) {
      setError("File size must be less than 10 MB.");
      return;
    }

    setFile(selectedFile);
    setResult(null);
    setCurrentAnalysisId(null);
  };

  const analyzeResume = async (event) => {
    event.preventDefault();
    setError("");
    setResult(null);

    if (!file) {
      setError("Please upload your resume first.");
      return;
    }

    if (!jobDescription.trim()) {
      setError("Please enter the job description.");
      return;
    }

    setLoading(true);

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("job_description", jobDescription);

      const response = await fetch(
        `${API_URL}/api/analysis/analyze`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || "Resume analysis failed."
        );
      }

      if (data.success === false) {
        throw new Error(data.message || "Analysis was unsuccessful.");
      }

      setResult(data);
      setCurrentAnalysisId(data.analysis_id || null);
      await loadHistory(false);

      setTimeout(() => {
        document
          .getElementById("results")
          ?.scrollIntoView({ behavior: "smooth" });
      }, 100);
    } catch (err) {
      setError(
        err.message ||
          "Unable to connect to the backend. Check whether FastAPI is running."
      );
    } finally {
      setLoading(false);
    }
  };

  const resetAnalysis = () => {
    setFile(null);
    setJobDescription("");
    setResult(null);
    setError("");
    setCurrentAnalysisId(null);
  };

  const general = result?.general_ats || {};
  const job = result?.job_match || {};
  const skillMatch = job?.skill_match || {};
  const required = skillMatch?.required || {};
  const preferred = skillMatch?.preferred || {};
  const evidence = job?.evidence_summary || {};

  const suggestions = Array.isArray(result?.suggestions)
    ? [...new Set(result.suggestions)]
    : [];

  return (
    <div className="app-shell">
      <header className="navbar">
        <a className="brand" href="#">
          <div className="brand-icon">
            <BrainCircuit size={23} />
          </div>
          <span>HireSense<span className="brand-highlight"> AI</span></span>
        </a>

        <div className="nav-right">
          <span className="backend-status">
            <span className="status-dot" />
            AI Resume Analyzer
          </span>
        </div>
      </header>

      <main>
        <section className="hero">
          <div className="hero-pill">
            <Sparkles size={14} />
            Intelligent Resume Screening
          </div>

          <h1>
            Your next opportunity
            <br />
            starts with <span>the right match.</span>
          </h1>

          <p>
            Analyze your resume, measure job compatibility, and discover
            exactly how to improve your chances of getting shortlisted.
          </p>
        </section>

        <section className="workspace">
          <form onSubmit={analyzeResume} className="analysis-form">
            <div className="section-title">
              <div>
                <span className="eyebrow">STEP 01</span>
                <h2>Upload your resume</h2>
                <p>Start with your latest resume.</p>
              </div>
              <div className="step-icon"><FileText size={22} /></div>
            </div>

            <label
              className={`upload-area ${dragging ? "dragging" : ""} ${
                file ? "has-file" : ""
              }`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                selectFile(event.dataTransfer.files?.[0]);
              }}
            >
              <input
                type="file"
                accept=".pdf,.docx,.txt"
                onChange={(event) => {
                  selectFile(event.target.files?.[0]);
                  event.target.value = "";
                }}
                hidden
              />

              {file ? (
                <>
                  <div className="upload-icon success-icon">
                    <CheckCircle2 size={26} />
                  </div>
                  <strong>{file.name}</strong>
                  <span>
                    {(file.size / 1024 / 1024).toFixed(2)} MB · Ready for
                    analysis
                  </span>
                  <button
                    type="button"
                    className="remove-file"
                    onClick={(event) => {
                      event.preventDefault();
                      setFile(null);
                      setResult(null);
                      setCurrentAnalysisId(null);
                    }}
                  >
                    <X size={14} /> Remove file
                  </button>
                </>
              ) : (
                <>
                  <div className="upload-icon">
                    <Upload size={26} />
                  </div>
                  <strong>Drop your resume here</strong>
                  <span>or click to browse your files</span>
                  <small>PDF, DOCX or TXT · Maximum 10 MB</small>
                </>
              )}
            </label>

            <div className="section-title jd-title">
              <div>
                <span className="eyebrow">STEP 02</span>
                <h2>Job description</h2>
                <p>Paste the job requirements you want to match.</p>
              </div>
              <div className="step-icon"><BriefcaseBusiness size={22} /></div>
            </div>

            <textarea
              className="jd-input"
              placeholder="Paste the complete job description here...

Example:
Required Skills:
- Python
- FastAPI or Flask
- SQL
- REST API
- Git

Preferred Skills:
- Machine Learning
- React or JavaScript
- AWS"
              value={jobDescription}
              onChange={(event) => setJobDescription(event.target.value)}
              maxLength={20000}
            />

            <div className="textarea-footer">
              <span>Include required and preferred skills for better results.</span>
              <span>{jobDescription.length}/20000</span>
            </div>

            {error && (
              <div className="error-message">
                <AlertCircle size={17} />
                {error}
              </div>
            )}

            <button
              type="submit"
              className="analyze-button"
              disabled={loading}
            >
              {loading ? (
                <>
                  <LoaderCircle className="spin" size={19} />
                  Analyzing your resume...
                </>
              ) : (
                <>
                  <Sparkles size={18} />
                  Analyze My Resume
                  <ChevronRight size={18} />
                </>
              )}
            </button>

            <p className="privacy-note">
              <ShieldCheck size={14} />
              Your resume is processed by your analysis backend.
            </p>
          </form>
        </section>

        <section className="history-section">
          <div className="results-heading history-heading">
            <div>
              <span className="eyebrow">SAVED RESULTS</span>
              <h2>Analysis History</h2>
              <p>Open a saved analysis or remove it from your history.</p>
            </div>
            <button
              type="button"
              className="history-refresh"
              onClick={() => loadHistory(false)}
              disabled={historyLoading}
            >
              {historyLoading ? <LoaderCircle className="spin" size={15} /> : <RotateCcw size={15} />}
              Refresh
            </button>
          </div>

          {historyLoading && (
            <div className="history-state"><LoaderCircle className="spin" size={18} /> Loading saved analyses…</div>
          )}
          {historyError && <div className="history-error"><AlertCircle size={16} />{historyError}</div>}
          {!historyLoading && !historyError && history.length === 0 && (
            <div className="history-empty">
              <FileText size={22} />
              <strong>No saved analyses yet</strong>
              <span>Your completed resume analyses will appear here.</span>
            </div>
          )}
          {history.length > 0 && (
            <div className="history-list">
              {history.map((item) => (
                <article className={`history-item ${currentAnalysisId === item.analysis_id ? "active" : ""}`} key={item.analysis_id}>
                  <div className="history-file-icon"><FileText size={18} /></div>
                  <div className="history-item-main">
                    <strong title={item.filename}>{item.filename}</strong>
                    <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
                  </div>
                  <div className="history-score">
                    <span>ATS <strong>{item.general_ats_score ?? "—"}</strong></span>
                    <span>Match <strong>{item.job_match_score ?? "—"}</strong></span>
                  </div>
                  <div className="history-actions">
                    <button type="button" onClick={() => openHistoryItem(item.analysis_id)} disabled={historyActionId === item.analysis_id}>
                      {historyActionId === item.analysis_id ? <LoaderCircle className="spin" size={14} /> : null}
                      Open
                    </button>
                    <button type="button" className="delete-history" onClick={() => deleteHistoryItem(item.analysis_id)} disabled={historyActionId === item.analysis_id} aria-label={`Delete analysis for ${item.filename}`}>
                      <X size={15} /> Delete
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        {result && (
          <section id="results" className="results-section">
            <div className="results-heading">
              <div>
                <span className="eyebrow">ANALYSIS COMPLETE</span>
                <h2>Your resume insights</h2>
                <p>Here is how your resume performs against this job.</p>
              </div>

              <button className="reset-button" onClick={resetAnalysis}>
                <RotateCcw size={15} />
                New Analysis
              </button>
            </div>

            {result.candidate && (
              <div className="candidate-card">
                <div className="candidate-avatar">
                  <FileText size={22} />
                </div>
                <div>
                  <strong>
                    {typeof result.candidate === "string"
                      ? result.candidate
                      : result.candidate.name || result.candidate.filename || file?.name}
                  </strong>
                  <span>{result.created_at ? new Date(result.created_at).toLocaleString() : file?.name}</span>
                </div>
              </div>
            )}

            {result.history_saved === false && (
              <div className="history-warning"><AlertCircle size={16} />{result.history_warning || "Analysis completed, but it could not be saved to history."}</div>
            )}

            <div className="score-grid">
              <ScoreCard
                title="General ATS Score"
                score={general.score || 0}
                subtitle={general.grade || "Resume quality"}
                icon={Award}
              />
              <ScoreCard
                title="Job Match Score"
                score={job.score || 0}
                subtitle={job.grade || "Job compatibility"}
                icon={Target}
              />
              <ScoreCard
                title="Evidence Coverage"
                score={evidence.evidence_percentage ?? required.evidence_percentage ?? 0}
                subtitle="Required skills supported by resume evidence"
                icon={ShieldCheck}
              />
            </div>

            {general.score_breakdown && (
              <details className="score-breakdown">
                <summary>How the General ATS score is calculated</summary>
                <div className="score-breakdown-grid">
                  {Object.entries(general.score_breakdown).map(([key, value]) => (
                    <div key={key}>
                      <span>{key.replaceAll("_", " ")}</span>
                      <strong>{value.score}/{value.maximum}</strong>
                    </div>
                  ))}
                </div>
              </details>
            )}

            <div className="result-grid">
              <div className="result-card">
                <div className="card-heading">
                  <div className="card-heading-icon"><Target size={19} /></div>
                  <div>
                    <h3>Required Skills</h3>
                    <p>Essential job requirements</p>
                  </div>
                </div>

                <div className="match-summary">
                  <strong>{required.matched ?? 0}/{required.total ?? 0}</strong>
                  <span>requirements matched</span>
                </div>

                <div className="score-track large-track">
                  <div
                    className="score-fill green"
                    style={{ width: `${required.percentage || 0}%` }}
                  />
                </div>

                <SkillList
                  title="Matched skills"
                  skills={required.matched_skills || []}
                  type="matched"
                />
                <AlternativeList items={required.alternative_requirements} />
                <SkillList
                  title="Missing skills"
                  skills={required.missing_skills || []}
                  type="missing"
                />
                <AlternativeList items={preferred.alternative_requirements} />
              </div>

              <div className="result-card">
                <div className="card-heading">
                  <div className="card-heading-icon purple"><Sparkles size={19} /></div>
                  <div>
                    <h3>Preferred Skills</h3>
                    <p>Additional skills that improve your profile</p>
                  </div>
                </div>

                <div className="match-summary">
                  <strong>{preferred.matched ?? 0}/{preferred.total ?? 0}</strong>
                  <span>preferred skills matched</span>
                </div>

                <div className="score-track large-track">
                  <div
                    className="score-fill blue"
                    style={{ width: `${preferred.percentage || 0}%` }}
                  />
                </div>

                <SkillList
                  title="Matched skills"
                  skills={preferred.matched_skills || []}
                  type="matched"
                />
                <SkillList
                  title="Missing skills"
                  skills={preferred.missing_skills || []}
                  type="missing"
                />
              </div>
            </div>

            <div className="result-card evidence-card">
              <div className="card-heading">
                <div className="card-heading-icon"><ShieldCheck size={19} /></div>
                <div>
                  <h3>Resume Evidence Analysis</h3>
                  <p>How strongly your resume proves your skills</p>
                </div>
              </div>

              <div className="evidence-stats">
                <div>
                  <strong>{evidence.evidence_points ?? 0}/{evidence.required_total ?? required.total ?? 0}</strong>
                  <span>Evidence points</span>
                </div>
                <div>
                  <strong>{evidence.evidence_quality ?? 0}%</strong>
                  <span>Evidence quality</span>
                </div>
              </div>
              <p className="metric-definition">
                Coverage = evidence points / all required requirements ({evidence.coverage_denominator ?? required.total ?? 0}).
                Quality = evidence points / requirements with any evidence ({evidence.quality_denominator ?? 0}).
                Project and experience examples count fully; skills-list mentions count partially.
              </p>

              <div className="evidence-list">
                <div className="evidence-item">
                  <CheckCircle2 size={17} className="evidence-green" />
                  <div>
                    <strong>Demonstrated requirements</strong>
                    <EvidenceTags items={evidence.items} status="strong" />
                  </div>
                </div>

                <div className="evidence-item">
                  <AlertCircle size={17} className="evidence-orange" />
                  <div>
                    <strong>Mentioned only</strong>
                    <EvidenceTags items={evidence.items} status={["weak", "moderate"]} />
                  </div>
                </div>

                <div className="evidence-item">
                  <X size={17} className="evidence-red" />
                  <div>
                    <strong>Missing requirements</strong>
                    <EvidenceTags items={evidence.items} status="missing" />
                  </div>
                </div>
              </div>
            </div>

            <div className="result-card suggestions-card">
              <div className="card-heading">
                <div className="card-heading-icon purple"><TrendingUp size={19} /></div>
                <div>
                  <h3>Improvement Suggestions</h3>
                  <p>Practical steps to strengthen your resume</p>
                </div>
              </div>

              {suggestions.length ? (
                <ul className="suggestion-list">
                  {suggestions.map((suggestion, index) => (
                    <li key={index}>
                      <span className="suggestion-number">{index + 1}</span>
                      <span>{suggestion}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="empty-text">No suggestions returned by the analyzer.</p>
              )}
            </div>

            <div className="results-footer">
              <CheckCircle2 size={17} />
              Analysis completed successfully.
            </div>
          </section>
        )}
      </main>

      <footer className="footer">
        <div className="brand footer-brand">
          <div className="brand-icon"><BrainCircuit size={20} /></div>
          <span>HireSense<span className="brand-highlight"> AI</span></span>
        </div>
        <p>Smarter resumes. Better opportunities.</p>
        <span>© 2026 HireSense AI</span>
      </footer>
      <CareerAssistant />
    </div>
  );
}

export default App;

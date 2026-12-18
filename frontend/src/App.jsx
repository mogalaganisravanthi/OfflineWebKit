import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./services/api.js";
import "./App.css";

const icons = {
  grid: "▦",
  clock: "◷",
  info: "ⓘ",
  arrow: "↗",
  shield: "⬡",
  globe: "◎",
  page: "▤",
  box: "◇",
  download: "↓",
};

function Icon({ name }) {
  return <span className={`icon icon-${name}`} aria-hidden="true">{icons[name]}</span>;
}

function formatBytes(bytes = 0) {
  if (!bytes) return "—";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`;
}

function formatDate(value) {
  return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function Status({ value }) {
  const label = value === "ready" ? "Ready" : value === "failed" ? "Failed" : "In progress";
  return <span className={`status status-${value}`}><i />{label}</span>;
}

function App() {
  const [section, setSection] = useState("home");
  const [history, setHistory] = useState([]);
  const [totals, setTotals] = useState({ conversions: 0, pages: 0, resources: 0 });
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(8);
  const [depth, setDepth] = useState(1);
  const [job, setJob] = useState(null);
  const [scan, setScan] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [backendOnline, setBackendOnline] = useState(true);

  const loadHistory = useCallback(async () => {
    try {
      const data = await api.history();
      setHistory(data.conversions || []);
      setTotals(data.totals || { conversions: 0, pages: 0, resources: 0 });
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => { loadHistory(); }, [loadHistory]);

  const polledJob = job || history.find((item) => item.status === "processing");
  useEffect(() => {
    if (!polledJob || !["processing", "queued"].includes(polledJob.status)) return undefined;
    let alive = true;
    const poll = async () => {
      try {
        const updated = await api.job(polledJob.id);
        if (alive) {
          setJob(updated);
          if (["ready", "failed"].includes(updated.status)) loadHistory();
        }
      } catch (reason) {
        if (alive) setError(reason.message);
      }
    };
    const timer = window.setInterval(poll, 1800);
    poll();
    return () => { alive = false; window.clearInterval(timer); };
  }, [polledJob?.id, polledJob?.status, loadHistory]);

  const stats = useMemo(() => totals, [totals]);

  function validateInput() {
    try {
      const parsed = new URL(url.trim());
      if (!["http:", "https:"].includes(parsed.protocol) || !parsed.hostname || parsed.username || parsed.password) {
        throw new Error();
      }
      return parsed.href;
    } catch {
      throw new Error("Enter a complete public website URL starting with http:// or https://.");
    }
  }

  async function handleScan() {
    setError(""); setNotice(""); setScan(null);
    try {
      const safeUrl = validateInput();
      setBusy(true);
      const result = await api.scan({ url: safeUrl, max_pages: Number(maxPages), depth: Number(depth) });
      setScan(result);
      setNotice("Scan complete. Review the discovered pages and resources below.");
    } catch (reason) {
      setError(reason.message);
    } finally { setBusy(false); }
  }

  async function handleConvert(event) {
    event.preventDefault();
    setError(""); setNotice(""); setJob(null);
    try {
      const safeUrl = validateInput();
      setBusy(true);
      const created = await api.convert({ url: safeUrl, max_pages: Number(maxPages), depth: Number(depth) });
      setJob(created);
      setSection("home");
      loadHistory();
    } catch (reason) {
      setError(reason.message);
    } finally { setBusy(false); }
  }

  async function handleDelete(id) {
    try {
      await api.delete(id);
      setHistory((items) => items.filter((item) => item.id !== id));
      setNotice("Conversion removed from your history.");
    } catch (reason) {
      setError(reason.message);
    }
  }

  const currentJob = polledJob || history.find((item) => item.status === "processing");
  const isConverting = currentJob && ["processing", "queued"].includes(currentJob.status);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#" onClick={(event) => { event.preventDefault(); setSection("home"); }}>
          <span className="brand-mark"><span /></span>
          <span>offline<span className="brand-light">webkit</span><small>WEB ARCHIVE STUDIO</small></span>
        </a>
        <div className="side-label">WORKSPACE</div>
        <nav className="navigation" aria-label="Main navigation">
          {[["home", "Overview", "grid"], ["history", "Conversion history", "clock"], ["about", "How it works", "info"]].map(([key, label, icon]) => (
            <button key={key} className={`nav-item ${section === key ? "active" : ""}`} onClick={() => setSection(key)}>
              <Icon name={icon} /><span>{label}</span>
              {key === "history" && history.length > 0 && <span className="nav-count">{history.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note"><span className="note-icon">✳</span><b>Your web, on your terms.</b><p>Keep useful pages close, even when the connection is gone.</p></div>
          <div className={`connection ${backendOnline ? "online" : "offline"}`}><i />{backendOnline ? "API connected" : "API unavailable"}</div>
          <span className="version">OFFLINEWEBKIT · 1.0</span>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="mobile-brand"><span className="brand-mark"><span /></span> Offline<span>WebKit</span></div>
          <div className="breadcrumb"><span>Workspace</span><b>/</b>{section === "home" ? "Overview" : section === "history" ? "Conversion history" : "How it works"}</div>
          <div className="topbar-right"><span className="secure-label"><Icon name="shield" /> PRIVATE BY DESIGN</span><span className="avatar">OW</span></div>
        </header>

        <div className="page-wrap">
          {section === "home" && (
            <>
              <section className="welcome-row">
                <div><p className="eyebrow">YOUR OFFLINE WORKSPACE</p><h1>Capture the web.<br /><span>Keep it close.</span></h1>
                  <p className="welcome-copy">Turn the pages you love into a portable, offline-ready archive.</p></div>
                <div className="hero-art" aria-hidden="true"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="globe-core"><span>◉</span></div><i className="spark spark-one">✦</i><i className="spark spark-two">✧</i></div>
              </section>

              <section className="stats-grid" aria-label="Your conversion totals">
                <StatCard icon="box" label="CONVERSIONS" value={stats.conversions} note="All time" />
                <StatCard icon="page" label="PAGES SAVED" value={stats.pages} note="Across all archives" />
                <StatCard icon="download" label="RESOURCES SAVED" value={stats.resources} note="Images, styles & more" />
              </section>

              <section className="converter-card">
                <div className="section-heading"><div><p className="eyebrow">NEW CONVERSION</p><h2>Bring a website offline</h2></div><span className="step-pill"><i /> READY WHEN YOU ARE</span></div>
                <form onSubmit={handleConvert}>
                  <label className="field-label" htmlFor="website-url">WEBSITE URL</label>
                  <div className="url-field"><Icon name="globe" /><input id="website-url" type="url" placeholder="https://example.com" value={url} onChange={(event) => setUrl(event.target.value)} required /><button className="text-button" type="button" onClick={handleScan} disabled={busy || !url}>Scan first <Icon name="arrow" /></button></div>
                  <div className="options-row">
                    <label className="option-field">MAX PAGES <select value={maxPages} onChange={(event) => setMaxPages(event.target.value)}>{[3, 5, 8, 12, 20].map((n) => <option key={n} value={n}>{n} pages</option>)}</select></label>
                    <label className="option-field">CRAWL DEPTH <select value={depth} onChange={(event) => setDepth(event.target.value)}>{[0, 1, 2, 3].map((n) => <option key={n} value={n}>{n} {n === 1 ? "level" : "levels"}</option>)}</select></label>
                    <div className="options-hint"><Icon name="shield" /> Same-site pages only · respects robots.txt</div>
                    <button className="primary-button" type="submit" disabled={busy || isConverting}>{busy ? <><span className="spinner" /> Working…</> : <>Start conversion <span>→</span></>}</button>
                  </div>
                </form>
                {error && <div className="alert alert-error" role="alert"><b>Something needs attention</b><span>{error}</span><button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}
                {notice && <div className="alert alert-success" role="status"><span>{notice}</span><button onClick={() => setNotice("")} aria-label="Dismiss message">×</button></div>}
                {scan && <div className="scan-result"><div className="scan-title"><b>Scan overview</b><span>{scan.pages_discovered} pages · {scan.assets_discovered} resources discovered</span></div><div className="scan-types">{Object.entries(scan.asset_types).map(([name, count]) => <span key={name}>{count} <small>{name}</small></span>)}</div></div>}
              </section>

              {isConverting && <section className="progress-card">
                <div className="progress-top"><div><span className="eyebrow">CONVERSION IN PROGRESS</span><h3>{currentJob.title || currentJob.original_url}</h3></div><strong>{currentJob.progress || 0}%</strong></div>
                <div className="progress-track"><span style={{ width: `${currentJob.progress || 4}%` }} /></div>
                <div className="progress-bottom"><span className="pulse-dot" />{currentJob.message || "Preparing your offline copy…"}<span>Usually takes a minute</span></div>
              </section>}

              {currentJob?.status === "ready" && <ResultCard job={currentJob} />}
              {currentJob?.status === "failed" && <div className="alert alert-error" role="alert"><b>Conversion failed</b><span>{currentJob.error || "We couldn't create an archive for this website."}</span></div>}

              <section className="recent-section">
                <div className="section-heading compact"><div><p className="eyebrow">YOUR LIBRARY</p><h2>Recent conversions</h2></div><button className="text-button" onClick={() => setSection("history")}>View history <span>→</span></button></div>
                {history.length ? <div className="recent-list">{history.slice(0, 4).map((item) => <HistoryRow key={item.id} item={item} onDelete={handleDelete} />)}</div> : <EmptyState onStart={() => document.getElementById("website-url")?.focus()} />}
              </section>
              <footer className="page-footer"><span>Thoughtful snapshots for a more resilient web.</span><span>Respect the source. Save what matters.</span></footer>
            </>
          )}
          {section === "history" && <HistoryPage history={history} onDelete={handleDelete} onRefresh={loadHistory} />}
          {section === "about" && <AboutPage />}
        </div>
      </main>
    </div>
  );
}

function StatCard({ icon, label, value, note }) {
  return <div className="stat-card"><div className={`stat-icon icon-bg-${icon}`}><Icon name={icon} /></div><div><span>{label}</span><strong>{value.toLocaleString()}</strong><small>{note}</small></div><i className="stat-accent" /></div>;
}

function ResultCard({ job }) {
  const report = job.report || {};
  return <section className="result-card result-expanded">
    <div className="result-success"><span>✓</span></div>
    <div className="result-copy"><p className="eyebrow">ARCHIVE READY · BEST-EFFORT SNAPSHOT</p><h3>{job.title || "Your offline website"}</h3>
      <div className="report-metrics"><span><b>{report.pages_discovered ?? job.pages_downloaded}</b> discovered</span><span><b>{job.pages_downloaded}</b> pages saved</span><span><b>{job.assets_downloaded}</b> assets saved</span><span><b>{report.failed_resources?.length || 0}</b> failed</span><span><b>{report.skipped_resources?.length || 0}</b> skipped</span><span><b>{formatBytes(job.archive_size)}</b> archive</span></div>
      <p className="compatibility-note">Not fully verified offline. Dynamic features, forms, APIs, third-party embeds, and server-backed behavior may require internet.</p>
      {(report.failed_resources?.length > 0 || report.skipped_resources?.length > 0) && <details className="report-details"><summary>View failures and skipped items</summary><ul>{[...(report.failed_resources || []).map((item) => `${item.url}: ${item.reason}`), ...(report.skipped_resources || [])].slice(0, 12).map((item, index) => <li key={index}>{item}</li>)}</ul></details>}
      {report.features_may_require_internet?.length > 0 && <p className="compatibility-note">{report.features_may_require_internet.join(" ")}</p>}
      {report.limitations?.length > 0 && <p className="compatibility-note">{report.limitations.join(" ")}</p>}
    </div>
    <a className="primary-button download-button" href={api.downloadUrl(job.id)}><Icon name="download" /> Download ZIP</a>
  </section>;
}

function HistoryRow({ item, onDelete }) {
  return <article className="history-row"><div className="history-favicon"><Icon name="globe" /></div><div className="history-main"><h3>{item.title || item.original_url}</h3><a href={item.original_url} target="_blank" rel="noreferrer">{item.original_url}<Icon name="arrow" /></a></div><div className="history-meta"><Status value={item.status} /><span>{item.pages_downloaded} pages · {item.assets_downloaded} assets</span></div><span className="history-date">{formatDate(item.created_at)}</span>{item.status === "ready" && <a className="row-download" href={api.downloadUrl(item.id)} aria-label="Download archive"><Icon name="download" /></a>}<button className="icon-button delete-button" onClick={() => onDelete(item.id)} aria-label={`Delete ${item.title || "conversion"}`}>×</button></article>;
}

function EmptyState({ onStart }) {
  return <div className="empty-state"><div className="empty-art"><span>◎</span><i>✧</i></div><h3>Your library starts here</h3><p>Save your first website and your offline collection will show up here.</p><button className="text-button" onClick={onStart}>Start your first conversion <span>→</span></button></div>;
}

function HistoryPage({ history, onDelete, onRefresh }) {
  const totalPages = history.reduce((sum, item) => sum + item.pages_downloaded, 0);
  return <section className="content-page"><div className="page-title-row"><div><p className="eyebrow">YOUR LIBRARY</p><h1>Conversion history</h1><p>Every snapshot you’ve made, in one place.</p></div><button className="secondary-button" onClick={onRefresh}>↻ Refresh</button></div><div className="history-summary"><div><span>TOTAL ARCHIVES</span><b>{history.length}</b></div><div><span>PAGES PRESERVED</span><b>{totalPages}</b></div><div><span>READY TO DOWNLOAD</span><b>{history.filter((item) => item.status === "ready").length}</b></div></div>{history.length ? <div className="history-list">{history.map((item) => <HistoryRow key={item.id} item={item} onDelete={onDelete} />)}</div> : <EmptyState onStart={() => window.scrollTo({ top: 0, behavior: "smooth" })} />}</section>;
}

function AboutPage() {
  return <section className="content-page about-page"><div className="page-title-row"><div><p className="eyebrow">A LITTLE MORE RESILIENT</p><h1>How it works</h1><p>A practical snapshot tool, with honest boundaries.</p></div><span className="about-mark">✳</span></div><div className="steps-grid">{[["01", "Enter a public URL", "We validate the URL and confirm that it resolves only to public IP addresses before making requests."], ["02", "Discover what matters", "OfflineWebKit follows same-origin links within your chosen page and depth limits, and checks robots.txt."], ["03", "Build your archive", "Supported assets are saved, local links are rewritten, and a ZIP includes a report of what worked and what may not."]].map(([num, title, copy]) => <article className="step-card" key={num}><span>{num}</span><div className="step-line" /><h2>{title}</h2><p>{copy}</p></article>)}</div><div className="honesty-card"><div className="honesty-icon"><Icon name="shield" /></div><div><h2>A snapshot, not a promise.</h2><p>Websites can depend on live APIs, logins, third-party services, or dynamic code. The compatibility report describes likely limitations; it does not certify complete offline behavior. Only archive websites you’re allowed to copy, and review downloaded code before opening it.</p></div></div></section>;
}

export default App;

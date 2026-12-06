import { useEffect, useMemo, useState } from 'react'
import { Activity, ArrowDownUp, ArrowUpRight, BadgeCheck, BriefcaseBusiness, Building2, CircleAlert, FileCheck2, FilePlus2, FileText, Gauge, LoaderCircle, Search, ShieldAlert, Sparkles, Trash2, Upload, X } from 'lucide-react'

const api = async (path, options = {}) => {
  const response = await fetch(path, options)
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`)
  return data
}
const currencyCode = currency => {
  const raw = String(currency || 'INR').trim()
  const upper = raw.toUpperCase()
  if (/INR|RUPEE|₹|\bRS\.?($|\s)/.test(upper)) return 'INR'
  if (/USD|US DOLLAR/.test(upper) || raw === '$') return 'USD'
  if (/EUR|EURO/.test(upper) || raw === '€') return 'EUR'
  if (/GBP|POUND/.test(upper) || raw === '£') return 'GBP'
  return /^[A-Z]{3}$/.test(upper) ? upper : null
}
const money = (value, currency = 'INR') => {
  if (value == null) return '—'
  const amount = Number(value)
  if (!Number.isFinite(amount)) return String(value)
  const formatter = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })
  const code = currencyCode(currency)
  if (!code) return `${String(currency)} ${formatter.format(amount)}`
  try { return new Intl.NumberFormat('en-IN', { style: 'currency', currency: code, maximumFractionDigits: 2 }).format(amount) }
  catch { return `${String(currency)} ${formatter.format(amount)}` }
}
const display = value => value || 'Not stated'

function App() {
  const [docs, setDocs] = useState([])
  const [selected, setSelected] = useState([])
  const [tab, setTab] = useState('overview')
  const [comparison, setComparison] = useState(null)
  const [analysis, setAnalysis] = useState(null)
  const [requirements, setRequirements] = useState('[\n  {"requirement_id":"REQ-1","description":"Main LT switchgear panel, 415 V, 2500 A, Form 4b","attributes":{"voltage":"415 V","current":"2500 A","form":"Form 4b"}},\n  {"requirement_id":"REQ-2","description":"Power distribution panel, 415 V, 1600 A","attributes":{"voltage":"415 V","current":"1600 A"}},\n  {"requirement_id":"REQ-3","description":"Automatic power factor correction panel, 500 kVAr","attributes":{"capacity":"500 kVAr"}}\n]')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [query, setQuery] = useState('')
  const [activeDocument, setActiveDocument] = useState(null)

  const refresh = async () => setDocs(await api('/api/v1/quotations'))
  useEffect(() => { refresh().catch(e => setError(e.message)) }, [])
  const chosen = useMemo(() => docs.filter(d => selected.includes(d.document_id)), [docs, selected])
  const filtered = docs.filter(d => `${d.vendor_name || ''} ${d.filename}`.toLowerCase().includes(query.toLowerCase()))

  const run = async (name, action) => {
    setBusy(name); setError(''); setNotice('')
    try { const result = await action(); return result }
    catch (e) { setError(e.message); return null }
    finally { setBusy('') }
  }
  const upload = async event => {
    const file = event.target.files?.[0]
    if (!file) return
    const result = await run('upload', () => {
      const data = new FormData(); data.append('file', file)
      return api('/api/v1/quotations/extract', { method: 'POST', body: data })
    })
    if (result) {
      await refresh(); setSelected(current => [...new Set([...current, result.document_id])])
      setNotice(`${result.quotation?.vendor_name?.value || file.name} extracted and saved.`)
      setTab('bids')
    }
    event.target.value = ''
  }
  const compare = async () => {
    const result = await run('compare', () => api('/api/v1/quotations/compare', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document_ids: selected }) }))
    if (result) { setComparison(result); setTab('comparison') }
  }
  const compliance = async () => {
    let parsed
    try { parsed = JSON.parse(requirements) } catch { setError('Requirements must be valid JSON.'); return }
    const result = await run('compliance', () => api('/api/v1/quotations/compliance', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document_ids: selected, requirements: parsed }) }))
    if (result) { setAnalysis(result); setTab('analysis') }
  }
  const risks = async () => {
    const result = await run('risk', () => api('/api/v1/quotations/risks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ document_ids: selected, policy: { max_advance_percent: 30, max_delivery_weeks: 16 } }) }))
    if (result) { setAnalysis(result); setTab('analysis') }
  }
  const deleteDocument = async id => {
    const document = docs.find(row => row.document_id === id)
    if (!window.confirm(`Delete the saved quotation for ${document?.vendor_name || document?.filename || 'this vendor'}? This cannot be undone.`)) return
    const result = await run('delete', () => api(`/api/v1/quotations/${id}`, { method: 'DELETE' }))
    if (result) {
      setDocs(current => current.filter(row => row.document_id !== id))
      setSelected(current => current.filter(selectedId => selectedId !== id))
      if (activeDocument?.document_id === id) setActiveDocument(null)
      setNotice('Saved quotation deleted. Existing comparison and analysis snapshots are unchanged.')
    }
  }

  const nav = [
    { id: 'overview', label: 'Overview', icon: Gauge },
    { id: 'bids', label: 'Vendor bids', icon: FileText, count: docs.length },
    { id: 'comparison', label: 'Bid comparison', icon: ArrowDownUp },
    { id: 'analysis', label: 'Agent findings', icon: Sparkles },
  ]

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><img className="brand-logo" src="/procureiq-logo.png" alt="ProcureIQ" /></div>
      <div className="workspace-switch"><div className="workspace-icon"><Building2 size={17}/></div><div><small>HACKATHON DEMO</small><b>Kaya AI Grand Challenge</b></div></div>
      <div className="nav-label">PROCUREMENT</div>
      <nav>{nav.map(item => <button key={item.id} className={`nav-item ${tab === item.id ? 'active' : ''}`} onClick={() => setTab(item.id)}><item.icon size={17}/><span>{item.label}</span>{item.count != null && <em>{item.count}</em>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="cat-corner"><img className="mascot-gif" src="/procureiq-mascot.gif" alt="Animated cat looking around with clouds"/></div></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="breadcrumb">ProcureIQ <span>/</span> <b>Construction procurement demo</b></div><div className="top-actions"><div className="system-pill"><span/> System operational</div></div></header>
      <div className="page-wrap">
        <div className="page-heading"><div><div className="eyebrow"><BriefcaseBusiness size={13}/> PROCUREMENT INTELLIGENCE</div><h1>{tab === 'overview' ? 'Bid workspace' : tab === 'bids' ? 'Vendor bids' : tab === 'comparison' ? 'Bid comparison' : 'Agent findings'}</h1><p>Extract, verify and compare quotations with traceable evidence.</p></div><label className={`primary-button ${busy === 'upload' ? 'disabled' : ''}`}><Upload size={16}/>{busy === 'upload' ? 'Extracting…' : 'Upload quotation'}<input id="pdf-input-proxy" type="file" accept="application/pdf,.pdf" onChange={upload} disabled={!!busy}/></label></div>

        {error && <div className="toast error"><CircleAlert size={16}/><span>{error}</span><button onClick={() => setError('')}><X size={15}/></button></div>}
        {notice && <div className="toast success"><BadgeCheck size={16}/><span>{notice}</span><button onClick={() => setNotice('')}><X size={15}/></button></div>}

        {tab === 'overview' && <>
          <div className="hero-card"><div className="hero-content"><div className="hero-kicker"><Sparkles size={14}/> TOOLS FOR THE PEOPLE WHO BUILD</div><h2>A clearer view<br/><span>of every bid.</span></h2><p>Bring supplier quotes into one place. Check the details, weigh the trade-offs, and keep the source document close at hand.</p><div className="hero-actions"><button className="hero-button" onClick={() => document.getElementById('pdf-input-proxy')?.click()}>Add a quotation <ArrowUpRight size={16}/></button><span><ShieldAlert size={14}/> Human review stays in the loop</span></div></div><div className="hero-illustration" aria-hidden="true"><div className="paper-sheet sheet-back"/><div className="paper-sheet sheet-main"><div className="paper-top"><span>VENDOR QUOTATION</span><BadgeCheck size={15}/></div><strong>Switchgear package</strong><div className="paper-line"><span>Technical details</span><i/></div><div className="paper-line"><span>Price checked</span><i/></div><div className="paper-line"><span>Delivery terms</span><i/></div><div className="paper-footer"><span>3 items reviewed</span><b>Evidence attached</b></div></div><div className="paper-note"><span><FileCheck2 size={14}/></span><div><b>Ready for review</b><small>Every finding has a source</small></div></div></div></div>
          <div className="metric-grid"><Metric icon={FileText} label="Saved quotations" value={docs.length} caption="Ready to compare"/><Metric icon={ArrowDownUp} label="Selected for review" value={selected.length} caption="Choose vendor bids below"/><Metric icon={Activity} label="Workflows" value="3" caption="Extract · compare · analyze"/></div>
          <div className="section-heading"><div><h2>Recent vendor bids</h2><p>Saved quotations in this workspace</p></div><button className="text-button" onClick={() => setTab('bids')}>View all <ArrowUpRight size={14}/></button></div>
          <BidTable docs={docs.slice(0, 5)} selected={selected} onToggle={toggleSelected(setSelected)} onOpen={openDocument(setError, setNotice, setTab, setActiveDocument)} onDelete={deleteDocument}/>
          <div className="bottom-panels"><div className="panel next-panel"><div className="panel-icon"><Sparkles size={17}/></div><div><b>Need a technical check?</b><p>Give the compliance agent your project requirements and review the evidence behind each finding.</p></div><button onClick={() => {setTab('bids'); setNotice('Select one or more bids, then choose Technical compliance.') }}>Explore <ArrowUpRight size={14}/></button></div><div className="panel principle"><span className="principle-label">BUILT FOR TRACEABILITY</span><b>Source facts stay separate from computed values.</b><p>Every extracted field keeps its page evidence. Financial checks use deterministic calculations.</p></div></div>
        </>}

        {tab === 'bids' && <>
          <div className="toolbar"><div className="search-box"><Search size={16}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search vendor or document"/></div><div className="toolbar-meta">{chosen.length} selected <span>·</span> {docs.length} total</div></div>
          <BidTable docs={filtered} selected={selected} onToggle={toggleSelected(setSelected)} onOpen={openDocument(setError, setNotice, setTab, setActiveDocument)} onDelete={deleteDocument}/>
          <div className="selection-bar"><div><b>{chosen.length} bids selected</b><small>Select at least two for a comparison.</small></div><div className="selection-actions"><button className="secondary-button" disabled={!selected.length || !!busy} onClick={risks}>{busy === 'risk' ? <LoaderCircle className="spin" size={15}/> : <ShieldAlert size={15}/>} Commercial risk review</button><button className="secondary-button" disabled={!selected.length || !!busy} onClick={() => document.getElementById('requirements-box')?.scrollIntoView({ behavior: 'smooth' })}><FileCheck2 size={15}/> Technical compliance</button><button className="primary-button" disabled={selected.length < 2 || !!busy} onClick={compare}>{busy === 'compare' ? <LoaderCircle className="spin" size={15}/> : <ArrowDownUp size={15}/>} Compare bids</button></div></div>
          <div id="requirements-box" className="panel requirements-panel"><div><div className="panel-icon"><BadgeCheck size={17}/></div></div><div className="requirements-content"><b>Technical requirements</b><p>Provide requirements as JSON. Each entry needs an id and description; structured attributes improve the check.</p><textarea value={requirements} onChange={e => setRequirements(e.target.value)} spellCheck="false"/><button className="secondary-button" disabled={!selected.length || !!busy} onClick={compliance}>{busy === 'compliance' ? <LoaderCircle className="spin" size={15}/> : <Sparkles size={15}/>} Run compliance review</button></div></div>
        </>}

        {tab === 'comparison' && <ComparisonView comparison={comparison} onBack={() => setTab('bids')}/>}
        {tab === 'analysis' && <AnalysisView analysis={analysis} onBack={() => setTab('bids')}/>}
        <footer><span>ProcureIQ <i>·</i> Kaya AI Grand Challenge · Track 03</span><span>AI extracts. Deterministic code verifies. People decide.</span></footer>
      </div>
      {activeDocument && <DocumentModal document={activeDocument} onClose={() => setActiveDocument(null)}/>}
    </main>
  </div>

  function toggleSelected(setter) { return id => setter(curr => curr.includes(id) ? curr.filter(x => x !== id) : [...curr, id]) }
  function openDocument(setError, setNotice, setTab, setActiveDocument) { return async id => {
    try { const d = await api(`/api/v1/quotations/${id}`); setActiveDocument(d); setNotice(''); setTab('bids') }
    catch (e) { setError(e.message) }
  }}
}

function Metric({ icon: Icon, label, value, caption }) { return <div className="metric-card"><div className="metric-icon"><Icon size={17}/></div><div className="metric-copy"><small>{label}</small><strong>{value}</strong><span>{caption}</span></div><div className="metric-spark"><i/><i/><i/><i/><i/><i/></div></div> }

function DocumentModal({ document, onClose }) {
  const q = document.quotation
  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}><section className="document-modal"><header><div><span className="eyebrow">SAVED QUOTATION · {document.status}</span><h2>{q?.vendor_name?.value || document.filename}</h2><p>{document.filename} · {q?.quotation_number?.value || 'Quotation number not stated'}</p></div><button className="icon-button" onClick={onClose}><X size={18}/></button></header>{!q ? <p className="modal-empty">This document has text extraction only; no quotation data was saved.</p> : <><div className="validation-row"><span className={document.evidence_validation?.valid ? 'validation-pass' : 'validation-review'}><BadgeCheck size={14}/> Evidence {document.evidence_validation?.valid ? 'validated' : 'needs review'}</span><span className={document.financial_validation?.valid ? 'validation-pass' : 'validation-review'}><Activity size={14}/> Financials {document.financial_validation?.valid ? 'validated' : 'needs review'}</span></div><div className="modal-facts"><Fact label="Quotation date" value={q.quotation_date?.value}/><Fact label="Currency" value={q.currency?.value}/><Fact label="Subtotal" value={q.subtotal?.value}/><Fact label="Tax" value={q.tax?.value}/><Fact label="Grand total" value={q.total_amount?.value}/><Fact label="Delivery" value={q.delivery_time?.value}/><Fact label="Payment terms" value={q.payment_terms?.value}/><Fact label="Warranty" value={q.warranty?.value}/></div><h3>Line items</h3><div className="modal-items">{(q.items || []).map((item,i)=><div key={i}><b>{i+1}. {item.description?.value || 'Description missing'}</b><span>{item.quantity?.value || '—'} {item.unit?.value || ''} × {item.unit_price?.value || '—'} = {item.total_price?.value || '—'}</span>{item.description?.evidence && <details><summary>Evidence · page {item.description.evidence.page_number}</summary><q>{item.description.evidence.supporting_text}</q></details>}</div>)}</div>{document.financial_validation?.errors?.length > 0 && <div className="notice-panel"><CircleAlert size={16}/><div><b>Financial validation findings</b>{document.financial_validation.errors.map((x,i)=><p key={i}>{x}</p>)}</div></div>}</>}</section></div>
}
function Fact({label,value}) { return <div><small>{label}</small><b>{display(value)}</b></div> }

function BidTable({ docs, selected, onToggle, onOpen, onDelete }) {
  if (!docs.length) return <div className="empty-state"><div className="empty-icon"><FilePlus2 size={22}/></div><b>No quotations yet</b><p>Upload a vendor quotation PDF to start a bid review.</p></div>
  return <div className="table-card"><div className="table-scroll"><table><thead><tr><th className="check-col"></th><th>VENDOR / DOCUMENT</th><th>STATUS</th><th>QUOTATION</th><th>ADDED</th><th>ACTIONS</th></tr></thead><tbody>{docs.map(doc => <tr key={doc.document_id} className={selected.includes(doc.document_id) ? 'row-selected' : ''}><td><input className="check" type="checkbox" checked={selected.includes(doc.document_id)} onChange={() => onToggle(doc.document_id)}/></td><td><button className="vendor-cell" onClick={() => onOpen(doc.document_id)}><span className="vendor-logo">{(doc.vendor_name || doc.filename || 'V').slice(0, 1).toUpperCase()}</span><span><b>{doc.vendor_name || doc.filename}</b><small>{doc.filename}</small></span></button></td><td><span className={`status-badge ${doc.status === 'extracted' ? 'status-ok' : ''}`}><i/>{doc.status}</span></td><td className="mono">{doc.quotation_number || '—'}</td><td>{new Date(doc.created_at).toLocaleDateString()}</td><td className="row-actions"><button className="row-arrow" title="View quotation" aria-label="View quotation" onClick={() => onOpen(doc.document_id)}><ArrowUpRight size={15}/></button><button className="delete-button" title="Delete vendor bill" aria-label={`Delete ${doc.vendor_name || doc.filename}`} onClick={() => onDelete(doc.document_id)}><Trash2 size={15}/></button></td></tr>)}</tbody></table></div></div>
}

function ComparisonView({ comparison, onBack }) {
  if (!comparison) return <div className="empty-state"><div className="empty-icon"><ArrowDownUp size={22}/></div><b>No comparison loaded</b><p>Choose saved bids and run a comparison.</p><button className="secondary-button" onClick={onBack}>Go to vendor bids</button></div>
  const financial = comparison.financial_comparison
  return <div className="results-stack comparison-view"><div className="result-banner"><div className="result-icon"><ArrowDownUp size={19}/></div><div><span className="eyebrow">COMPARISON COMPLETE · {comparison.vendors.length} VENDORS</span><h2>Bid trade-offs at a glance</h2><p>{comparison.summary}</p></div><span className="result-id">{comparison.comparison_id.slice(0, 8)}</span></div>
    <div className="financial-grid">{financial.vendors.map(v => <div className="financial-card" key={v.vendor.vendor_index}><span>{v.vendor.vendor_name || `Vendor ${v.vendor.vendor_index + 1}`}</span><strong>{money(v.total_amount, v.currency || 'INR')}</strong><small>Subtotal {money(v.subtotal, v.currency || 'INR')} · Tax {money(v.tax, v.currency || 'INR')}</small></div>)}<div className="financial-card spread"><span>Total quotation spread</span><strong>{money(financial.total_amount_difference, financial.vendors[0]?.currency || 'INR')}</strong><small>Stated totals only · no ranking recommendation</small></div></div>
    <div className="section-heading"><div><h2>Line item comparison</h2><p>Matched by description and technical attributes, independent of item order.</p></div><span className="legend"><i className="match-dot"/> Matched <i className="review-dot"/> Review</span></div>
    <div className="table-card"><div className="table-scroll"><table><thead><tr><th>ITEM GROUP</th><th>MATCH</th><th>QUOTED ITEMS</th><th>UNIT PRICE SPREAD</th><th>LINE TOTAL SPREAD</th></tr></thead><tbody>{comparison.item_comparisons.map(row => <tr key={row.group_id}><td className="mono">{row.group_id}</td><td><span className={`match-badge ${row.status}`}>{row.status.replace('_', ' ')}</span><small className="match-score">{row.similarity == null ? 'No match score' : `${Math.round(row.similarity * 100)}% similarity`}</small></td><td><div className="quote-list">{row.sources.map((s, i) => <div key={i}><b>{s.description || 'Description missing'}</b><small>{comparison.vendors[s.vendor_index]?.vendor_name || `Vendor ${s.vendor_index + 1}`}: {row.prices[i]?.quantity || '—'} {row.prices[i]?.unit || ''} @ {money(row.prices[i]?.unit_price, financial.vendors[s.vendor_index]?.currency || 'INR')}</small>{s.description_evidence && <details><summary>Source · page {s.description_evidence.page_number}</summary><q>{s.description_evidence.supporting_text}</q></details>}</div>)}</div></td><td>{money(row.unit_price_difference, financial.vendors[0]?.currency || 'INR')}{row.unit_price_percentage_difference != null && <small>{Number(row.unit_price_percentage_difference).toFixed(1)}% of lower quote</small>}</td><td>{money(row.line_total_difference, financial.vendors[0]?.currency || 'INR')}{row.price_comparison_note && <small>{row.price_comparison_note}</small>}</td></tr>)}</tbody></table></div></div>
    <div className="section-heading"><div><h2>Commercial terms</h2><p>Original wording is preserved; parsed values are shown where available.</p></div></div><div className="commercial-grid">{comparison.commercial_comparisons.map(field => <div className="commercial-card" key={field.field}><b>{field.field === 'exclusions' ? 'Quotation Exclusions' : field.field.replaceAll('_', ' ')}</b>{field.values.map((entry, i) => <div className="term-row" key={i}><span>{entry.vendor.vendor_name || `Vendor ${entry.vendor.vendor_index + 1}`}</span><p>{display(entry.value)}</p>{entry.evidence && <details><summary>Evidence · page {entry.evidence.page_number}</summary><q>{entry.evidence.supporting_text}</q></details>}</div>)}</div>)}</div>
    {(comparison.matching_uncertainties.length || comparison.missing_information.length || comparison.validation_warnings.length) ? <div className="notice-panel"><CircleAlert size={17}/><div><b>Items to review</b>{[...comparison.matching_uncertainties, ...comparison.missing_information, ...comparison.validation_warnings].map((x, i) => <p key={i}>{x}</p>)}</div></div> : null}
  </div>
}

function AnalysisView({ analysis, onBack }) {
  if (!analysis) return <div className="empty-state"><div className="empty-icon"><Sparkles size={22}/></div><b>No agent findings loaded</b><p>Run a technical compliance or commercial risk review from Vendor bids.</p><button className="secondary-button" onClick={onBack}>Go to vendor bids</button></div>
  const isCompliance = analysis.kind === 'compliance'
  return <div className="results-stack analysis-view"><div className="result-banner"><div className="result-icon"><Sparkles size={19}/></div><div><span className="eyebrow">{isCompliance ? 'COMPLIANCE AGENT' : 'PROCUREMENT RISK AGENT'}</span><h2>{isCompliance ? 'Technical review' : 'Commercial risk review'}</h2><p>{analysis.summary}</p></div></div><div className="finding-list">{analysis.findings.map((f, i) => <div className="finding-card" key={i}><div className={`finding-mark ${f.status || f.severity}`}><CircleAlert size={17}/></div><div className="finding-body"><div className="finding-top"><b>{isCompliance ? f.requirement : f.risk.replaceAll('_', ' ')}</b><span className={`match-badge ${f.status || f.severity}`}>{(f.status || f.severity).replace('_', ' ')}</span></div><small>{f.vendor_name || 'Vendor'}</small><p>{f.rationale || f.explanation}</p>{f.explanation && f.rationale && <p>{f.explanation}</p>}{f.source_description && <blockquote>{f.source_description}</blockquote>}{f.source_text && <blockquote>{f.source_text}</blockquote>}{f.evidence_text && <details open><summary>Evidence · page {f.evidence_page || '—'}</summary><q>{f.evidence_text}</q></details>}</div></div>)}{!analysis.findings.length && <div className="empty-state"><BadgeCheck size={24}/><b>No findings under this policy</b><p>That does not establish that every quotation condition is risk-free.</p></div>}</div>{analysis.limitations && <div className="notice-panel"><CircleAlert size={17}/><div><b>Review limits</b>{analysis.limitations.map((x, i) => <p key={i}>{x}</p>)}</div></div>}</div>
}

export default App

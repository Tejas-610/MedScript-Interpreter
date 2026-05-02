import { useState, useEffect } from "react"
import jsPDF from "jspdf"
import autoTable from "jspdf-autotable"

export default function UploadCard({ baseUrl }) {
  const [file,      setFile]      = useState(null)
  const [preview,   setPreview]   = useState(null)
  const [result,    setResult]    = useState(null)
  const [loading,   setLoading]   = useState(false)
  const [error,     setError]     = useState(null)
  const [history,   setHistory]   = useState([])
  const [activeTab, setActiveTab] = useState("scan")

  useEffect(() => {
    const saved = localStorage.getItem("medscript_history")
    if (saved) setHistory(JSON.parse(saved))
  }, [])

  function saveToHistory(data) {
    const entry = {
      id:           Date.now(),
      date:         new Date().toLocaleString(),
      medicines:    data.medicines,
      interactions: data.interactions,
      confidence:   data.confidence,
    }
    const updated = [entry, ...history].slice(0, 10)
    setHistory(updated)
    localStorage.setItem("medscript_history", JSON.stringify(updated))
  }

  function handleFile(e) {
    const f = e.target.files[0]
    if (!f) return
    setFile(f); setPreview(URL.createObjectURL(f))
    setResult(null); setError(null)
  }

  async function handleSubmit() {
    if (!file) return
    setLoading(true); setError(null)
    try {
      const form = new FormData()
      form.append("file", file)
      const res = await fetch(`${baseUrl}/interpret`, { method:"POST", body:form })
      if (!res.ok) { const e = await res.json(); throw new Error(e.detail||"Server error") }
      const data = await res.json()
      setResult(data)
      saveToHistory(data)
    } catch(e) {
      setError(e.message||"Could not reach backend.")
    } finally {
      setLoading(false)
    }
  }

  function reset() {
    setFile(null); setPreview(null); setResult(null); setError(null)
  }

  // STEP 8: Improved PDF export
  function exportPDF() {
    if (!result) return
    const doc  = new jsPDF()
    const now  = new Date().toLocaleString()
    const W    = 210

    // ── Header bar ────────────────────────────────────────────────────────
    doc.setFillColor(14,165,233)
    doc.rect(0,0,W,30,"F")
    doc.setTextColor(255,255,255)
    doc.setFontSize(20); doc.setFont("helvetica","bold")
    doc.text("MedScript Interpreter",14,14)
    doc.setFontSize(9);  doc.setFont("helvetica","normal")
    doc.text("AI-Powered Prescription Report",14,22)
    doc.text(`Generated: ${now}`, W-14, 22, { align:"right" })

    // ── Prescription header box ───────────────────────────────────────────
    doc.setTextColor(0,0,0)
    doc.setFillColor(248,250,252)
    doc.roundedRect(14,36,W-28,26,2,2,"F")
    doc.setDrawColor(226,232,240)
    doc.roundedRect(14,36,W-28,26,2,2)
    doc.setFontSize(7); doc.setTextColor(100,116,139)
    doc.text("PRESCRIPTION HEADER",18,43)
    doc.setFontSize(8.5); doc.setTextColor(30,41,59)
    const headerLines = (result.raw_text||"").split("\n").slice(0,3)
    headerLines.forEach((l,i) => doc.text(l.substring(0,80), 18, 50+i*5))

    // ── Confidence summary ────────────────────────────────────────────────
    const avgConf = result.medicines?.length
      ? Math.round(result.medicines.reduce((a,m) => a+m.confidence,0) / result.medicines.length)
      : 0
    doc.setFillColor(240,249,255)
    doc.roundedRect(14,67,W-28,12,2,2,"F")
    doc.setFontSize(8); doc.setTextColor(14,116,144)
    doc.text(
      `Medicines found: ${result.total_found}   |   Avg confidence: ${avgConf}%   |   OCR quality: ${Math.round((result.ocr_conf||0)*100)}%`,
      W/2, 75, { align:"center" }
    )

    // ── Medicines table ───────────────────────────────────────────────────
    doc.setFontSize(11); doc.setFont("helvetica","bold")
    doc.setTextColor(15,23,42)
    doc.text("Extracted Medicines", 14, 87)

    autoTable(doc, {
      startY: 91,
      head:   [["Medicine","Dosage","Frequency","Route","Conf %","Notes"]],
      body:   result.medicines.map(m => [
        m.name,
        m.dosage    || "—",
        m.frequency || "—",
        m.route     || "Oral",
        `${m.confidence}%`,
        [
          m.used_typical_dose ? "Std dose" : "",
          m.used_typical_freq ? "Std freq" : "",
          m.auto_corrected    ? "Auto-fixed" : "",
        ].filter(Boolean).join(", ") || "—",
      ]),
      headStyles: {
        fillColor:[14,165,233], textColor:[255,255,255],
        fontStyle:"bold", fontSize:8,
      },
      bodyStyles:          { fontSize:8, textColor:[30,41,59] },
      alternateRowStyles:  { fillColor:[240,249,255] },
      columnStyles: {
        4: { halign:"center" },
        5: { textColor:[100,116,139], fontSize:7 },
      },
    })

    // ── Confidence reason block ───────────────────────────────────────────
    let y = doc.lastAutoTable.finalY + 8
    doc.setFontSize(9); doc.setFont("helvetica","bold")
    doc.setTextColor(15,23,42)
    doc.text("Confidence Breakdown", 14, y)
    y += 5
    result.medicines.forEach(m => {
      doc.setFont("helvetica","bold"); doc.setFontSize(8)
      doc.setTextColor(30,41,59)
      doc.text(`${m.name} (${m.confidence}%):`, 16, y)
      doc.setFont("helvetica","normal"); doc.setTextColor(100,116,139)
      const lines = doc.splitTextToSize(m.confidence_reason||"", 170)
      doc.text(lines[0], 16, y+5)
      y += 12
      if (y > 260) { doc.addPage(); y = 20 }
    })

    // ── Drug interactions ─────────────────────────────────────────────────
    y += 4
    doc.setFont("helvetica","bold"); doc.setFontSize(10)
    doc.setTextColor(15,23,42)
    doc.text("Drug Interaction Alerts", 14, y)
    y += 6

    const sevColors = {
      severe:   [254,242,242],
      moderate: [255,251,235],
      mild:     [240,253,244],
    }

    if (!result.interactions || result.interactions.length === 0) {
      doc.setFillColor(240,253,244)
      doc.roundedRect(14, y, W-28, 10, 2, 2, "F")
      doc.setFontSize(8); doc.setFont("helvetica","normal")
      doc.setTextColor(22,101,52)
      doc.text("✓ No interactions found between detected medicines", W/2, y+7, { align:"center" })
      y += 14
    } else {
      result.interactions.forEach(item => {
        if (y > 265) { doc.addPage(); y = 20 }
        const col = sevColors[item.severity] || sevColors.mild
        doc.setFillColor(...col)
        doc.roundedRect(14, y, W-28, 16, 2, 2, "F")
        doc.setFontSize(8.5); doc.setFont("helvetica","bold"); doc.setTextColor(30,41,59)
        doc.text(
          `${item.drug_a} + ${item.drug_b}  [${item.severity.toUpperCase()}]`,
          18, y+7
        )
        doc.setFont("helvetica","normal"); doc.setFontSize(7.5)
        doc.setTextColor(55,65,81)
        const lines = doc.splitTextToSize(item.message, 170)
        doc.text(lines[0], 18, y+13)
        y += 20
      })
    }

    // ── Footer ────────────────────────────────────────────────────────────
    const pageCount = doc.getNumberOfPages()
    for (let i = 1; i <= pageCount; i++) {
      doc.setPage(i)
      doc.setDrawColor(226,232,240)
      doc.line(14, 287, W-14, 287)
      doc.setFontSize(7); doc.setTextColor(148,163,184)
      doc.text(
        "MedScript Interpreter · AI-Powered · Not a substitute for professional medical advice",
        W/2, 292, { align:"center" }
      )
      doc.text(`Page ${i} of ${pageCount}`, W-14, 292, { align:"right" })
    }

    doc.save(`MedScript_${Date.now()}.pdf`)
  }

  return (
    <div style={s.card}>

      {/* Tab bar */}
      <div style={s.tabBar}>
        <button
          style={{ ...s.tab, ...(activeTab==="scan"    ? s.tabActive : {}) }}
          onClick={() => setActiveTab("scan")}
        >
          Scan Prescription
        </button>
        <button
          style={{ ...s.tab, ...(activeTab==="history" ? s.tabActive : {}) }}
          onClick={() => setActiveTab("history")}
        >
          History {history.length > 0 && (
            <span style={s.histBadge}>{history.length}</span>
          )}
        </button>
      </div>

      {/* ── SCAN TAB ── */}
      {activeTab === "scan" && <>

        {!result && <>
          <label style={s.dropzone}>
            {preview
              ? <img src={preview} alt="preview" style={s.preview} />
              : <div style={s.ph}>
                  <div style={s.icon}>↑</div>
                  <p style={s.pt}>Click to upload prescription</p>
                  <p style={s.ps}>JPG, PNG, WEBP supported</p>
                </div>
            }
            <input type="file" accept="image/*" onChange={handleFile}
                   style={{ display:"none" }} />
          </label>
          {error && <p style={s.err}>{error}</p>}
          <div style={s.row}>
            {file && <button onClick={reset} style={s.sec}>Clear</button>}
            <button
              onClick={handleSubmit}
              disabled={!file||loading}
              style={{ ...s.pri, flex:1, opacity: file&&!loading ? 1 : 0.45 }}
            >
              {loading ? "Interpreting... (may take 30s)" : "Interpret Prescription →"}
            </button>
          </div>
        </>}

        {result && (
          <div style={{ display:"flex", flexDirection:"column", gap:20 }}>

            {/* Top bar */}
            <div style={{ display:"flex", justifyContent:"space-between",
                          alignItems:"center", flexWrap:"wrap", gap:8 }}>
              <span style={s.badge}>
                ✓ Prescription Read — {result.total_found} medicine(s) found
              </span>
              <div style={{ display:"flex", gap:8 }}>
                <button onClick={exportPDF} style={s.pdfBtn}>Export PDF</button>
                <button onClick={reset}     style={s.sec}>Upload Another</button>
              </div>
            </div>

            <Section title="Prescription Header">
              <pre style={s.raw}>{result.raw_text || "No header extracted"}</pre>
            </Section>

            {result.med_lines && (
              <Section title="Detected Medicine Lines (OCR)">
                <pre style={{ ...s.raw, background:"#f0fdf4", borderColor:"#bbf7d0" }}>
                  {result.med_lines}
                </pre>
              </Section>
            )}

            <Section title={`Extracted Medicines (${result.medicines?.length||0})`}>
              {result.medicines?.length > 0
                ? result.medicines.map((m,i) => <MedCard key={i} med={m} />)
                : <p style={{ fontSize:13, color:"#94a3b8" }}>No medicines detected.</p>
              }
            </Section>

            <Section title={`Drug Interaction Alerts (${result.interactions?.length||0})`}>
              {!result.interactions || result.interactions.length === 0
                ? <div style={iStyles.safe}>
                    <span style={iStyles.safeIcon}>✓</span>
                    <span style={iStyles.safeText}>
                      No interactions found between detected medicines
                    </span>
                  </div>
                : result.interactions.map((item,i) => (
                    <InteractionCard key={i} item={item} />
                  ))
              }
            </Section>

            <Section title="Confidence Scores">
              <ConfBar label="Overall confidence" value={result.confidence} />
              <ConfBar label="OCR quality"        value={result.ocr_conf}  />
            </Section>

          </div>
        )}
      </>}

      {/* ── HISTORY TAB ── */}
      {activeTab === "history" && (
        <div style={{ display:"flex", flexDirection:"column", gap:12 }}>
          {history.length === 0
            ? <div style={{ textAlign:"center", padding:"2rem",
                            color:"#94a3b8", fontSize:14 }}>
                No prescriptions scanned yet.
              </div>
            : history.map(entry => (
                <HistoryCard
                  key={entry.id}
                  entry={entry}
                  onView={() => {
                    setResult({
                      ...entry,
                      total_found: entry.medicines.length,
                      raw_text:"", med_lines:"", ocr_conf:0,
                    })
                    setActiveTab("scan")
                  }}
                />
              ))
          }
          {history.length > 0 && (
            <button
              style={{ ...s.sec, alignSelf:"center", marginTop:8 }}
              onClick={() => {
                setHistory([])
                localStorage.removeItem("medscript_history")
              }}
            >
              Clear History
            </button>
          )}
        </div>
      )}
    </div>
  )
}


// ── Sub-components ─────────────────────────────────────────────────────────

function Section({ title, children }) {
  return (
    <div>
      <p style={{ fontSize:11, fontWeight:600, color:"#64748b",
                  textTransform:"uppercase", letterSpacing:"0.06em",
                  margin:"0 0 10px" }}>
        {title}
      </p>
      {children}
    </div>
  )
}

// STEP 6: Low-confidence highlight + badges + reason
function MedCard({ med }) {
  const conf     = med.confidence || 0
  const confColor = conf > 70 ? "#16a34a" : conf > 40 ? "#d97706" : "#dc2626"
  const isLow    = conf < 60

  return (
    <div style={{
      background:   isLow ? "#fffbeb" : "#f8fafc",
      border:       `1px solid ${isLow ? "#fed7aa" : "#e2e8f0"}`,
      borderRadius: 12, padding:"14px 16px", marginBottom:10,
    }}>
      <div style={{ display:"flex", justifyContent:"space-between",
                    alignItems:"flex-start", marginBottom:8 }}>
        <div style={{ display:"flex", alignItems:"center", gap:8, flexWrap:"wrap" }}>
          <span style={{ fontSize:15, fontWeight:600, color:"#0f172a" }}>
            {med.name}
          </span>
          {med.auto_corrected && (
            <span style={badge("#ede9fe","#6d28d9")}>Auto-corrected</span>
          )}
          {med.used_typical_dose && (
            <span style={badge("#fef3c7","#92400e")}>Std dose</span>
          )}
          {med.used_typical_freq && (
            <span style={badge("#fef3c7","#92400e")}>Std freq</span>
          )}
          {isLow && (
            <span style={badge("#fee2e2","#991b1b")}>Verify manually</span>
          )}
        </div>
        <span style={{ fontSize:11, color:confColor, fontWeight:600, whiteSpace:"nowrap" }}>
          {conf}%
        </span>
      </div>

      <div style={{ display:"flex", flexWrap:"wrap", gap:8, marginBottom:8 }}>
        {med.dosage       && <Tag label="Dose"     value={med.dosage} />}
        {med.tablet_count && <Tag label="Qty"      value={med.tablet_count} />}
        {med.frequency    && <Tag label="Freq"     value={med.frequency} />}
        {med.duration     && <Tag label="Duration" value={med.duration} />}
        {med.route        && <Tag label="Route"    value={med.route} />}
      </div>

      {/* STEP 4: Confidence reason */}
      {med.confidence_reason && (
        <p style={{ fontSize:11, color:"#64748b", margin:"0 0 4px",
                    fontStyle:"italic", lineHeight:1.5 }}>
          {med.confidence_reason}
        </p>
      )}
      <p style={{ fontSize:11, color:"#94a3b8", margin:0 }}>
        Raw: "{med.raw_line}"
      </p>
    </div>
  )
}

function badge(bg, color) {
  return {
    fontSize:10, background:bg, color,
    padding:"2px 7px", borderRadius:99, fontWeight:600,
  }
}

function Tag({ label, value }) {
  return (
    <div style={{ display:"flex", gap:5, alignItems:"center",
                  background:"#fff", border:"1px solid #e2e8f0",
                  borderRadius:8, padding:"4px 10px" }}>
      <span style={{ fontSize:11, color:"#94a3b8" }}>{label}</span>
      <span style={{ fontSize:12, fontWeight:500, color:"#0f172a" }}>{value}</span>
    </div>
  )
}

function ConfBar({ label, value }) {
  const pct   = typeof value === "number" && value <= 1
    ? Math.round(value * 100) : Math.round(value)
  const color = pct > 70 ? "#22c55e" : pct > 40 ? "#f59e0b" : "#ef4444"
  return (
    <div style={{ marginBottom:10 }}>
      <div style={{ display:"flex", justifyContent:"space-between", marginBottom:5 }}>
        <span style={{ fontSize:13, color:"#64748b" }}>{label}</span>
        <span style={{ fontSize:13, fontWeight:600, color }}>{pct}%</span>
      </div>
      <div style={{ background:"#e2e8f0", borderRadius:99, height:7 }}>
        <div style={{ width:`${pct}%`, height:7, background:color,
                      borderRadius:99, transition:"width 0.6s ease" }} />
      </div>
    </div>
  )
}

function InteractionCard({ item }) {
  const colors = {
    severe:   { bg:"#fef2f2", border:"#fecaca", badge:"#fee2e2",
                badgeText:"#991b1b", icon:"#dc2626", label:"Severe" },
    moderate: { bg:"#fffbeb", border:"#fed7aa", badge:"#fef3c7",
                badgeText:"#92400e", icon:"#d97706", label:"Moderate" },
    mild:     { bg:"#f0fdf4", border:"#bbf7d0", badge:"#dcfce7",
                badgeText:"#166534", icon:"#16a34a", label:"Mild" },
  }
  const c = colors[item.severity] || colors.mild
  return (
    <div style={{ background:c.bg, border:`1px solid ${c.border}`,
                  borderRadius:12, padding:"14px 16px", marginBottom:10 }}>
      <div style={{ display:"flex", justifyContent:"space-between",
                    alignItems:"flex-start", marginBottom:8 }}>
        <div style={{ display:"flex", alignItems:"center", gap:8 }}>
          <span style={{ fontSize:16, color:c.icon }}>
            {item.severity==="severe" ? "⚠" : item.severity==="moderate" ? "!" : "ℹ"}
          </span>
          <span style={{ fontSize:14, fontWeight:600, color:"#0f172a" }}>
            {item.drug_a} + {item.drug_b}
          </span>
        </div>
        <span style={{ fontSize:11, background:c.badge, color:c.badgeText,
                       padding:"3px 10px", borderRadius:99, fontWeight:600 }}>
          {c.label}
        </span>
      </div>
      <p style={{ fontSize:13, color:"#374151", lineHeight:1.6, margin:0 }}>
        {item.message}
      </p>
    </div>
  )
}

function HistoryCard({ entry, onView }) {
  const sevCount = entry.interactions?.filter(i => i.severity==="severe").length  || 0
  const modCount = entry.interactions?.filter(i => i.severity==="moderate").length || 0
  const avgConf  = entry.medicines?.length
    ? Math.round(entry.medicines.reduce((a,m) => a+m.confidence,0) / entry.medicines.length)
    : Math.round((entry.confidence||0)*100)

  return (
    <div style={{ background:"#f8fafc", border:"1px solid #e2e8f0",
                  borderRadius:12, padding:"14px 16px" }}>
      <div style={{ display:"flex", justifyContent:"space-between",
                    alignItems:"flex-start", marginBottom:8 }}>
        <div>
          <p style={{ fontSize:13, fontWeight:600, color:"#0f172a", margin:0 }}>
            {entry.medicines?.length||0} medicine(s) found
          </p>
          <p style={{ fontSize:11, color:"#94a3b8", margin:"2px 0 0" }}>
            {entry.date}
          </p>
        </div>
        <div style={{ display:"flex", gap:6, flexWrap:"wrap", justifyContent:"flex-end" }}>
          {sevCount > 0 && (
            <span style={{ fontSize:11, background:"#fee2e2", color:"#991b1b",
                           padding:"2px 8px", borderRadius:99, fontWeight:600 }}>
              ⚠ {sevCount} severe
            </span>
          )}
          {modCount > 0 && (
            <span style={{ fontSize:11, background:"#fef3c7", color:"#92400e",
                           padding:"2px 8px", borderRadius:99, fontWeight:600 }}>
              ! {modCount} moderate
            </span>
          )}
          <span style={{ fontSize:11, background:"#f0f9ff", color:"#0369a1",
                         padding:"2px 8px", borderRadius:99, fontWeight:500 }}>
            {avgConf}% conf
          </span>
        </div>
      </div>
      <div style={{ display:"flex", flexWrap:"wrap", gap:6, marginBottom:10 }}>
        {entry.medicines?.map((m,i) => (
          <span key={i} style={{ fontSize:12, background:"#e0f2fe",
                                  color:"#0c4a6e", padding:"2px 8px",
                                  borderRadius:6 }}>
            {m.name}
          </span>
        ))}
      </div>
      <button onClick={onView} style={{
        background:"transparent", color:"#0ea5e9",
        border:"1px solid #bae6fd", borderRadius:8,
        padding:"6px 14px", fontSize:12, cursor:"pointer",
      }}>
        View Report →
      </button>
    </div>
  )
}

const iStyles = {
  safe:     { display:"flex", alignItems:"center", gap:10,
              background:"#f0fdf4", border:"1px solid #bbf7d0",
              borderRadius:12, padding:"14px 16px" },
  safeIcon: { fontSize:18, color:"#16a34a", fontWeight:700 },
  safeText: { fontSize:13, color:"#166534", margin:0 },
}

const s = {
  card:      { background:"#fff", border:"1px solid #e2e8f0", borderRadius:20,
               padding:"1.5rem", maxWidth:780, margin:"0 auto",
               display:"flex", flexDirection:"column", gap:16 },
  tabBar:    { display:"flex", borderBottom:"1px solid #e2e8f0", marginBottom:4, gap:4 },
  tab:       { background:"transparent", border:"none", padding:"10px 18px",
               fontSize:14, color:"#64748b", cursor:"pointer",
               borderBottom:"2px solid transparent",
               display:"flex", alignItems:"center", gap:6 },
  tabActive: { color:"#0ea5e9", borderBottom:"2px solid #0ea5e9", fontWeight:500 },
  histBadge: { background:"#0ea5e9", color:"#fff", borderRadius:99,
               fontSize:10, padding:"1px 6px", fontWeight:600 },
  dropzone:  { border:"2px dashed #bae6fd", borderRadius:14, minHeight:200,
               display:"flex", alignItems:"center", justifyContent:"center",
               cursor:"pointer", overflow:"hidden", background:"#f0f9ff" },
  ph:        { textAlign:"center", padding:"2rem" },
  icon:      { fontSize:32, color:"#0ea5e9", marginBottom:8 },
  pt:        { fontSize:15, fontWeight:500, color:"#0369a1", margin:"0 0 4px" },
  ps:        { fontSize:12, color:"#94a3b8", margin:0 },
  preview:   { width:"100%", maxHeight:320, objectFit:"contain" },
  row:       { display:"flex", gap:10 },
  pri:       { background:"#0ea5e9", color:"#fff", border:"none", borderRadius:10,
               padding:"13px 24px", fontSize:15, fontWeight:500, cursor:"pointer" },
  sec:       { background:"transparent", color:"#64748b", border:"1px solid #e2e8f0",
               borderRadius:10, padding:"10px 18px", fontSize:14, cursor:"pointer" },
  pdfBtn:    { background:"#0f172a", color:"#fff", border:"none", borderRadius:10,
               padding:"10px 18px", fontSize:14, fontWeight:500, cursor:"pointer" },
  err:       { fontSize:13, color:"#dc2626", background:"#fef2f2",
               border:"1px solid #fecaca", borderRadius:8,
               padding:"10px 14px", margin:0 },
  badge:     { fontSize:13, background:"#dcfce7", color:"#166534",
               padding:"5px 14px", borderRadius:99, fontWeight:500 },
  raw:       { background:"#f8fafc", border:"1px solid #e2e8f0", borderRadius:10,
               padding:"1rem", fontSize:12, color:"#334155",
               whiteSpace:"pre-wrap", wordBreak:"break-word",
               margin:0, lineHeight:1.7 },
}
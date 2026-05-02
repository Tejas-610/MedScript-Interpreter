import { useState, useEffect } from "react"
import UploadCard from "./components/UploadCard"

const BASE = "http://127.0.0.1:8000"

export default function App() {
  const [status, setStatus]   = useState("Checking...")
  const [statusOk, setOk]     = useState(false)

  useEffect(() => {
    const check = async () => {
      try {
        const res = await fetch(`${BASE}/health`, {
          method:  "GET",
          headers: { "Accept": "application/json" },
        })
        if (res.ok) {
          const d = await res.json()
          setStatus(d.status)
          setOk(true)
        } else {
          setStatus("Backend error")
          setOk(false)
        }
      } catch {
        setStatus("Backend offline")
        setOk(false)
      }
    }
    check()
    const interval = setInterval(check, 10000)
    return () => clearInterval(interval)
  }, [])

  return (
    <div style={s.root}>
      <div style={s.topbar}>
        <div style={s.logo}>
          <div style={s.logoIcon}>Rx</div>
          <span style={s.logoText}>MedScript Interpreter</span>
        </div>
        <span style={{
          ...s.pill,
          background: statusOk ? "#dcfce7" : "#fee2e2",
          color:      statusOk ? "#166534" : "#991b1b",
        }}>
          {statusOk ? "● Backend live" : "● " + status}
        </span>
      </div>

      <div style={s.hero}>
        <h1 style={s.heroTitle}>Read any handwritten prescription</h1>
        <p style={s.heroSub}>
          Upload a prescription image — AI extracts drug names,
          dosages, and frequencies instantly.
        </p>
      </div>

      <UploadCard baseUrl={BASE} />

      <p style={s.footer}>
        MedScript v5 · Placement Demo · Not a substitute for medical advice
      </p>
    </div>
  )
}

const s = {
  root:      { minHeight: "100vh", background: "#f0f9ff", fontFamily: "system-ui,sans-serif", padding: "0 1rem 3rem" },
  topbar:    { display: "flex", alignItems: "center", justifyContent: "space-between", maxWidth: 780, margin: "0 auto", padding: "1.2rem 0" },
  logo:      { display: "flex", alignItems: "center", gap: 10 },
  logoIcon:  { background: "#0ea5e9", color: "#fff", fontWeight: 700, fontSize: 14, width: 36, height: 36, borderRadius: 10, display: "flex", alignItems: "center", justifyContent: "center" },
  logoText:  { fontSize: 17, fontWeight: 600, color: "#0f172a" },
  pill:      { fontSize: 12, padding: "4px 12px", borderRadius: 99, fontWeight: 500 },
  hero:      { maxWidth: 780, margin: "2rem auto 1.5rem", textAlign: "center" },
  heroTitle: { fontSize: 28, fontWeight: 700, color: "#0f172a", margin: "0 0 0.5rem" },
  heroSub:   { fontSize: 15, color: "#64748b", lineHeight: 1.6, margin: 0 },
  footer:    { textAlign: "center", fontSize: 12, color: "#94a3b8", marginTop: "2rem" },
}
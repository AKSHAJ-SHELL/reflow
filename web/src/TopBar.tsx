// The bar above every page, with publik's "Report a Bug" button at its right end (Z-05). It is there
// while a page loads and when it fails to. A report goes to this page's own server, which passes it
// to publik (reflow/publik_report.py), so the page still talks to nothing else (DECISIONS L-2).
import { useEffect, useRef } from "react"
import "./publik-report.js"

type Info = { app: string; version: string; os: string; signed_in: boolean }

export function TopBar({ page }: { page: string }) {
  const bar = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let remove = () => {}
    let gone = false
    const mount = (info?: Info) => {
      if (gone) return
      remove()
      remove = PublikReport.mount({
        app: info?.app ?? "reflow", version: info?.version, os: info?.os, signedIn: info?.signed_in,
        target: bar.current,
        colors: { bg: "var(--bg)", surface: "var(--panel)", text: "var(--fg)", muted: "var(--muted)", line: "var(--line)" },
        pages: [page],
        send: (report) => PublikReport.post(report, { url: "/publik-report" }),
      })
    }
    mount()
    fetch("/publik-report").then((r) => r.json()).then(mount, () => {})
    return () => { gone = true; remove() }
  }, [page])
  return <div className="topbar" ref={bar}><span className="muted">reflow</span></div>
}

import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { App } from "./App"
import { BuildView } from "./BuildView"
import { TopBar } from "./TopBar"
import "./styles.css"

const building = window.location.pathname.startsWith("/build")

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <TopBar page={building ? "build" : "learn"} />
    {building ? <BuildView /> : <App />}
  </StrictMode>,
)

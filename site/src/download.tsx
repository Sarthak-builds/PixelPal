import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { DownloadPage } from "./pages/Download";
import "./index.css";

// A separate page from the landing site: this is where people get the app.
createRoot(document.getElementById("root")!).render(<StrictMode><DownloadPage /></StrictMode>);

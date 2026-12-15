import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { WaitlistPage } from "./pages/Waitlist";
import "./index.css";

// A separate page from the landing site: this is where people ask to be told when PixelPal is ready.
createRoot(document.getElementById("root")!).render(<StrictMode><WaitlistPage /></StrictMode>);

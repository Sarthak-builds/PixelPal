import { DocsShell, Footer, PillNav } from "./components/Chrome";
import { useRoute } from "./lib/hooks";
import { Data } from "./pages/Data";
import { Home } from "./pages/Home";
import { HowItWorks } from "./pages/HowItWorks";
import { About, Privacy } from "./pages/Prose";

export default function App() {
  const route = useRoute();
  if (route === "home") return <><PillNav /><Home /><Footer /></>;
  const page = { "how-it-works": <HowItWorks />, data: <Data />, privacy: <Privacy />, about: <About /> }[route];
  return <DocsShell route={route}>{page}</DocsShell>;
}

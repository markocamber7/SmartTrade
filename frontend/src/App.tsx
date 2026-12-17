import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { MobileNav, SideNav, TopBar } from "./components/Shell";
import { AuthBanner } from "./components/AuthBanner";
import Overview from "./screens/Overview";
import Login from "./screens/Login";
import { DemoBanner } from "./components/DemoBanner";

// screens load on demand: the first page does not download the whole app
const FundamentalScreen = lazy(() => import("./screens/Fundamental").then((m) => ({ default: m.FundamentalScreen })));
const AgentsScreen = lazy(() => import("./screens/Agents").then((m) => ({ default: m.AgentsScreen })));
const CouncilScreen = lazy(() => import("./screens/Council").then((m) => ({ default: m.CouncilScreen })));
const QuarterlyTheoryScreen = lazy(() => import("./screens/QuarterlyTheory").then((m) => ({ default: m.QuarterlyTheoryScreen })));
const CarryScreen = lazy(() => import("./screens/Carry").then((m) => ({ default: m.CarryScreen })));
const KnowledgeScreen = lazy(() => import("./screens/Knowledge").then((m) => ({ default: m.KnowledgeScreen })));
const Markets = lazy(() => import("./screens/Markets"));
const ChartScreen = lazy(() => import("./screens/ChartScreen"));
const Signals = lazy(() => import("./screens/Signals"));
const Investments = lazy(() => import("./screens/Investments"));
const MyLab = lazy(() => import("./screens/MyLab"));
const Backtest = lazy(() => import("./screens/Backtest"));
const TradingBot = lazy(() => import("./screens/TradingBot"));
const MyStrategies = lazy(() => import("./screens/MyStrategies"));
const SystemScreen = lazy(() => import("./screens/System").then((m) => ({ default: m.SystemScreen })));
const AccuracyScreen = lazy(() => import("./screens/Data").then((m) => ({ default: m.AccuracyScreen })));
const DataQualityScreen = lazy(() => import("./screens/Data").then((m) => ({ default: m.DataQualityScreen })));
const Notifications = lazy(() => import("./screens/Notifications"));
const AccountScreen = lazy(() => import("./screens/Account"));
const Settings = lazy(() => import("./screens/Settings"));
const HelpScreen = lazy(() => import("./screens/Help"));

/** Puls tržišta (vijesti i fundamenti) now lives in Fundamentalna analiza (keeps the chosen element). */
function PulsRedirect() {
  const s = new URLSearchParams(useLocation().search).get("s");
  return <Navigate to={`/fundamentalna${s ? `?s=${s}` : ""}`} replace />;
}

function OldInstrument() {
  const { symbol } = useParams();
  return <Navigate to={`/trzista/${symbol ?? ""}`} replace />;
}

const Legacy = ({ children }: { children: React.ReactNode }) => <div className="legacy">{children}</div>;

export default function App() {
  const loc = useLocation();
  if (loc.pathname === "/prijava") return <Login />;
  return (
    <div className="shell">
      <TopBar />
      <SideNav />
      <main className="main">
        <DemoBanner />
        <AuthBanner />
        <ErrorBoundary key={loc.pathname} name={loc.pathname}>
        <Suspense fallback={<div className="nodata" aria-busy="true">Učitavam…</div>}>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/trzista" element={<Markets />} />
          <Route path="/trzista/:symbol" element={<Markets />} />
          <Route path="/instrument/:symbol" element={<OldInstrument />} />
          <Route path="/chart" element={<ChartScreen />} />
          <Route path="/signali" element={<Signals />} />
          <Route path="/puls" element={<PulsRedirect />} />
          <Route path="/vijesti-desk" element={<PulsRedirect />} />
          <Route path="/ulaganja" element={<Investments />} />
          <Route path="/obavijesti" element={<Notifications />} />
          <Route path="/laboratorij" element={<MyLab />} />
          <Route path="/krivulje" element={<Navigate to="/laboratorij" replace />} />
          <Route path="/backtesting" element={<Backtest />} />
          <Route path="/moje-strategije" element={<MyStrategies />} />
          <Route path="/znanje" element={<KnowledgeScreen />} />
          <Route path="/fundamentalna" element={<FundamentalScreen />} />
          <Route path="/agenti" element={<AgentsScreen />} />
          <Route path="/vijece" element={<CouncilScreen />} />
          <Route path="/qt" element={<QuarterlyTheoryScreen />} />
          <Route path="/bot" element={<TradingBot />} />
          <Route path="/donchian" element={<Navigate to="/bot" replace />} />
          <Route path="/carry" element={<CarryScreen />} />
          <Route path="/orderflow" element={<Navigate to="/bot" replace />} />
          <Route path="/kvant" element={<Navigate to="/" replace />} />
          <Route path="/tocnost" element={<AccuracyScreen />} />
          <Route path="/makro" element={<Navigate to="/obavijesti?tab=makro" replace />} />
          <Route path="/pouzdanost" element={<DataQualityScreen />} />
          <Route path="/sustav" element={<SystemScreen />} />
          <Route path="/strategije" element={<Navigate to="/moje-strategije" replace />} />
          <Route path="/trading" element={<Navigate to="/moje-strategije" replace />} />
          <Route path="/portfelj" element={<Navigate to="/racun?t=portfelj" replace />} />
          <Route path="/racun" element={<AccountScreen />} />
          <Route path="/pomoc" element={<HelpScreen />} />
          <Route path="/rjecnik" element={<Navigate to="/pomoc" replace />} />
          <Route path="/postavke" element={<Legacy><Settings /></Legacy>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
        </ErrorBoundary>
      </main>
      <MobileNav />
    </div>
  );
}

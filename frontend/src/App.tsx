import { FundamentalScreen } from "./screens/Fundamental";
import { AgentsScreen } from "./screens/Agents";
import { CouncilScreen } from "./screens/Council";
import { QuarterlyTheoryScreen } from "./screens/QuarterlyTheory";
import { CarryScreen } from "./screens/Carry";
import { KnowledgeScreen } from "./screens/Knowledge";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { MobileNav, SideNav, TopBar } from "./components/Shell";
import { AuthBanner } from "./components/AuthBanner";
import Overview from "./screens/Overview";
import Markets from "./screens/Markets";
import ChartScreen from "./screens/ChartScreen";
import Signals from "./screens/Signals";
import Investments from "./screens/Investments";
import MyLab from "./screens/MyLab";
import Backtest from "./screens/Backtest";
import TradingBot from "./screens/TradingBot";
import MyStrategies from "./screens/MyStrategies";
import { SystemScreen } from "./screens/System";
import { AccuracyScreen, DataQualityScreen } from "./screens/Data";
import Notifications from "./screens/Notifications";
import JournalScreen from "./screens/Journal";
import AccountScreen from "./screens/Account";
import Settings from "./screens/Settings";
import HelpScreen from "./screens/Help";
import Login from "./screens/Login";
import { DemoBanner } from "./components/DemoBanner";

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
          <Route path="/portfelj" element={<JournalScreen />} />
          <Route path="/racun" element={<AccountScreen />} />
          <Route path="/pomoc" element={<HelpScreen />} />
          <Route path="/rjecnik" element={<Navigate to="/pomoc" replace />} />
          <Route path="/postavke" element={<Legacy><Settings /></Legacy>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </ErrorBoundary>
      </main>
      <MobileNav />
    </div>
  );
}

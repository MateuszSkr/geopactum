// src/App.jsx (Public showcase shell — full game, lobby, tutorial, and summary pages are omitted)
import React, { Suspense } from "react";
import { BrowserRouter as Router, Routes, Route, Navigate } from "react-router-dom";
import ErrorBoundary from "./components/common/ErrorBoundary";
import Home from "./pages/Home";

const PrivacyPolicy = React.lazy(() => import("./pages/PrivacyPolicy"));

const PageLoader = () => (
  <div className="h-screen w-full flex items-center justify-center bg-[#06080a] text-amber-500 font-mono text-sm tracking-widest uppercase">
    <div className="flex flex-col items-center gap-3">
      <div className="w-6 h-6 border-2 border-amber-500 border-t-transparent rounded-full animate-spin" />
      <span>ŁADOWANIE SYSTEMU...</span>
    </div>
  </div>
);

function App() {
  return (
    <ErrorBoundary>
      <Router>
        <div className="h-full w-full">
          <Suspense fallback={<PageLoader />}>
            <Routes>
              <Route path="/" element={<Home />} />
              <Route path="/privacy" element={<PrivacyPolicy />} />
              <Route path="/polityka-prywatnosci" element={<PrivacyPolicy />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </div>
      </Router>
    </ErrorBoundary>
  );
}

export default App;
